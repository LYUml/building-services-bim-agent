"""Audit one measured/native daylight calculation or compare two saved models."""

from . import moosas_inputs, moosas_runtime, work_area
from .daylight_analysis import sensitivity, tables
from .exchange_files import record, write_or_check
from .exchange_session import directory
from .moosas_case import job
from .moosas_light import profiles, session
from .readback import to_document
from .source_refs import file_hash

LIMITS = (
    "One isolated room under the stated overcast sky. Template optics and sky levels are assumptions.",
    "Native values have equal weights. Nested cells use clipped floor areas at the native workplane height.",
    "Changes are alternative minus baseline. The spread describes only the tested passes and is not an error bound.",
    "No glare, direct sun, annual availability, electric lighting, controls, energy savings or compliance assessment.",
    "HOLD preserves sensitivity failures. No automatic design recommendation.",
)


def _save(root, key, selection, calc, files, verify):
    if not verify:
        (root / key).mkdir()
    docs = dict(calc.records)
    docs["observation.json"] = to_document(selection.observation.model)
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
        workplane_above_floor_m=docs["native.json"]["workplane_above_floor_m"],
        warnings=docs["native.json"]["warnings"],
        status=calc.report["status"],
        violations=calc.report["violations"],
        means_lux={k: v["mean_lux"] for k, v in calc.report["statistics"].items()},
        points={k: v["points"] for k, v in calc.report["statistics"].items()},
    )


def _audit(source, scenario, settings, out, *, frame, compare, epw, blender, sheet, verify):
    root = directory(out, verify)
    case, digest, data = moosas_inputs.document(scenario)
    config, key, options = moosas_inputs.document(settings, "daylight review")
    profiles.validate(options)
    if sheet is not None:
        from . import daylight_plots

        register = daylight_plots.register(sheet, frame)
    selected = {"baseline": source}
    if compare is not None:
        selected["alternative"] = compare
    models = {
        name: moosas_inputs.bind(path, data, frame=frame, epw=epw, blender=blender)
        for name, path in selected.items()
    }
    changed = None
    if compare is not None:
        changed = moosas_inputs.paired(models["baseline"], models["alternative"])
    results = {}
    for name, item in models.items():
        with work_area.scratch() as folder:
            results[name] = session.execute(folder, item.observation.model, item.geometry, data, epw, options)
    pair, delta = None, None
    if compare is not None:
        base, option = results["baseline"], results["alternative"]
        if base.records["optics.json"]["materials"] != option.records["optics.json"]["materials"]:
            raise ValueError("Comparison requires identical optical properties")
        pair = sensitivity.pair(base.fields, option.fields, base.report, option.report)
        pair["changed_windows"] = changed
        delta = tables.change(base.fields, option.fields)
    for item in models.values():
        item.unchanged()
    if file_hash(case) != digest or file_hash(config) != key:
        raise ValueError("Scenario or review settings changed during daylight analysis")
    weather = file_hash(job.climate(epw))
    if any(r.records["inputs.json"]["weather_sha256"] != weather for r in results.values()):
        raise ValueError("Daylight weather file changed")
    if sheet is not None and file_hash(sheet) != register[1]:
        raise ValueError("Sheet register changed during the daylight calculation")
    if not verify:
        root.mkdir(parents=True, exist_ok=False)
    files = {"settings.json": record(root, "settings.json", options, verify)}
    runs = {k: _save(root, k, v, results[k], files, verify) for k, v in models.items()}
    if pair is not None:
        files["comparison.json"] = record(root, "comparison.json", pair, verify)
        files["change.csv"] = write_or_check(root, "change.csv", delta, verify)
    summary = dict(
        schema="bsa.daylight-results/1",
        frame=frame,
        room=models["baseline"].geometry["room_uid"],
        scenario_sha256=digest,
        settings_sha256=key,
        profile=options["profile"],
        weather_sha256=weather,
        runtime=moosas_runtime.identity(),
        cases=runs,
        limitations=LIMITS,
        design_accepted=False,
        comparison={k: v for k, v in pair.items() if k != "changes"} if pair is not None else None,
        status=pair["status"] if pair is not None else runs["baseline"]["status"],
    )
    if sheet is not None:
        summary["sheet_set"] = daylight_plots.issue(root, register, results, options, pair, files, verify)
    record(root, "daylight.json", dict(**summary, files=files), verify)
    return dict(**summary, replayed=verify, artifacts=sorted([*files, "daylight.json"]))


def run(source, scenario, settings, out, *, frame, compare=None, epw=None, blender=None, sheet=None):
    return _audit(
        source,
        scenario,
        settings,
        out,
        frame=frame,
        compare=compare,
        epw=epw,
        blender=blender,
        sheet=sheet,
        verify=False,
    )


def verify(source, scenario, settings, run_dir, *, frame, compare=None, epw=None, blender=None, sheet=None):
    return _audit(
        source,
        scenario,
        settings,
        run_dir,
        frame=frame,
        compare=compare,
        epw=epw,
        blender=blender,
        sheet=sheet,
        verify=True,
    )
