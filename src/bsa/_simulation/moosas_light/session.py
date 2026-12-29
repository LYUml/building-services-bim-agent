"""Generate and independently inspect one optical case in a clean directory."""

from dataclasses import dataclass

from ..daylight_analysis import sensitivity, tables
from ..daylight_analysis.metrics import Field
from ..moosas_case import job
from . import results, sampling, scene, trace


@dataclass(frozen=True)
class Calculation:
    fields: dict[str, Field]
    records: dict[str, dict]
    files: dict[str, bytes]

    @property
    def report(self):
        return self.records["assessment.json"]


def execute(folder, model, geometry, scenario, epw, settings):
    request, native = job.execute(folder, model, geometry, scenario, epw, daylight_only=True)
    products = folder / "products"
    raw = {
        name: (products / name).read_bytes()
        for name in (
            "model.rad",
            "native.rgb",
            "daylight.csv",
            "grid.input",
            "analysis.ttl",
        )
    }
    raw["geometry.ttl"] = (folder / "geometry.ttl").read_bytes()
    inspection = scene.inspect(raw["model.rad"], request, native["optics"])
    points = sampling.workplanes(request, native, raw["grid.input"], settings)
    outputs, evidence = trace.calculate(folder / "trace", raw["model.rad"], points, settings["profile"])
    raw.update(outputs)
    room = dict(loops_m=model.spaces[0].loops_m, floor_m=geometry["floor_m"])
    fields = results.read(points, raw, native, room, scenario["daylight"])
    report = sensitivity.assess(fields, settings, scenario["daylight"]["diffuse_horizontal_lux"])
    records = {
        "inputs.json": request,
        "native.json": native,
        "optics.json": inspection,
        "traces.json": evidence,
        "assessment.json": report,
    }
    raw["readings.csv"] = tables.readings(fields)
    raw["cells.csv"] = tables.cells(fields)
    return Calculation(fields, records, raw)
