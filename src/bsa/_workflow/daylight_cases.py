"""Bind original sources, isolate each daylight case and seal its portable evidence."""

from pathlib import Path

from . import moosas_inputs, work_area
from .exchange_files import record, write_or_check
from .moosas_case import job
from .readback import to_document
from .source_refs import file_hash


def solve(source, scenario, config, *, frame, compare, epw, blender, execute):
    case, digest, data = scenario
    settings, key, options = config
    selected = {"baseline": source}
    if compare is not None:
        selected["alternative"] = compare
    models = {
        name: moosas_inputs.bind(path, data, frame=frame, epw=epw, blender=blender)
        for name, path in selected.items()
    }
    changed = None
    if compare is not None:
        changed = moosas_inputs.window_comparison(models["baseline"], models["alternative"])
    results = {}
    for name, item in models.items():
        with work_area.scratch() as folder:
            results[name] = execute(folder, item.observation.model, item.geometry, data, epw, options)
    if compare is not None:
        materials = [run.records["optics.json"]["materials"] for run in results.values()]
        if materials[0] != materials[1]:
            raise ValueError("Comparison requires identical optical properties")
    for item in models.values():
        item.unchanged()
    if file_hash(case) != digest or file_hash(settings) != key:
        raise ValueError("Scenario or review settings changed during daylight analysis")
    weather = file_hash(job.climate(epw))
    if any(r.records["inputs.json"]["weather_sha256"] != weather for r in results.values()):
        raise ValueError("Daylight weather file changed")
    return models, results, changed, weather


def archive(root, key, selection, calc, files, verify):
    docs = dict(calc.records)
    docs["observation.json"] = to_document(selection.observation.model)
    if not verify:
        (root / key).mkdir()
        for folder in {Path(name).parent for name in (*docs, *calc.files)} - {Path(".")}:
            (root / key / folder).mkdir(parents=True, exist_ok=True)
    for name, data in docs.items():
        path = key + "/" + name
        files[path] = record(root, path, data, verify)
    for name, data in calc.files.items():
        path = key + "/" + name
        files[path] = write_or_check(root, path, data, verify)
    optics = docs["optics.json"]["geometry"]
    return dict(
        adapter=selection.adapter,
        source_sha256=selection.digest,
        source_evidence=selection.observation.evidence,
        model_limitations=selection.observation.limitations,
        glazing_source=selection.geometry.get("glazing_source", "scenario"),
        net_glass_m2=optics["net_glass_m2"],
        triangles=optics["triangles"],
        status=calc.report["status"],
        violations=calc.report["violations"],
    )
