"""Tie equipment and optical decisions to zone identities, fan meters and occupied space."""

from copy import deepcopy
import os
import shutil
from pathlib import Path
import sys

import pytest

from bsa import routing_site, work_area, workspace
from bsa import design_search_workflow as study
from bsa.readback.codec import dump_json, load_json
from bsa.service_routes import fixtures
from bsa.system_design import thermal_input
from bsa.system_design.domain import Domain
from bsa.system_design.thermal import Thermal

EXAMPLES = workspace.ROOT / "examples"
DEMO = EXAMPLES / "optimization"
OFFICE = EXAMPLES / "routing-site/office.ifc"
EPW = EXAMPLES / "annual-energy/USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw.gz"
IES = EXAMPLES / "lighting/synthetic-1000cd.ies"
ENGINE = os.getenv("BSA_TEST_ENERGYPLUS")
HOME = os.getenv("BSA_TEST_ROOM_AIR_DATA")
native = pytest.mark.skipif(not ENGINE, reason="Explicit EnergyPlus engine required")


@pytest.fixture
def host(monkeypatch):
    with work_area.scratch() as folder:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(folder))
        yield folder


def _trim(p):
    p["routing"].update(paths_per_exit=1, layouts_per_assignment=1)
    d = p["distribution"]
    d["fans"].pop("high")
    del d["sizing"]["compact"], d["sizing"]["large"]
    return p


@pytest.fixture(scope="module")
def office():
    pytest.importorskip("ifcopenshell")
    p = _trim(load_json(DEMO / "office-annual-distribution.json"))
    files = dict(model=OFFICE, annual=DEMO / "annual-config.json", epw=EPW,
                 energyplus=Path(sys.executable), ies=IES, optics=DEMO / "office-layouts.json")
    site = routing_site.build(p["site"], model=OFFICE)
    thermal = Thermal(files, p["distribution"], site, Path(sys.executable).parent)
    domain = Domain(p, site, annual=thermal)
    thermal.domain = domain
    return p, thermal, domain


def test_equal_watts_reuse_heat_only_and_retain_geometry(office):
    p, thermal, d = office
    x = dict(d.baseline, lighting="distributed")
    y = dict(x, lighting="linear")
    cases = d.assemble(x)
    key = thermal._bind(x, *cases)
    assert thermal._bind(y, *cases) == key
    assert thermal._bind(dict(x, lighting="dense"), *cases) != key
    assert thermal._bind(dict(x, heating="setback"), *cases) != key
    expected = {"Office": 24, "East": 15, "Annex": 12}
    duty = thermal.requests[key]["zones"]
    assert {z: r["flow_l_s"] for z, r in duty.items()} == pytest.approx(expected)
    assert all(r["pressure_pa"] % 5 == 0 for r in duty.values())
    assert sum(r["flow_l_s"] * r["pressure_pa"] / r["total_efficiency"] / 1000
               for r in duty.values()) == pytest.approx(sum(r["design"]["fan_w"] for r in cases[1]))
    study = thermal.lights.study
    lamps = {}
    for name, scenes in study.scenes.items():
        lamps[name] = fixtures.design(d.grid.site, study.config, scenes, thermal.lights.settings)
    assert len(lamps["dense"][0]) == 34
    assert len(lamps["distributed"][0]) == len(lamps["linear"][0]) == 17
    assert any("East-L3-1" in f for f in lamps["dense"][1])
    assert lamps["linear"][1] and not lamps["distributed"][1]
    gap = thermal.lights.settings["clearance_m"]
    assert any(fixtures.conflicts(d.grid, item, lamps["distributed"][0], gap) for item in d.trees.values())
    assert thermal.jobs.template["options"]["lighting"]["linear"] == pytest.approx(40 / 6)
    new = thermal_input.bind(thermal.jobs.template, p["distribution"]["operation"], duty)
    vent = new["project"]["building"]["operation"]["ventilation"]
    assert "fan_pressure_rise_pa" not in vent and "fan_total_efficiency" not in vent
    assert "fans_by_zone" not in thermal.jobs.template["project"]["building"]["operation"]["ventilation"]


