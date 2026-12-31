"""Native observations, archived placements and optical/annual consistency."""

from copy import deepcopy
import json
from math import inf, nextafter
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from bsa import lighting, routing_site, service_routes, work_area, workspace
from bsa.building_design_workflow import lighting_records
from bsa.lifecycle import PriceBook
from bsa.optimization.optics import Optics
from bsa.readback.codec import load_json
from bsa.service_routes.grid import Grid
from bsa.source_refs import file_hash
from bsa.system_design.lighting import Layouts

EXAMPLES = workspace.ROOT / "examples"
DEMO = EXAMPLES / "optimization"
IES = EXAMPLES / "lighting/synthetic-1000cd.ies"


def _samples():
    scene = dict(sensors=[dict(id="first", position_m=[2, 1, 0.75]), dict(id="last", position_m=[1, 3, 0.75])],
                 simulation=dict(ambient_bounces=1, verification_bounces=2, ambient_divisions=64,
                                 verification_divisions=128, relative_tolerance=0.125),
                 targets=dict(average_lux=268.5, minimum_lux=179, minimum_over_average=2 / 3))
    return scene, dict(direct=b"0 0 0\n1 0 0", initial=b"0.875 0.875 0.875\n2 2 2", total=b"1 1 1\n2 2 2")


def test_rgb_and_exact_inclusive_thresholds():
    scene, passes = _samples()
    result = lighting.observations(scene, passes)
    assert all(result["checks"].values()) and result["numerical_stability"]["maximum_relative_change"] == .125
    assert result["sensors"] == [
        dict(id="first", x_m=2, y_m=1, z_m=.75, total_lux=179, direct_lux=0),
        dict(id="last", x_m=1, y_m=3, z_m=.75, total_lux=358, direct_lux=179 * .265)]
    for name, threshold in scene["targets"].items():
        scene["targets"][name] = nextafter(threshold, inf)
    scene["simulation"]["relative_tolerance"] = nextafter(.125, 0)
    assert not any(lighting.observations(scene, passes)["checks"].values())


@pytest.mark.parametrize("bad", [b"0 0 0", b"0 0 0\n1 1 1\n2 2 2", b"0 0 0\n1 2", b"0 0 0\n1 1 1 1",
                                 b"0 0 0\n1 NaN 1", b"0 0 0\n1 Inf 0", b"0 0 0\n0 -1 0",
                                 b"0 0 0\n1e308 0 0", b"0 0 0\ninvalid", None])
def test_rgb_requires_complete_finite_nonnegative_passes(bad):
    scene, samples = _samples()
    for name in samples:
        data = dict(samples)
        if bad is None:
            del data[name]
        else:
            data[name] = bad
        with pytest.raises(ValueError, match="Radiance"):
            lighting.observations(scene, data)


@pytest.fixture(scope="module")
def trial():
    if not (host := os.environ.get("BSA_TEST_RADIANCE_BIN")):
        pytest.skip("Radiance required for native optical trial")
    pytest.importorskip("ifcopenshell")
    spec = load_json(DEMO / "office-layouts.json")
    spec.update(baseline="distributed", layouts={"distributed": spec["layouts"]["distributed"]},
                power_basis="replace_template_zone_lpd_from_ies_input_watts")
    spec.update(sensors={k: [2, 2] for k in spec["sensors"]})
    spec["simulation"].update(ambient_bounces=1, verification_bounces=2,
                              ambient_divisions=64, verification_divisions=128)
    problem = load_json(DEMO / "office-annual-distribution.json")
    operation = problem["distribution"]["operation"]
    site = routing_site.build(problem["site"], model=EXAMPLES / "routing-site/office.ifc")
    routes = service_routes.generate(site, problem["routing"])
    domain = SimpleNamespace(grid=Grid(site), book=PriceBook(problem["prices"]),
                             trees=routes["trees"], layouts=routes["layouts"])
    study = Optics(spec, load_json(DEMO / "annual-config.json"), IES, Path(host))
    with work_area.scratch() as root:
        native = Layouts(study, operation)
        native.prepare(domain, root, verify=False)
        records = SimpleNamespace(config=study.config, domain=domain, operation=operation, root=root)
        saved = dict(variables={"lighting": ["distributed"]}, inputs={"ies": file_hash(IES)})
        yield records, saved, native


