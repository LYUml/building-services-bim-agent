"""Issue or regenerate a fixed-state annual daylight comparison for saved models."""

from dataclasses import dataclass

from . import (
    daylight_cases,
    daylight_precision,
    moosas_inputs,
    moosas_runtime,
    result_maps,
)
from .annual_daylight import comparison, tables
from .exchange_files import record, write_or_check
from .exchange_session import directory
from .moosas_sun import profiles, session

LIMITS = (
    "Single isolated room. Net glass excludes frames. Template optical properties and occupancy are assumptions.",
    "Local standard time. One 8760-hour weather year mapped to 2001 weekdays. No holidays or daylight saving.",
    "Static optical state. No blinds operation, glare, LM-83 assessment, energy savings or compliance finding.",
    "Area fractions use clipped cells. Changes are alternative minus baseline. Tested grids give no error bound.",
    "HOLD retains numerical sensitivity. No automatic design recommendation.",
)


def _save(root, name, item, calc, files, verify):
    description = daylight_cases.archive(root, name, item, calc, files, verify)
    native = calc.records["refined/native.json"]
    checks = calc.records["refined/reconstruction.json"]
    return dict(
        **description,
        **(
            {"weather_warnings": calc.report["weather_warnings"]} if "weather_warnings" in calc.report else {}
        ),
        grids=calc.report["grids"],
        warnings=native["warnings"],
        reconstruction=calc.report["reconstruction"],
        solar_axis=checks["solar_axis"],
    )


def _compare(results, changed, settings):
    if "alternative" not in results:
        return None
    a, b = results["baseline"], results["alternative"]
    summary = comparison.pair(a.fields, b.fields, settings["max_grid_difference"])
    summary.update(changed)
    for case, calc in results.items():
        for issue in calc.report["violations"]:
            if f"{case}:{issue}" not in summary["violations"]:
                summary["violations"].append(f"{case}:{issue}")
                summary["status"] = "hold"
    return summary


@dataclass(frozen=True)
class Profile:
    models: dict
    results: dict
    pair: dict | None
    weather: str

    def publish(self, root, files, verify, prefix=""):
        cases = {
            k: _save(root, prefix + k, item, self.results[k], files, verify)
            for k, item in self.models.items()
        }
        if self.pair is not None:
            path = prefix + "comparison.json"
            files[path] = record(root, path, self.pair, verify)
            for name in ("coarse", "refined"):
                path = prefix + "change-" + name + ".csv"
                data = tables.differences(
                    self.results["baseline"].fields[name], self.results["alternative"].fields[name]
                )
                files[path] = write_or_check(root, path, data, verify)
        status = self.pair["status"] if self.pair is not None else cases["baseline"]["status"]
        return dict(cases=cases, comparison=self.pair, status=status)


def _audit(source, scenario, settings, out, *, frame, compare, epw, blender, map_targets, verify):
    root = directory(out, verify)
    case = moosas_inputs.document(scenario)
    path, digest, options = moosas_inputs.document(settings, "annual daylight")
    first, second = profiles.split(options)
    selected = result_maps.targets(map_targets)
    if selected and case[2].get("glazing_source") != "model":
        raise ValueError("Maps require measured model glazing")

    def calculate(config):
        models, results, changed, weather = daylight_cases.solve(
            source,
            case,
            (path, digest, config),
            frame=frame,
            compare=compare,
            epw=epw,
            blender=blender,
            execute=session.execute,
        )
        return Profile(models, results, _compare(results, changed, config), weather)

    main = calculate(first)
    if second:
        check = calculate(second)
        precision = daylight_precision.review(main, check, options["max_grid_difference"])
    if not verify:
        root.mkdir(parents=True, exist_ok=False)
    files = {"settings.json": record(root, "settings.json", options, verify)}
    report = main.publish(root, files, verify)
    if second:
        if not verify:
            (root / "check").mkdir()
        report["check"] = dict(profile=second["profile"], **check.publish(root, files, verify, "check/"))
        daylight_precision.save(root, main, check, precision, files, verify)
        report["precision"] = precision
        if "hold" in (report["check"]["status"], precision["status"]):
            report["status"] = "hold"
    summary = dict(
        schema="bsa.daylight-year-results/1",
        frame=frame,
        room=main.models["baseline"].geometry["room_uid"],
        scenario_sha256=case[1],
        settings_sha256=digest,
        weather_sha256=main.weather,
        profile=options["profile"],
        workplane_above_floor_m=options["workplane_height_m"],
        thresholds=options["thresholds"],
        runtime=moosas_runtime.identity(),
        **report,
        limitations=LIMITS,
        design_accepted=False,
    )
    if selected:
        from .result_maps import daylight

        result = check if second else main
        summary["maps"] = daylight.issue(
            root,
            result.models,
            result.results,
            summary,
            files,
            selected,
            verify,
            year=second or first,
            prefix="check/" if second else "",
            blender=blender,
        )
    record(root, "daylight-year.json", dict(**summary, files=files), verify)
    return dict(**summary, replayed=verify, artifacts=sorted([*files, "daylight-year.json"]))


def run(source, scenario, settings, out, *, frame, compare=None, epw=None, blender=None, map_targets=None):
    return _audit(
        source,
        scenario,
        settings,
        out,
        frame=frame,
        compare=compare,
        epw=epw,
        blender=blender,
        map_targets=map_targets,
        verify=False,
    )


def verify(
    source, scenario, settings, run_dir, *, frame, compare=None, epw=None, blender=None, map_targets=None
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
        map_targets=map_targets,
        verify=True,
    )
