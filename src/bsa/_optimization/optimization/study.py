"""Record candidate evidence and recalculate against the original study inputs."""

from pathlib import Path

from .. import workspace
from ..readback.codec import dump_json, load_json
from ..source_refs import file_hash
from .parallel import evaluation, validate_workers
from .policy import assess, validate
from .receipts import _manifest, _same, _summary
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


def prepare(problem, folder, *, model=None, annual=None, epw=None, energyplus=None, optics=None, ies=None):
    """Resolve and bind inputs once before the workflow chooses an evaluator."""
    files = _inputs(problem, model, annual, epw, energyplus, optics, ies)
    root = Path(folder).resolve()
    if not workspace.intake_output(root) or any(p.is_relative_to(root) for p in files.values()):
        raise ValueError("Use a separate run directory in runs or the host-selected project")
    sources = {k: file_hash(v) for k, v in files.items()}
    spec = load_json(files["problem"])
    return spec, files, sources, root


def execute(spec, files, sources, root, *, evaluator, report_format, verify, workers=1):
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
        if not report_format.matches(report.read_bytes(), saved_result, recorded_map):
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
        if not report_format.matches(report.read_bytes(), result, mapping):
            raise ValueError("Changed optimization report")
    else:
        dump_json(ledger, result)
        report.write_bytes(report_format.render(result, mapping).encode("utf-8"))
    _same({k: file_hash(v) for k, v in files.items()}, sources, "input during study")
    if not verify:
        from .retention import finalize

        finalize(root, result, mapping)
    receipt = dict(inputs=sources, artifacts=_manifest(root))
    if verify:
        _same(receipt, saved, "artifacts during replay")
    else:
        dump_json(manifest, receipt)
    summary = _summary(result, replayed)
    if mapping:
        summary.update(factorization=mapping["counts"], evidence_map="factorization.json")
    return summary
