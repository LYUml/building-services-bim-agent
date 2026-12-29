"""Record candidate evidence and recalculate against the original study inputs."""

import json
from pathlib import Path
from stat import FILE_ATTRIBUTE_REPARSE_POINT

from .. import workspace
from ..readback.codec import dump_json, load_json
from ..source_refs import file_hash
from .parallel import evaluation, validate_workers
from .policy import assess, keys, validate
from .search import solve


def _inputs(problem, model, annual, epw, energyplus, optics, ies):
    files = {}
    for name, value in dict(problem=problem, model=model, annual=annual, epw=epw,
                            energyplus=energyplus, optics=optics, ies=ies).items():
        if value is None:
            continue
        path = Path(value).resolve()
        if not path.is_file() or (name != "energyplus" and not workspace.allowed(path)):
            raise ValueError(f"Existing permitted {name} required")
        files[name] = path
    return files


def _evaluator(spec, files, radiance_bin=None):
    kind = spec.get("evaluator") if isinstance(spec, dict) else None
    if kind not in ("air", "annual", "coupled", "roomair") or spec.get("schema") != "bsa.optimization/1":
        raise ValueError("Expected bsa.optimization/1 and a supported evaluator")
    fields = {"schema", "evaluator", "policy"}
    paths = {"problem"}
    if kind in ("air", "coupled"):
        fields.add("air")
        paths.add("model")
    if kind == "roomair":
        paths.add("model")
    if kind == "coupled":
        fields.update(("terminal_zones", "coupling_source"))
        if "optics" in files:
            paths.update(("optics", "ies"))
            if not radiance_bin:
                raise ValueError("Host Radiance bin directory required for optical checks")
    if radiance_bin and "optics" not in files:
        raise ValueError("Optical study inputs required with Radiance")
    if kind != "air":
        paths.update(("annual", "epw", "energyplus"))
        if "model" in files:
            paths.add("model")
    keys(spec, fields, "Optimization problem")
    keys(files, paths, "Host inputs")
    if kind == "air":
        from .air import Air

        return Air(spec["air"], files["model"])
    host = dict(epw=files["epw"], energyplus=files["energyplus"])
    config = load_json(files["annual"])
    if kind == "roomair":
        from ..roomair.optimization import build

        return build(config, model=files["model"], **host)
    if kind == "annual":
        from ..annual_evaluator import build

        return build(config, model=files.get("model"), **host)
    from .coupled import Coupled

    optics = None
    if "optics" in files:
        from .optics import Optics

        optics = Optics(load_json(files["optics"]), config, files["ies"], Path(radiance_bin).resolve())
    return Coupled(spec, files["model"], config, optics=optics, **host)


def _manifest(root):
    hashes = {}

    def walk(folder):
        for path in folder.iterdir():
            if path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("Linked optimization artifact")
            if path.is_dir():
                walk(path)
            elif not path.is_file():
                raise ValueError("Expected regular study artifact")
            elif path != root / "manifest.json":
                hashes[path.relative_to(root).as_posix()] = file_hash(path)

    walk(root)
    return hashes


def _same(actual, expected, label):
    def canonical(obj):
        return json.dumps(obj, allow_nan=False, sort_keys=True)

    if canonical(actual) != canonical(expected):
        raise ValueError(f"Changed optimization {label}")


def _summary(result, replayed):
    keys = ("space_size", "evaluated_count", "search_complete", "stop", "feasible_count",
            "baseline_id", "selected_id", "selected_minus_baseline", "units", "design_accepted")
    chosen = next((r for r in result["candidates"] if r["id"] == result["selected_id"]), None)
    return dict(
        **{k: result[k] for k in keys}, pareto_count=len(result["pareto_ids"]),
        selection=chosen, baseline=result["candidates"][0], recalculated_count=replayed,
        front_scope="finite_catalogue" if result["search_complete"] else "evaluated_candidates_only",
        report="report.html", ledger="search.json",
    )


