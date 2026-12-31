"""Bounded preconditioning trials and source controls."""

from copy import deepcopy

import numpy as np
import pytest

from bsa.plant import bank_prestart as stage, bank_startup, bank_feedback


def task():
    return dict(
        simulation=dict(
            operating_hours=list(range(4, 20)),
            awake_hours=list(range(7, 19)),
            base_cooling_cop=4,
            base_heating_cop=3,
        ),
        shared_air=dict(heat_rejection={}, coil_bypass=True, room_w=0.0095),
    )


def design():
    return dict(
        tag="08E",
        startup=bank_startup.POLICY,
        performance={"plant": {"fan_electric_kw": [0.2, 0.3]}},
        separate_fan_w=100,
    )


def result():
    return dict(
        status="pass",
        hvac_kwh=500,
        hvac_peak_hour_kw=9,
        systems={"AH08E": dict(peak_drain_kg_h=3)},
        zones={
            "Z9": dict(
                people=3,
                unit="AH08E",
                trim_w=0,
                supply_lps=70,
                outdoor_lps=21,
                min_on_lps=21,
                comfort={"inside_hours": 3100},
                sensitivity={"inside_hours": 2700},
                heat_unmet_h=3,
                cool_unmet_h=8,
            )
        },
    )


def test_dispatch_uses_clock_duty_and_permitted_bypass():
    b = task()
    rule = stage.setting(b)
    assert rule["hour_end"] == 4
    bank = dict(design(), prestart=rule)
    limit = bank_startup.limit(
        dict(cooling_kw=10, heat_kw=11, resistance_reheat_kw=7),
        200,
        prestart=stage.validate(bank, b),
    )
    lines = "\n".join(limit)
    assert "IF (Hour == 3)" in lines and "Wmix - 0.0095000000" in lines
    assert (
        lines.index("PeopleOn == 0")
        < lines.index("RevisedTrim <= MaxTrim")
        < lines.index("SET MaxCold = DemandCap")
        < lines.index("SET SplitFraction")
        < lines.index("SET PeakFault = 1")
    )
    assert "Control AH08E 03-04" in stage.note(bank)
    assert "03-04 wet bypass" in stage.legend([bank])
    bank["prestart"]["limit_w"] += 0.001
    with pytest.raises(ValueError, match="Unapproved"):
        stage.validate(bank, b)
    for k in ("heat_rejection", "coil_bypass"):
        bad = task()
        bad["shared_air"].pop(k)
        assert stage.setting(bad) is None
    for h in ([6, 7, 8], [4, 5, 7, 8], [7, 8]):
        assert stage.hour({"operating_hours": h, "awake_hours": [7, 8]}) is None


def test_prestart_trace_and_native_comparison():
    b = task()
    u = dict(design(), prestart=stage.setting(b))
    active = np.array([0.0, 0.4, 0, 0])
    q = dict(
        Limited=np.array([0.0, 0.5, 0.1, 0]),
        Humidity=np.array([0, 0.0095, 0.009, 0.008]),
    )

    def measured():
        return stage.measure(
            u,
            b,
            "AH08E",
            q,
            lambda _, key, unit: active if key.endswith(" Prestart") else np.zeros(4),
            np.array([3, 4, 5, 7]),
        )

    trace = measured()
    assert (
        trace["duration_h"] == 0.4
        and trace["start_max_w"] == 0.0095
        and trace["occupied_max_w"] == 0.008
    )
    base = result()
    base["systems"]["AH08E"]["prestart"] = trace
    stage.check(base, deepcopy(base))
    with pytest.raises(ValueError, match="preconditioning units"):
        stage.check(base, result())
    for field in (
        "hours_touched",
        "duration_h",
        "fault_h",
        "start_max_w",
        "occupied_max_w",
    ):
        after = deepcopy(base)
        after["systems"]["AH08E"]["prestart"][field] += 1
        with pytest.raises(ValueError, match="history"):
            bank_feedback.check_rooms(base, after)
    for vector in (
        [0, 0.4, 0.1, 0],
        [0, 0.6, 0, 0],
        [0, -0.1, 0, 0],
        [0, np.nan, 0, 0],
    ):
        active[:] = vector
        with pytest.raises(ValueError, match="history"):
            measured()


def test_coincident_demand_includes_independent_ventilation_and_reheat(
    monkeypatch, tmp_path
):
    s = task()["simulation"]
    h = (np.arange(8760) % 24) + 1
    p = result()
    parts = {
        "Cooling": (3, 8000),
        "Heating": (4, 9000),
        "Reheat": (3, 2000),
        "Branch": (3, 500),
    }

    def val(kind, key, unit):
        vector = np.zeros(8760)
        if kind == "EMS":
            i, x = parts[key.split()[-1]]
            vector[i] = x
        return vector

    monkeypatch.setattr(
        stage.bank_history, "profiles", lambda *args: [("Z9", (None, h, val))]
    )
    p.update(hvac_peak_hour_kw=5.1, hvac_kwh=365 * 16 * 0.6 + 7.5)
    info, data = stage.profiles(tmp_path, s, {"banks": [design()]}, p)
    assert info["hour_index"] == 4 and len(data["Z9"][0]) == 365 * 12
    assert info["reheat_kw"] == {"AH08E": 2} and info["cooling_kw_th"] == {"AH08E": 8}
    p["hvac_kwh"] -= 0.1
    with pytest.raises(ValueError, match="demand"):
        stage.profiles(tmp_path, s, {"banks": [design()]}, p)


