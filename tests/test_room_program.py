"""Independent arithmetic for a hypothetical programme. No design rates supplied."""

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pytest

from bsa.roomair import annual, design, program

ROOT = Path(__file__).resolve().parents[1]


def test_licensed_source():
    path = Path(program.__file__).parent
    meta = json.loads((path / "ventilation-source.json").read_bytes())
    assert (
        hashlib.sha256((path / "ventilation.LICENSE").read_bytes()).hexdigest()
        == meta["sha256"]["LICENSE.md"]
    )
    assert len(meta["revision"]) == 40


@pytest.fixture
def b():
    b = json.loads((ROOT / "benchmarks/low-speed/brief.json").read_bytes())
    b["loads"]["latent_w_m2"] = 0
    oa = dict(
        lps_person=4,
        lps_m2=0.4,
        ach=0.6,
        fixed_lps=6,
        method="Sum",
        fan_pa=100,
        fan_efficiency=0.5,
    )
    use = dict(m2_person=9, sensible_w_person=70, latent_w_person=45, outdoor=oa)
    b["room_program"] = dict(
        uses={"OFFICE": use}, rooms={}, basis="assumption", source="Regression only"
    )
    return b


ROOM = dict(
    kind="OFFICE",
    id="source-001",
    key="Z001",
    net_area_m2=20,
    h=3,
    glass_m2=2,
    base=False,
    roof=False,
    facade_m=4,
)


def test_sum_and_maximum_are_distinct(b):
    prog = b["room_program"]
    program.validate(prog, [ROOM])
    d = program.requirements(ROOM, b)
    assert d["people"] == 3
    assert d["components_lps"] == dict(people=12, area=8, fixed=6, volume=10)
    assert d["outdoor_lps"] == 36 and d["fan_each_w"] == pytest.approx(7.2)
    prog["uses"]["OFFICE"]["outdoor"]["method"] = "Maximum"
    assert program.requirements(ROOM, b)["outdoor_lps"] == 12


def test_one_more_person_changes_duty_and_fan_heat_once(b):
    design.validate(b)
    before = design.duty(ROOM, b)
    b["room_program"]["rooms"][ROOM["id"]] = dict(
        people=4, source="Signed headcount change"
    )
    after = design.duty(ROOM, b)
    mass = 0.004 * 1.2
    assert after["sensible_w"] - before["sensible_w"] == pytest.approx(
        70 + 0.8 + mass * 1006 * (33 - 24)
    )
    assert after["latent_w"] - before["latent_w"] == pytest.approx(
        45 + mass * 2500000 * 0.004
    )
    assert after["heating_w"] - before["heating_w"] == pytest.approx(mass * 1006 * 30)
    assert after["program"]["count_basis"] == "specified"


@pytest.mark.parametrize(
    "field,value",
    [
        ("fan_pa", 0),
        ("lps_person", -1),
        ("fan_efficiency", 1.2),
        ("ach", math.inf),
        ("fixed_lps", False),
        ("method", "none"),
    ],
)
def test_bad_air_basis_is_rejected(b, field, value):
    p = b["room_program"]
    p["uses"]["OFFICE"]["outdoor"][field] = value
    with pytest.raises(ValueError):
        program.validate(p, [ROOM])


def test_ambiguous_baseline_or_invalid_source(b):
    b["loads"]["latent_w_m2"] = 4
    with pytest.raises(ValueError, match="zero latent"):
        design.validate(b)
    p = b["room_program"]
    for update in (
        dict(rooms={"missing": {"people": 1}}),
        dict(source=""),
        dict(rooms={"source-001": {"people": True, "source": "s"}}),
        dict(rooms={"source-001": {"people": 1}}),
        dict(uses={}),
    ):
        with pytest.raises(ValueError):
            program.validate(dict(p, **update), [ROOM])


def test_hourly_flow_power_and_people_gain_checks(b):
    awake = np.tile(np.array([True, False]), 4380)
    data = {
        ("Z001", program.FLOW): awake * 0.036,
        ("Z001", program.POWER): awake * 14.4 * 3600,
        ("Z001SENSIBLE", program.SENSIBLE): awake * 210.0 * 3600,
        ("Z001LATENT", program.LATENT): awake * 135.0 * 3600,
    }

    def read(zone, code, *args):
        return data[zone, code]

    result, _ = program.reconcile(ROOM, b, awake, read, annual.equal)
    assert result["vent_fans_kwh"] == pytest.approx(4380 * 0.0144)
    assert result["occupied_hours"] == 4380 and result["max_off_lps"] == 0
    for vector in data.values():
        vector[[0, 1]] = vector[[1, 0]]
        with pytest.raises(ValueError, match="Z001"):
            program.reconcile(ROOM, b, awake, read, annual.equal)
        vector[[1, 0]] = vector[[0, 1]]
