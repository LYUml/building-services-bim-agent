"""Audit one measured/native daylight calculation or compare two saved models."""

from . import daylight_cases, moosas_inputs, moosas_runtime, result_maps
from .daylight_analysis import sensitivity, tables
from .exchange_files import record, write_or_check
from .exchange_session import directory
from .moosas_light import profiles, session
from .source_refs import file_hash

LIMITS = (
    "One isolated room under the stated overcast sky. Template optics and sky levels are assumptions.",
    "Native values have equal weights. Nested cells use clipped floor areas at the native workplane height.",
    "Changes are alternative minus baseline. The spread describes only the tested passes and is not an error bound.",
    "No glare, direct sun, annual availability, electric lighting, controls, energy savings or compliance assessment.",
    "HOLD preserves sensitivity failures. No automatic design recommendation.",
)


def _save(root, key, selection, calc, files, verify):
    info = daylight_cases.archive(root, key, selection, calc, files, verify)
    native = calc.records["native.json"]
    return dict(
        **info,
        workplane_above_floor_m=native["workplane_above_floor_m"],
        warnings=native["warnings"],
        means_lux={k: v["mean_lux"] for k, v in calc.report["statistics"].items()},
        points={k: v["points"] for k, v in calc.report["statistics"].items()},
    )


def _audit(source, scenario, settings, out, *, frame, compare, epw, blender, sheet, map_targets, verify):
    root = directory(out, verify)
    case, digest, data = moosas_inputs.document(scenario)
    config, key, options = moosas_inputs.document(settings, "daylight review")
    profiles.validate(options)
    selected = result_maps.targets(map_targets)
    if selected and data.get("glazing_source") != "model":
        raise ValueError("Maps require measured model glazing")
    if sheet is not None:
        from . import daylight_plots

        register = daylight_plots.register(sheet, frame)
    models, results, changed, weather = daylight_cases.solve(
        source,
        (case, digest, data),
        (config, key, options),
        frame=frame,
        compare=compare,
        epw=epw,
        blender=blender,
        execute=session.execute,
    )
    pair, delta = None, None
    if compare is not None:
        base, option = results["baseline"], results["alternative"]
        pair = sensitivity.pair(base.fields, option.fields, base.report, option.report)
        pair.update(changed)
        delta = tables.change(base.fields, option.fields)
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
    if selected:
        from .result_maps import daylight

        summary["maps"] = daylight.issue(
            root, models, results, summary, files, selected, verify, blender=blender
        )
    record(root, "daylight.json", dict(**summary, files=files), verify)
    return dict(**summary, replayed=verify, artifacts=sorted([*files, "daylight.json"]))


def run(
    source,
    scenario,
    settings,
    out,
    *,
    frame,
    compare=None,
    epw=None,
    blender=None,
    sheet=None,
    map_targets=None,
):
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
        map_targets=map_targets,
        verify=False,
    )


def verify(
    source,
    scenario,
    settings,
    run_dir,
    *,
    frame,
    compare=None,
    epw=None,
    blender=None,
    sheet=None,
    map_targets=None,
):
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
        map_targets=map_targets,
        verify=True,
    )