@pytest.mark.parametrize(
    "fault",
    [
        "temp",
        "rh",
        "comfort",
        "sensitivity",
        "heat_unmet_h",
        "cool_unmet_h",
        "drain",
        "capacity",
        "electricity",
        "peak",
        "flow",
        "none",
    ],
)
def test_peak_saving_cannot_hide_other_regressions(fault):
    before = result()
    trial = deepcopy(before)
    trial.update(hvac_kwh=499, hvac_peak_hour_kw=8)
    occupied = {"Z9": np.zeros((2, 4))}
    changed = deepcopy(occupied)
    t = trial["zones"]["Z9"]
    if fault in ("temp", "rh"):
        changed["Z9"][int(fault == "rh"), -1] = 0.011
    elif fault in ("comfort", "sensitivity"):
        t[fault]["inside_hours"] -= 1
    elif fault.endswith("unmet_h"):
        t[fault] += 1
    elif fault == "drain":
        trial["systems"]["AH08E"]["peak_drain_kg_h"] += 0.01
    elif fault == "capacity":
        trial["status"] = "fail"
    elif fault == "electricity":
        trial["hvac_kwh"] = 500.001
    elif fault == "peak":
        trial["hvac_peak_hour_kw"] = 8.95
    elif fault == "flow":
        t["min_on_lps"] -= 1
        with pytest.raises(ValueError, match="design duty"):
            stage.review(before, trial, occupied, changed)
        return
    assert bool(stage.review(before, trial, occupied, changed)["holds"]) == (
        fault != "none"
    )


@pytest.mark.parametrize("fault", ["later", "no_heat", "inactive", "service", "none"])
def test_new_design_or_rollback_with_source_retained(monkeypatch, tmp_path, fault):
    plan = {"banks": [design()]}
    orig = deepcopy(plan)
    data = result()
    rooms = {"Z9": np.zeros((2, 3))}

    def profiles(folder, s, p, r):
        return dict(
            hour_end=8 if fault == "later" else 4,
            cooling_kw_th={"AH08E": 3},
            reheat_kw={"AH08E": 0 if fault == "no_heat" else 2},
        ), rooms

    monkeypatch.setattr(stage, "profiles", profiles)
    attempts = {"parent": dict(reset="centre", trim_target={}, flow_floors={})}

    def test(name, reason, *, initial, **kwargs):
        assert fault not in ("later", "no_heat")
        assert initial["banks"][0]["prestart"] == stage.setting(task())
        attempts[name] = {}
        r = result()
        r["systems"]["AH08E"]["prestart"] = dict(
            duration_h=0 if fault == "inactive" else 0.2
        )
        r["hvac_peak_hour_kw"] -= 1
        if fault == "service":
            r["status"] = "fail"
        return r

    select, record = stage.compare(
        None,
        task(),
        "parent",
        {"parent": plan},
        {"parent": data},
        attempts,
        test,
        None,
        tmp_path,
    )
    assert plan == orig and data == result()
    assert select == ("prestart" if fault == "none" else "parent")
    if fault in ("later", "no_heat"):
        assert not record and len(attempts) == 1
    else:
        assert record["parent"] == "parent" and bool(record["holds"]) == (
            fault != "none"
        )
        assert attempts["prestart"]["effect"]["holds"] == record["holds"]


def test_native_room_programme_and_control_are_read_together():
    from bsa.plant.issue_audit import room_settings

    row = dict(
        key="B9", target="Wall", program="People 3", control="Heat full / Control AH"
    )
    plan = dict(
        levels=[dict(boundaries=[row, dict(key="E", program="Ventilation makeup")])]
    )
    a = dict(
        kind="Room", number="B9", remarks="Wall || People 3 || Heat full / Control AH"
    )
    b = dict(kind="Room", number="E", remarks="Ventilation makeup")
    assert room_settings(plan, dict(enclosures=[b, a])) == dict(
        room_remarks=dict(rooms=2, programmes=2, controls=1)
    )
    for rows in (
        [a],
        [b, a, b],
        [dict(a, remarks=None), b],
        [a, dict(b, remarks="Ventilation extract")],
        [dict(a, remarks="People 3"), b],
        [a, b, dict(b, number="C")],
    ):
        with pytest.raises(ValueError):
            room_settings(plan, dict(enclosures=rows))
    assert room_settings({}, {}) == {}
