"""Bind outdoor duty, zone assignment and hourly end uses without charging fans twice."""

import csv
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest
from bsa.readback.codec import load_json

from bsa import work_area, workspace
from bsa.roomair import design, intake
from bsa.roomair.intake import audit, measure, objects
from bsa.roomair.optimization import build, choices

DEMO = workspace.ROOT / "examples/optimization/roomair-config.json"


def proposal():
    return dict(
        source="Example separate supply and background infiltration",
        background_ach=0.7,
        zones={"Z001": dict(flow_l_s=10.0, pressure_pa=130.0, total_efficiency=0.6)},
    )


@pytest.mark.parametrize(
    "key,value",
    [
        ("flow_l_s", False),
        ("flow_l_s", 0),
        ("flow_l_s", -2),
        ("pressure_pa", float("inf")),
        ("pressure_pa", -1),
        ("pressure_pa", "130"),
        ("total_efficiency", 0),
        ("total_efficiency", True),
        ("total_efficiency", 1.1),
        ("total_efficiency", float("nan")),
        ("other", 1),
    ],
)
def test_input(key, value):
    spec = proposal()
    spec["zones"]["Z001"][key] = value
    with pytest.raises(ValueError):
        choices.validate(dict(load_json(DEMO), outdoor_air=spec))


@pytest.mark.parametrize(
    "patch",
    [
        {"source": ""},
        {"background_ach": -0.01},
        {"background_ach": False},
        {"zones": {}},
        {"duplicate": {}},
        {},
    ],
)
def test_known_served_rooms(patch):
    with pytest.raises(ValueError):
        intake.validate(dict(proposal(), **patch), [dict(key="Z002")])


def test_outdoor_load_components_and_unserved_neighbor():
    c = load_json(DEMO)
    source = proposal()
    baseline, _ = choices.resolve(c, c["baseline"])
    brief, _ = choices.resolve(dict(c, outdoor_air=source), c["baseline"])
    source["zones"]["Z001"]["flow_l_s"] = 500
    room = dict(key="Z001", net_area_m2=15, glass_m2=2, h=2.6, facade_m=4, base=True, roof=False)
    before, after = (design.duty(room, b) for b in (baseline, brief))
    assert after["sensible_w"] - before["sensible_w"] == pytest.approx(0.012 * 1006 * 8.5 + 1.3 / 0.6)
    assert after["heating_w"] - before["heating_w"] == pytest.approx(0.012 * 1006 * 29.8)
    assert after["latent_w"] - before["latent_w"] == pytest.approx(120)
    assert "outdoor_air" not in before
    with pytest.raises(ValueError):
        design.duty(room, brief, central_outdoor=True)
    brief["_intake"]["background_ach"] = 0
    tight = design.duty(room, brief)
    assert after["latent_w"] - tight["latent_w"] == pytest.approx(15 * 2.6 * 0.7 * 1.2 / 3600 * 10000)
    other = dict(room, key="Z002")
    assert design.duty(other, baseline) == design.duty(other, brief)
    assert c == load_json(DEMO)


def test_independent_object_check_does_not_accept_equal_watts():
    b = dict(load_json(DEMO)["brief"], _intake=proposal())
    rooms = [dict(key="Z001")]
    lines = ["ZoneInfiltration:DesignFlowRate,Z001Air,Z001,Constant,AirChanges/Hour,,,,0.7,1,0,0,0;"]
    objects.append(lambda *a: lines.append(",".join(map(str, a)) + ";"), b["_intake"], rooms)
    original = "\n".join(lines)
    path = Mock()
    path.read_text.return_value = original
    audit.check_idf(path, b, rooms)
    for f in (
        original.replace("130.0,0.6", "65.0,0.3"),
        original.replace("Intake", "Balanced"),
        original.replace("0.7,", "0.2,"),
        original.replace("0.01,", "0.02,"),
        original + lines[1],
        original + lines[0],
        original.split(";")[0] + ";",
    ):
        path.read_text.return_value = f
        with pytest.raises(ValueError):
            audit.check_idf(path, b, rooms)


def test_single_hour_of_missing_defrost_is_detected():
    meter = np.full(8760, 4.0)

    def read(key, field):
        return meter if key is None else np.ones(8760)

    totals = measure._heating(["Z001"], read)
    assert sum(totals.values()) == pytest.approx(4 * 8760 / 3.6e6)
    meter[421] -= 1
    with pytest.raises(ValueError, match="heating end uses"):
        measure._heating(["Z001"], read)


@pytest.mark.skipif(
    not (os.getenv("BSA_TEST_ROOM_AIR_DATA") and os.getenv("BSA_TEST_ENERGYPLUS")),
    reason="Local normalized Swiss Dwellings 14870, Zurich weather and EnergyPlus 25.2 required",
)
def test_native_replay_of_separate_fan_heating_and_zone_flows(monkeypatch):
    source = Path(os.environ["BSA_TEST_ROOM_AIR_DATA"])
    c = load_json(DEMO.with_name("roomair-low-static.json"))
    spec = proposal()
    spec["zones"].update(Z002=dict(spec["zones"]["Z001"]), Z003=dict(spec["zones"]["Z001"], flow_l_s=15.0))
    c["outdoor_air"] = spec
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        for name in ("building.json", "Zurich.epw"):
            shutil.copyfile(source / name, root / name)
        e = build(
            c,
            model=root / "building.json",
            epw=root / "Zurich.epw",
            energyplus=Path(os.environ["BSA_TEST_ENERGYPLUS"]),
        )
        a = dict(e.baseline)
        a.update({f"heating.Z{i:03d}": "warm" for i in (1, 2, 4, 5, 7)})
        out = root / "annual"
        result = e.evaluate(a, out)
        assert e.verify(a, out) == result
        assert set(result["metrics"]) == set(e.units)
        assert result["metrics"]["electricity_kwh"] == pytest.approx(15617.13347, rel=1.0e-6)
        assert result["metrics"]["ventilation_fan_kwh"] == pytest.approx(0.035 * 130 / 0.6 * 8.76)
        assert result["details"]["sensitivity_review"] == ["Z001"]
        d = result["details"]["outdoor_air"]
        assert d["volume_m3"] == pytest.approx(0.035 * 3600 * 8760)
        assert d["all_zone_heating_electricity"]["defrost_kwh"] == pytest.approx(1011.31339, rel=1.0e-6)
        with (out / "zones.csv").open(encoding="utf8") as stream:
            rows = list(csv.DictReader(stream))
        assert [float(r["intake_l_s"]) for r in rows] == [10, 10, 15, 0, 0, 0, 0]
        assert sum(float(r["ventilation_fan_kwh"]) for r in rows) == pytest.approx(66.43)
        b, _ = choices.resolve(c, a)
        with closing(sqlite3.connect(out / "base/eplusout.sql")) as con:
            try:
                keys = [r["zone"] for r in rows]
                audit.nominal(con, b, keys)
                con.execute("UPDATE NominalVentilation SET DesignLevel=0.009")
                with pytest.raises(ValueError, match="NominalVentilation"):
                    audit.nominal(con, b, keys)
            finally:
                con.rollback()
