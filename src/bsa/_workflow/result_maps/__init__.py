"""Publish only checked, measured workplanes. Host adapters own all native object IO."""

from re import fullmatch

from .. import readback
from ..exchange_files import artifact, record
from ..model_adapters import ADAPTERS, Host
from ..readback import result_grid
from ..readback.codec import load_json
from ..source_refs import file_hash

TARGETS = ("exchange", *(name for name, a in ADAPTERS.items() if a.workplane is not None))


def targets(names):
    if names is None:
        return ()
    if (
        not isinstance(names, (list, tuple))
        or not names
        or any(n not in TARGETS for n in names)
        or len(set(names)) != len(names)
    ):
        raise ValueError("Choose distinct map targets from " + ", ".join(TARGETS))
    return tuple(sorted(names))


def _native(model, grid, root, stem, adapter, files, verify, host):
    name = stem + adapter.extension
    if not verify:
        adapter.workplane.write(model, grid, root / name, host=host)
    path = artifact(root, name)
    saved = adapter.workplane.reopen(model, grid, path, host=host)
    digest = file_hash(path)
    if digest != saved["evidence"]["model_sha256"]:
        raise ValueError("Native map changed while recording its evidence")
    files[name] = digest
    receipt = stem + ".json"
    files[receipt] = record(root, receipt, dict(**saved["evidence"], sensor_ids=saved["ids"]), verify)
    return dict(file=name, receipt=receipt, **saved["evidence"]["geometry"]), saved


def publish(root, model, grid, selected, files, verify, *, host=None):
    """Keep the solver-neutral JSON with any requested native projections."""
    info = grid["field"]
    if not all(
        isinstance(s, str) and fullmatch("[a-z][a-z0-9-]{0,63}", s) for s in (info["case"], info["metric"])
    ):
        raise ValueError("Expected simple result identifiers")
    selected = targets(selected)
    base = "maps/" + info["case"] + "/"
    if not verify:
        (root / base).mkdir(parents=True, exist_ok=True)
    name = base + info["metric"] + ".json"
    result_grid.inspect(model, grid)
    files[name] = record(root, name, grid, verify)
    portable = load_json(artifact(root, name))
    checks = result_grid.compare(model, grid, portable)
    report = dict(file=name, units=info["units"], **checks, clipped_cells=info["clipped_cells"], native={})
    original = portable
    ids = {}
    for key in selected:
        if key == "exchange":
            continue
        directory = base + key + "/"
        if not verify:
            (root / directory).mkdir(exist_ok=True)
        result, observed = _native(
            model, grid, root, directory + info["metric"], ADAPTERS[key], files, verify, host or Host()
        )
        report["native"][key] = result
        ids[key] = observed["ids"]
        if len(ids) == 1:
            original = observed["grid"]
    # Stable order even when a host enumerates faces by its own index.
    by_key = {r["sensor"]: r for r in original["cells"]}
    readings = [by_key[r["sensor"]] for r in grid["cells"]]
    return report, dict(field=original["field"], cells=readings, ids=ids, report=report)


def room(model):
    if len(model.spaces) != 1 or not model.glazing:
        raise ValueError("Result maps require a single room with measured net glazing")
    return readback.Model(frame=model.frame, elements=(), spaces=model.spaces, glazing=model.glazing)
