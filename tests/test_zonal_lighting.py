"""Equal whole-floor watts must not alias different zone loads."""

from copy import deepcopy
import os
from pathlib import Path

import pytest

from bsa import annual_energy, annual_evaluator, routing_site, work_area, workspace
from bsa.annual_evaluator import options
from bsa.optimization.optics import Optics
from bsa.readback.codec import dump_json, load_json
from bsa.system_design.thermal import Thermal

EXAMPLES = workspace.ROOT / "examples"
DEMO = EXAMPLES / "optimization"
OFFICE = EXAMPLES / "routing-site/office.ifc"
EPW = EXAMPLES / "annual-energy/USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw.gz"
IES = EXAMPLES / "lighting/synthetic-1000cd.ies"


def spec():
    data = load_json(DEMO / "office-layouts.json")
    data.update(power_basis="replace_template_zone_lpd_from_ies_input_watts", baseline="wide", layouts={
        "wide": {"Office": [4, 2], "East": [3, 2], "Annex": [2, 2]},
        "alternate": {"Office": [2, 4], "East": [3, 2], "Annex": [2, 2]},
        "shift": {"Office": [3, 2], "East": [4, 2], "Annex": [2, 2]},
    })
    return data


def test_power_is_room_specific_even_with_equal_building_totals():
    cfg = load_json(DEMO / "annual-config.json")
    optics = Optics(spec(), cfg, IES, None)
    assert set(optics.mean_density.values()) == {720 / 102}
    assert optics.config["options"]["lighting"]["wide"] == pytest.approx(
        dict(Office=320/48, East=240/30, Annex=160/24))
    project, _ = options.prepare(optics.config, None)
    choice = dict(optics.config["baseline"], lighting="shift")
    variant = options.project_for(project, optics.config["options"], choice)
    assert variant["building"]["baseline_lighting_w_m2"] == pytest.approx(
        dict(Office=240/48, East=320/30, Annex=160/24))
    original = load_json(DEMO / "office-layouts.json")["power_basis"]
    with pytest.raises(ValueError, match="common lighting"):
        Optics(dict(spec(), power_basis=original), cfg, IES, None)


@pytest.mark.parametrize("value", [None, -1, True])
def test_no_missing_or_nonphysical_zone_values(value):
    cfg = Optics(spec(), load_json(DEMO / "annual-config.json"), IES, None).config
    damaged = deepcopy(cfg)
    for obj in (damaged["options"]["lighting"]["shift"], cfg["project"]["building"]["baseline_lighting_w_m2"]):
        if value is None:
            del obj["Office"]
        else:
            obj["Office"] = value
    with pytest.raises(ValueError):
        options.prepare(damaged, None)
    with pytest.raises(ValueError):
        annual_energy.validate(cfg["project"])


@pytest.mark.skipif(not os.getenv("BSA_TEST_ENERGYPLUS"), reason="Explicit EnergyPlus host required")
def test_cache_and_actual_hourly_lighting(monkeypatch):
    pytest.importorskip("ifcopenshell")
    engine = Path(os.environ["BSA_TEST_ENERGYPLUS"])
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        p = load_json(DEMO / "office-annual-distribution.json")
        site = routing_site.build(p["site"], model=OFFICE)
        dump_json(root / "lights.json", spec())
        files = dict(model=OFFICE, annual=DEMO / "annual-config.json", epw=EPW,
                     energyplus=engine, optics=root / "lights.json", ies=IES)
        thermal = Thermal(files, p["distribution"], site, root)
        keys = thermal.equivalent_lighting
        assert keys["alternate"] == keys["wide"] != keys["shift"]
        config = thermal.jobs.template
        evaluate = annual_evaluator.build(config, epw=EPW, energyplus=engine, model=OFFICE)
        results = {}
        for key in ("wide", "shift"):
            choice, folder = dict(evaluate.baseline, lighting=key), root / key
            r = evaluate.evaluate(choice, folder)
            assert r == evaluate.verify(choice, folder)
            assert r["metrics"]["lighting_kwh"] == pytest.approx(.72 * 2714)
            assert load_json(folder / "annual.json")["checks"]["lighting_per_zone_hourly_profile"]
            results[key] = r["metrics"]
        assert abs(results["wide"]["ptac_kwh"] - results["shift"]["ptac_kwh"]) > .1
