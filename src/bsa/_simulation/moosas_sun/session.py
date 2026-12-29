"""One trusted worker and two independent year checks per observed room."""

from dataclasses import dataclass

from .. import moosas_runtime
from ..annual_daylight import comparison, tables
from ..moosas_case import job
from ..source_refs import file_hash
from . import climate, evidence, manifest, optical, profiles, reconstruction


@dataclass(frozen=True)
class Calculation:
    fields: dict
    records: dict
    files: dict

    @property
    def report(self):
        return self.records["assessment.json"]


def _collect(folder, request, settings, options, sensors, native, rad, hashes):
    root = folder / "products"
    geometry = request["geometry"]
    site = request["weather"]
    files = {
        "geometry.ttl": (folder / "geometry.ttl").read_bytes(),
        "analysis.ttl": (root / "analysis.ttl").read_bytes(),
    }
    records = {"inputs.json": request}
    fields = {}
    audit = {}
    warnings = None
    for key, params in options["passes"].items():
        directory = root / key
        prefix = key + "/"
        local = manifest.inspect(directory, rad, hashes, site, len(sensors[key]), params, native[key])
        records[prefix + "native.json"] = local
        for name in manifest.SHARED:
            content = (directory / name).read_bytes()
            if files.setdefault(name, content) != content:
                raise ValueError("Annual scene, sun or weather changed between grids")
        notes = climate.warnings(
            local["commands"][0].get("warnings"), files["weather.wea"], options["occupied"]
        )
        if warnings is not None and notes != warnings:
            raise ValueError("Different weather diagnostics between grids")
        warnings = notes
        trial = optical.inspect(files, local["optics"], geometry, params["sky_subdivision"])
        if records.setdefault("optics.json", trial) != trial:
            raise ValueError("Inconsistent optical scene between grids")
        fields[key], total, direct = evidence.assess(
            directory, geometry, sensors[key], options["occupied"], settings
        )
        check = reconstruction.reconstruct(
            directory, params, site, options["occupied"], settings["thresholds"], total, direct
        )
        records[prefix + "reconstruction.json"] = check
        audit[key] = {
            k: v for k, v in check.items() if k not in ("matrices", "examples", "solar_axis", "tolerances")
        }
        del total, direct
        for name in (*evidence.CSV, *evidence.ARRAYS, "sensors.pts"):
            files[prefix + name] = (directory / name).read_bytes()
        files[prefix + "points.csv"] = tables.points(fields[key])
        files[prefix + "hourly.csv"] = tables.hourly(fields[key], options["occupied"])
        files[prefix + "monthly.csv"] = tables.monthly(fields[key], options["occupied"])
    if files["weather.wea"] != (folder / "weather.wea").read_bytes():
        raise ValueError("Annual WEA was changed")
    report = comparison.grids(fields, settings["max_grid_difference"])
    report["reconstruction"] = audit
    for key, check in audit.items():
        if any(check["changed_annual_class_indices"].values()):
            report["violations"].append("precision:" + key)
            report["status"] = "hold"
    if warnings:
        report["weather_warnings"] = warnings
        report["violations"].append("weather:unusually_bright")
        report["status"] = "hold"
    records["assessment.json"] = report
    return Calculation(fields, records, files)


def execute(folder, model, geometry, scenario, epw, settings):
    options = profiles.options(settings)
    sensors = profiles.sensors(geometry, options)
    request = job.stage(folder, model, geometry, scenario, epw, inspect_weather=climate.convert)
    wea = file_hash(folder / "weather.wea")
    rad = moosas_runtime.locate().parents[1] / "MoosasPy/libs/radiance/windows-x86_64"
    hashes = manifest.identity(rad)
    env = dict(PATH=str(rad / "bin"), RAYPATH=str(rad / "lib"), OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    native = job.invoke(
        folder, "daylight-year", dict(request, daylight_year=options), epw, environment=env, timeout=1500
    )
    if hashes != manifest.identity(rad) or file_hash(folder / "weather.wea") != wea:
        raise ValueError("Radiance installation or weather changed during job")
    return _collect(folder, request, settings, options, sensors, native, rad, hashes)
