"""Confirm that only solver sampling differs between two annual runs."""

from .annual_daylight import stability, tables
from .exchange_files import record, write_or_check


def review(primary, check, tolerance):
    if primary.weather != check.weather or primary.models.keys() != check.models.keys():
        raise ValueError("Profile check requires unchanged models and weather")
    common = [
        "geometry.ttl",
        "analysis.ttl",
        "scene.rad",
        "black.rad",
        "coefficients.rad",
        "weather.wea",
        "suns.rad",
        "sunmods.txt",
    ]
    common.extend(
        key + "/" + name
        for key in ("coarse", "refined")
        for name in ("sensors.pts", "sensors.csv", "time_axis.csv", "illuminance_direct.npy")
    )
    for name, item in primary.models.items():
        a = primary.results[name]
        b = check.results[name]
        if (
            item.digest != check.models[name].digest
            or a.records["inputs.json"] != b.records["inputs.json"]
            or a.records["optics.json"] != b.records["optics.json"]
            or any(a.files[f] != b.files[f] for f in common)
        ):
            raise ValueError("Annual profile comparison changed the source, scene, grid or direct path")
    return stability.review(
        {k: v.fields for k, v in primary.results.items()},
        {k: v.fields for k, v in check.results.items()},
        tolerance,
    )


def save(root, primary, check, audit, files, verify):
    files["precision.json"] = record(root, "precision.json", audit, verify)
    for name, calc in primary.results.items():
        for key in ("coarse", "refined"):
            path = f"check/{name}/{key}/precision.csv"
            data = tables.differences(calc.fields[key], check.results[name].fields[key])
            files[path] = write_or_check(root, path, data, verify)
