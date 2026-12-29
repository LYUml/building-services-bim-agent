"""Export several formats from one observation. Each target owns a separate directory."""

from subprocess import SubprocessError

from . import exchange_options
from .exchange_files import record
from .exchange_session import convert, directory, select, select_rooms
from .model_adapters import TARGETS, Host
from .model_adapters.catalogue import detect
from .readback import room_selection, to_document


def _targets(names):
    if not isinstance(names, (tuple, list)) or not names or any(k not in TARGETS for k in names):
        raise ValueError("Select at least one writable format from bsa readback formats")
    if len(set(names)) != len(names):
        raise ValueError("Specify each target only once")
    return sorted(names)


def _one(root, name, selection, verify, options):
    folder = root / name
    if verify:
        if not folder.is_dir() or folder.resolve() != folder:
            raise ValueError("Missing or redirected model output: " + name)
    else:
        folder.mkdir(exist_ok=False)
    files = {}
    configured = options.prepared.get(name) if options else None
    item = convert(folder, name, selection, verify, files, configured=configured)
    return dict(item, file=name + "/" + item["file"]), {name + "/" + p: d for p, d in files.items()}


def _save_projection(root, full, selection, details, files, verify):
    projection = {}
    if details:
        files["rooms.json"] = record(root, "rooms.json", to_document(selection.observation.model), verify)
        description = dict(
            **details,
            source=full.summary(),
            source_observation_sha256=files["observation.json"],
            selection_sha256=files["rooms.json"],
        )
        files["room-selection.json"] = record(root, "room-selection.json", description, verify)
        projection["room_selection"] = dict(
            file="rooms.json",
            index="room-selection.json",
            room_uids=details["room_uids"],
            omissions=details["omissions"],
            source=description["source"],
        )
    return projection


def _execute(
    source, folder, *, adapter, targets, frame, brief, blender, verify, context, rooms, target_options
):
    names = _targets(targets)
    root = directory(folder, verify)
    if rooms is not None:
        room_selection.validate(rooms)
    selected = detect(source) if adapter is None else adapter
    full = select(source, adapter=selected, frame=frame, brief=brief, host=Host(blender), context=context)
    selection, details = select_rooms(full, rooms) if rooms is not None else (full, None)
    options = exchange_options.bind(target_options, names, selection.observation.model)
    if not verify:
        root.mkdir(parents=True, exist_ok=False)
    files = full.save_source(root, verify)
    projection = _save_projection(root, full, selection, details, files, verify)
    results = {}
    for name in names:
        try:
            results[name], artifacts = _one(root, name, selection, verify, options)
        except (ValueError, ImportError, OSError, RuntimeError, SubprocessError) as exc:
            if verify:
                raise ValueError(f"Cannot verify {name} conversion: {exc}") from exc
            # A missing host or unsupported target must not erase successful formats.
            results[name] = dict(status="failed", reason=str(exc), error_type=type(exc).__name__)
        else:
            files.update(artifacts)
    summary = dict(
        schema="bsa.model-conversion/1",
        **selection.summary(),
        **projection,
        **(options.receipt(root, files, verify) if options else {}),
        targets=results,
        complete=all(r["status"] not in ("failed", "changed") for r in results.values()),
        scope=(
            "Target checks cover selected rooms and their net glass only. Review omitted objects and complete source checks separately."
            if details
            else "One source snapshot. Each target is graded only on its declared projection. Review air checks and omissions separately."
        ),
    )
    record(root, "conversion.json", dict(summary, files=files), verify)
    return dict(summary, replayed=verify, artifacts=sorted([*files, "conversion.json"]))


def run(
    source,
    out,
    *,
    targets,
    frame,
    adapter=None,
    brief=None,
    blender=None,
    context=None,
    rooms=None,
    target_options=None,
):
    return _execute(
        source,
        out,
        adapter=adapter,
        targets=targets,
        frame=frame,
        brief=brief,
        blender=blender,
        context=context,
        rooms=rooms,
        target_options=target_options,
        verify=False,
    )


def verify(
    source,
    run_dir,
    *,
    targets,
    frame,
    adapter=None,
    brief=None,
    blender=None,
    context=None,
    rooms=None,
    target_options=None,
):
    return _execute(
        source,
        run_dir,
        adapter=adapter,
        targets=targets,
        frame=frame,
        brief=brief,
        blender=blender,
        context=context,
        rooms=rooms,
        target_options=target_options,
        verify=True,
    )