def _execute(problem, folder, *, verify, workers=1, model=None, annual=None, epw=None, energyplus=None,
             optics=None, ies=None, radiance_bin=None):
    from .report import matches, render

    files = _inputs(problem, model, annual, epw, energyplus, optics, ies)
    root = Path(folder).resolve()
    if not workspace.intake_output(root) or any(p.is_relative_to(root) for p in files.values()):
        raise ValueError("Use a separate run directory in runs or the host-selected project")
    sources = {k: file_hash(v) for k, v in files.items()}
    spec = load_json(files["problem"])
    evaluator = _evaluator(spec, files, radiance_bin)
    validate(spec["policy"], evaluator)
    validate_workers(spec["policy"], workers)
    share = spec["policy"]["search"]["method"] == "factored"
    if share:
        from . import factored

        factored.validate(spec["evaluator"], evaluator)
    manifest = root / "manifest.json"
    if verify:
        if not root.is_dir() or manifest.is_symlink() or not manifest.is_file():
            raise ValueError("Expected a completed optimization study")
        saved = load_json(manifest)
        _same(saved, dict(inputs=sources, artifacts=_manifest(root)), "inputs or artifacts")
    else:
        root.mkdir(parents=True, exist_ok=False)
    ledger = root / "search.json"
    report = root / "report.html"
    if verify:
        saved_result = load_json(ledger)
        recorded_map = load_json(root / "factorization.json") if share else None
        if not matches(report.read_bytes(), saved_result, recorded_map):
            if share:
                raise ValueError("Changed optimization report or factorization assignments")
            raise ValueError("Changed optimization report")

    def evaluate(uid, choices):
        try:
            return action(choices, root / uid)
        except Exception as exc:
            if not verify:
                dump_json(root / "interrupted.json", dict(id=uid, choices=choices, error=str(exc)))
            raise

    mapping = None
    if share:
        try:
            result, mapping = factored.execute(spec["policy"], evaluator, root, verify, workers, sources)
        except Exception as exc:
            if not verify:
                dump_json(root / "interrupted.json", dict(stage="factored", error=str(exc)))
            raise
    else:
        with evaluation(evaluator, root, verify, workers) as action:
            result = solve(spec["policy"], evaluator, evaluate)
    result.update(schema="bsa.optimization-result/1", evaluator=spec["evaluator"],
                  inputs=sources, policy=spec["policy"])
    replayed = len(result["candidates"]) if verify else 0
    if not verify or share:
        for row in result["candidates"]:
            if row["id"] in (result["baseline_id"], result["selected_id"]):
                path = root / row["id"]
                if share and not verify:
                    # These two complete, direct models are independent of the
                    # shared thermal jobs and use the actual chosen IFC each time.
                    evaluator.evaluate(row["choices"], path)
                trial = evaluator.verify(row["choices"], path)
                _same(assess(spec["policy"], evaluator.units, trial), row["failures"], "replay checks")
                _same(trial["metrics"], row["metrics"], "replay metrics")
                if not verify:
                    replayed += 1
    if verify:
        _same(saved_result, result, "search history or front")
        if not matches(report.read_bytes(), result, mapping):
            raise ValueError("Changed optimization report")
    else:
        dump_json(ledger, result)
        report.write_bytes(render(result, mapping).encode("utf-8"))
    _same({k: file_hash(v) for k, v in files.items()}, sources, "input during study")
    receipt = dict(inputs=sources, artifacts=_manifest(root))
    if verify:
        _same(receipt, saved, "artifacts during replay")
    else:
        dump_json(manifest, receipt)
    summary = _summary(result, replayed)
    if mapping:
        summary.update(factorization=mapping["counts"], evidence_map="factorization.json")
    return summary


def run(problem, out, **inputs):
    return _execute(problem, out, verify=False, **inputs)


def verify(problem, run_dir, **inputs):
    return _execute(problem, run_dir, verify=True, **inputs)