def test_derived_watts_and_route_conflicts_survive_recovery(trial, monkeypatch):
    records, saved, native = trial
    monkeypatch.setattr(lighting, "run", lambda *_: pytest.fail("linked studies must only inspect"))
    lights = lighting_records.recover(records, saved)
    assert lights.results == native.results and lights.reservations == native.reservations
    assert lights.results["distributed"]["zone_density_w_m2"] == pytest.approx(
        dict(Office=320 / 48, East=200 / 30, Annex=160 / 24))
    found = set()
    for route in records.domain.layouts:
        choices = dict(layout=route, lighting="distributed")
        expected, actual = [dict(metrics={}, failures=[], bill=[]) for _ in range(2)]
        native.apply(choices, expected)
        lights.apply(choices, actual)
        assert expected == actual
        assert actual["bill"][0]["quantity"] == 17
        found.add(any("conflicts with service" in error for error in actual["failures"]))
    assert found == {True, False}


def test_a_changed_room_allocation_cannot_keep_the_same_total_watts(trial):
    records, saved, _ = trial
    config = deepcopy(records.config)
    new = dict(Office=280 / 48, East=240 / 30, Annex=160 / 24)
    config["options"]["lighting"]["distributed"] = new
    config["project"]["building"].update(baseline_lighting_w_m2=new, variant_lighting_w_m2=new)
    with pytest.raises(ValueError, match="IES power density"):
        lighting_records.recover(SimpleNamespace(**dict(vars(records), config=config)), saved)


@pytest.mark.parametrize("defect,match", [
    ("coordinates", "reservations.json"), ("wattage", "photometry"), ("point", "observations"),
    ("stability", "observations"), ("sampling", "command"), ("raw", "raw samples"),
    ("failed", "command"), ("engine", "installations"), ("rays", "sensor grid"),
])
def test_stale_or_repackaged_lighting_data_is_rejected(trial, defect, match):
    records, saved, _ = trial
    folder = records.root / "lighting"
    sim = folder / "L001/R001/simulation"
    report = load_json(sim / "lighting.json")
    original = {}

    def update(path, data):
        original[path] = path.read_bytes()
        path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
        if path.parent == sim and path.name != "lighting.json":
            report["artifacts"][path.name] = file_hash(path)

    try:
        if defect == "coordinates":
            path = folder / "reservations.json"
            geometry = load_json(path)
            geometry["distributed"]["items"][0]["centre_m"][0] += .1
            update(path, geometry)
        elif defect == "wattage":
            next(iter(report["photometry"].values()))["input_watts"] += 1
        elif defect == "point":
            report["sensors"][0]["total_lux"] += .01
        elif defect == "stability":
            report["checks"]["numerical_stability"] = not report["checks"]["numerical_stability"]
        elif defect in ("sampling", "failed"):
            path = sim / "engine-calls.json"
            commands = load_json(path)
            if defect == "sampling":
                commands[-2]["command"][7] = "64"
            else:
                commands[0]["returncode"] = 1
            update(path, commands)
        elif defect == "raw":
            update(sim / "total-rgb.txt", b"0 0 0\n" * 4)
        elif defect == "engine":
            report["executable_sha256"]["rtrace"] = "0" * 64
        elif defect == "rays":
            update(sim / "sensors.pts", b"0 0 1 0 0 1\n" * 4)
        update(sim / "lighting.json", report)
        with pytest.raises(ValueError, match=match):
            lighting_records.recover(records, saved)
    finally:
        for path, contents in original.items():
            path.write_bytes(contents)
