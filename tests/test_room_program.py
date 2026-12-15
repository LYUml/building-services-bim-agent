"""Independent arithmetic for a hypothetical programme. No design rates supplied."""

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pytest

from bsa.roomair import annual, design, operation, program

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


@pytest.mark.parametrize(
    "hours", [[], [0], [25], [9.0], [True], [9, 9], None, "9", [10]]
)
def test_invalid_or_incomplete_operation(hours):
    with pytest.raises(ValueError):
        program.validate_hours(dict(operating_hours=hours, awake_hours=[9]))


def test_separate_daily_intervals_and_exclusive_end():
    s = dict(operating_hours=[24, 9, 8, 1, 3], awake_hours=[1, 9])
    assert program.periods(s) == {
        "air": "00-01, 02-03, 07-09, 23-24",
        "people": "00-01, 08-09",
    }
    entries = []
    for operating in [True, False]:
        program.schedule(lambda *a: entries.append(a), s, operating=operating)
    assert [x[1] for x in entries] == ["Running", "Occupied"]
    for line, name in zip(entries, ["operating_hours", "awake_hours"], strict=True):
        assert list(line[5::2]) == [f"Until: {h:02d}:00" for h in range(1, 25)]
        assert list(line[6::2]) == [int(h in s[name]) for h in range(1, 25)]


def test_ventilation_precedes_people_and_stops_after_them(b):
    s = b["simulation"]
    s.update(operating_hours=list(range(6, 19)), awake_hours=list(range(9, 18)))
    h = np.tile(np.arange(1, 25), 365)
    awake = (h >= 9) & (h <= 17)
    on = (h >= 6) & (h <= 18)
    values = {
        ("RUNNING", "Schedule Value"): on.astype(float),
        ("OCCUPIED", "Schedule Value"): awake.astype(float),
        ("Z001", program.FLOW): on * 0.036,
        ("Z001", program.POWER): on * 14.4 * 3600,
        ("Z001SENSIBLE", program.SENSIBLE): awake * 210.0 * 3600,
        ("Z001LATENT", program.LATENT): awake * 135.0 * 3600,
    }

    def val(name, code, *args):
        return values[name, code]

    verified = operation.verify_clock(s, h, awake, val, annual.equal)
    p, fans = program.reconcile(ROOM, b, awake, val, annual.equal, operating=verified)
    assert p["occupied_hours"] == 3285
    assert p["min_on_lps"] == 36 and p["max_off_lps"] == 0
    assert p["vent_fans_kwh"] == pytest.approx(4745 * 0.0144)
    assert "Air 05-18 / Occupied 08-17 local" in program.comment(p)
    emitted = []
    program.objects(lambda *a: emitted.append(a), "Z001", p)
    assert [x[4] for x in emitted[:-1]] == ["Occupied", "Occupied"]
    assert emitted[-1][3] == "Running"
    record = operation.record(s, awake, on, [fans, fans * 0 + 0.1, fans * 0, fans])
    assert record["available_h"] == 4745 and record["off_h"] == 4015
    assert record["off_kwh"] == pytest.approx(401.5)
    assert record["unoccupied_on_kwh"] == pytest.approx(1460 * 0.1144)
    for key, v in values.items():
        values[key] = np.roll(v, 1)
        with pytest.raises(ValueError):
            checked = operation.verify_clock(s, h, awake, val, annual.equal)
            program.reconcile(ROOM, b, awake, val, annual.equal, operating=checked)
        values[key] = v


def test_stopped_plant_and_occupied_unmet_hours():
    on = np.array([False, True, True, False])
    awake = np.array([False, False, True, False])
    times = np.array([[1, 0.4, 0.1, 0.0], [0, 0.3, 0.2, 1]])

    def verify(fail, durations):
        def val(key, name):
            return on * 7.0 + (1 if name == fail else 0)

        return operation.verify_room("Z", on, awake, durations, val, annual.equal)

    z = verify(None, times)
    assert z == pytest.approx(
        dict(
            all_heating_h=1.5,
            all_cooling_h=1.5,
            unoccupied_on_unmet_h=0.7,
            off_unmet_h=2,
        )
    )
    for name in (
        "Fan Electricity Energy",
        "Heating Coil Heating Energy",
        "Cooling Coil Total Cooling Energy",
    ):
        with pytest.raises(ValueError, match="outside operating"):
            verify(name, times)
    for invalid in (times * 2, -times):
        with pytest.raises(ValueError, match="Invalid setpoint"):
            verify(None, invalid)


def test_readback_of_schedule_and_unmet_hours():
    schedule = dict(
        periods=dict(air="05-18", people="08-17"),
        available_h=4745,
        off_h=4015,
        occupied_h=3285,
        occupied_kwh=2,
        unoccupied_on_kwh=1,
        off_kwh=0,
    )
    zone = dict(
        unmet_heating_h=4,
        unmet_cooling_h=18,
        unmet_pass=True,
        availability=dict(
            all_heating_h=6, all_cooling_h=21, unoccupied_on_unmet_h=4, off_unmet_h=1
        ),
    )
    base = dict(operation=schedule, zones={"Z": zone})
    body = " ".join(
        [operation.TITLE, *operation.lines(base), *operation.fields("Z", zone)]
    )
    operation.verify_report(body, base)
    for stale in [
        body.replace("05-18", "06-19"),
        body.replace("18.00", "17.00"),
        body + " " + body,
    ]:
        with pytest.raises(ValueError):
            operation.verify_report(stale, base)


def test_unreported_second_speed_failure_blocks_scheduled_readback():
    z = dict(
        comfort={"status": "pass", "fraction": 0.91},
        sensitivity={"status": "fail", "fraction": 0.69},
        unmet_pass=True,
    )
    assert operation.governing(z) == (0.69, "fail")
    base = {"zones": {"A": z}}
    info = dict(checks_failed=[], comfort_review=[])
    with pytest.raises(ValueError, match="comfort"):
        operation.check_receipt(info, base, [])
    info["checks_failed"] = ["A"]
    operation.check_receipt(info, base, [])
    z["sensitivity"] = dict(fraction=0.88, status="review")
    assert operation.governing(z) == (0.88, "review")
    z["unmet_pass"] = False
    assert operation.governing(z) == (0.88, "fail")
