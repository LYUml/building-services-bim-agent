"""Export several formats from one observation. Each target owns a separate directory."""

from subprocess import SubprocessError

from .exchange_files import record
from .exchange_session import convert, directory, select
from .model_adapters import TARGETS, Host
from .model_adapters.catalogue import detect


def _targets(names):
    if not isinstance(names, (tuple, list)) or not names or any(k not in TARGETS for k in names):
        raise ValueError("Select at least one writable format from bsa readback formats")
    if len(set(names)) != len(names):
        raise ValueError("Specify each target only once")
    return sorted(names)


def _one(root, name, selection, verify):
    folder = root / name
    if verify:
        if not folder.is_dir() or folder.resolve() != folder:
            raise ValueError("Missing or redirected model output: " + name)
    else:
        folder.mkdir(exist_ok=False)
    files = {}
    item = convert(folder, name, selection, verify, files)
    return dict(item, file=name + "/" + item["file"]), {name + "/" + p: d for p, d in files.items()}


def _execute(source, folder, *, adapter, targets, frame, brief, blender, verify, context):
    names = _targets(targets)
    root = directory(folder, verify)
    selected = detect(source) if adapter is None else adapter
    selection = select(
        source, adapter=selected, frame=frame, brief=brief, host=Host(blender), context=context
    )
    if not verify:
        root.mkdir(parents=True, exist_ok=False)
    files = selection.save_source(root, verify)
    results = {}
    for name in names:
        try:
            results[name], artifacts = _one(root, name, selection, verify)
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
        targets=results,
        complete=all(r["status"] not in ("failed", "changed") for r in results.values()),
        scope="One source snapshot. Each target is graded only on its declared projection. Review air checks and omissions separately.",
    )
    record(root, "conversion.json", dict(summary, files=files), verify)
    return dict(summary, replayed=verify, artifacts=sorted([*files, "conversion.json"]))


def run(source, out, *, targets, frame, adapter=None, brief=None, blender=None, context=None):
    return _execute(
        source,
        out,
        adapter=adapter,
        targets=targets,
        frame=frame,
        brief=brief,
        blender=blender,
        context=context,
        verify=False,
    )


def verify(source, run_dir, *, targets, frame, adapter=None, brief=None, blender=None, context=None):
    return _execute(
        source,
        run_dir,
        adapter=adapter,
        targets=targets,
        frame=frame,
        brief=brief,
        blender=blender,
        context=context,
        verify=True,
    )