@pytest.mark.parametrize("defect", ["zone", "duplicate", "flow", "budget", "control", "increment", "omitted"])
def test_invalid_annual_coverage_and_control(office, defect):
    p, thermal, d = office
    p = deepcopy(p)
    site = deepcopy(d.grid.site)
    op = p["distribution"]["operation"]
    control = p["distribution"]["controls"]["hold"]
    files = dict(thermal.jobs.files)
    {
        "zone": lambda: op["zones"].pop(next(iter(op["zones"]))),
        "duplicate": lambda: op["zones"].update(dict.fromkeys(op["zones"], "Annex")),
        "flow": lambda: site["rooms"][0].update(flow_l_s=2),
        "budget": lambda: op.update(max_simulations=0),
        "control": lambda: control.update(mode="reset"),
        "increment": lambda: control.pop("step_pa"),
        "omitted": lambda: op.pop("lighting"),
    }[defect]()
    with pytest.raises(ValueError):
        engine = Thermal(files, p["distribution"], site, Path(sys.executable).parent)
        Domain(p, site, annual=engine)


def test_limit_checked_before_simulation(host, office):
    p, _, _ = office
    p = deepcopy(p)
    operation = p["distribution"]["operation"]
    del operation["lighting"]
    operation["max_simulations"] = 1
    p["policy"]["constraints"] = p["policy"]["constraints"][:2]
    path = host / "case.json"
    dump_json(path, p)
    with pytest.raises(ValueError, match="exceed the declared simulation budget"):
        study.run(path, host / "blocked", model=OFFICE, annual=DEMO / "annual-config.json",
                  epw=EPW, energyplus=Path(sys.executable))
    assert not (host / "blocked/annual").exists()


@native
def test_annual_intake_uses_facility_meter_once(host):
    pytest.importorskip("ifcopenshell")
    p = _trim(load_json(DEMO / "office-annual-distribution.json"))
    del p["distribution"]["operation"]["lighting"]
    p["policy"]["constraints"] = p["policy"]["constraints"][:2]
    p["policy"]["search"] = dict(method="adaptive", max_evaluations=2)
    inputs = dict(model=OFFICE, annual=DEMO / "annual-config.json", epw=EPW, energyplus=Path(ENGINE))
    path, out = host / "office.json", host / "study"
    dump_json(path, p)
    result = study.run(path, out, **inputs)
    replay = study.verify(path, out, **inputs)
    assert result["selection"] == replay["selection"]
    log = load_json(out / "simulations.json")
    assert log["supply_fan_in_facility_meter"] and len(log["assignments"]) == 2
    assert len(log["results"]) <= 2
    for row in load_json(out / "search.json")["candidates"]:
        m = row["metrics"]
        uid = log["assignments"][row["id"]]
        calculated = load_json(out / "annual" / uid / "result.json")["metrics"]
        assert m["electricity_kwh"] == calculated["electricity_kwh"]
        assert m["electricity_kwh"] == pytest.approx(
            sum(m[k] for k in ("ptac_kwh", "equipment_kwh", "lighting_kwh", "ventilation_fan_kwh")))
        assert m["ventilation_fan_kwh"] == pytest.approx(m["fan_design_w"] * 2.714)


@native
@pytest.mark.skipif(not HOME, reason="Swiss Dwellings survey required")
def test_existing_units_exclude_original_terminal_locations(host):
    from bsa.distribution_model.project import project
    from bsa.roomair import coordination
    from bsa.roomair.optimization import choices, planning

    p = _trim(load_json(DEMO / "swiss-annual-distribution.json"))
    for name in ("building.json", "Zurich.epw"):
        shutil.copyfile(Path(HOME) / name, host / name)
    files = dict(model=host / "building.json", annual=DEMO / "swiss-intake.json",
                 epw=host / "Zurich.epw", energyplus=Path(ENGINE))
    site = routing_site.build(p["site"], model=files["model"])
    thermal = Thermal(files, p["distribution"], site, None)
    fixed = thermal.occupied.reserve(host, False)
    dump_json(host / "site.json", fixed)
    assert fixed == thermal.occupied.reserve(host, True)
    assert len(fixed["nodes"]) < len(site["nodes"])
    assert len(fixed["edges"]) < len(site["edges"])
    assert fixed["terminals"] != site["terminals"]
    assert not fixed["failures"]
    template = load_json(files["annual"])
    brief, rank = choices.resolve(template, thermal.baseline)
    model = load_json(files["model"])
    _, plan = planning.plan(model, brief, rank)
    occ = coordination.occupancy(model, template, thermal.baseline, plan, site)
    for source in (site, fixed):
        d = Domain(p, source, annual=thermal)
        assert d.layouts
        for key in d.layouts:
            trees, cases = d.assemble(dict(d.baseline, layout=key))
            supply, _ = project(grid=d.grid, trees=trees, results=cases)
            gaps = coordination.interferences(occ, supply)
            assert bool(gaps["failures"]) == (source is site)
            assert (gaps["minimum_gap_m"] >= gaps["clearance_m"] - 1e-7) == (source is fixed)
