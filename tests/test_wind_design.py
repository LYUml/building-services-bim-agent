"""Siting constraints and report integrity using synthetic engineering inputs."""

from copy import deepcopy
import math

import numpy as np
import pytest
import shapely as sh

from bsa.split_system import wind_design as search


def structural(hours, dba, x):
    return dict(
        component_hours=hours,
        score=1.0,
        ok=True,
        footprint=sh.box(x, 0, x + 1, 1),
        energy=np.power(10.0, np.array(dba) / 10),
    )


def test_multiple_windows_and_shared_clearance_can_defeat_a_local_gain():
    a = structural(10, [41, 39], 0)
    b = structural(7, [38, 36], 3)
    bad = structural(0, [35, 49], 5)
    clash = structural(2, [30, 37], 2.5)
    trial = structural(5, [39, 41], 5)
    settings = {"split": {"window_dba": 55}}
    kept, why = search.select([[a, bad, clash], [b]], settings)
    assert kept[0] is a and why["status"] == "receiver_or_clearance"
    chosen, why = search.select([[a, bad, trial, clash], [b]], settings)
    assert chosen[0] is trial and why["status"] == "moved"
    assert why["selected_dba"] <= why["worst_dba"]


def history(component, cool, heat, opposed):
    return dict(
        component_hours=component,
        cooling_hours=cool,
        heating_hours=heat,
        opposing_hours=opposed,
    )


def test_cannot_hide_a_worse_mode_or_sensitivity_behind_the_total():
    old = {m: history(12, 3, 9, 20) for m in search.MODES}
    new = {m: history(10, 3, 7, 18) for m in search.MODES}
    assert search.protects(old, new)
    assert not search.protects(old, old)
    for mode in search.MODES:
        for field in search.COUNTS:
            trial = deepcopy(new)
            trial[mode][field] = old[mode][field] + 1
            assert not search.protects(old, trial)


def record():
    return dict(
        ok=True,
        row=dict(
            indoor="unit",
            outdoor="condenser",
            q_lps=200,
            diameter_mm=254,
            stress=dict(clean=0.94, loaded=0.85, low=0.8),
            services=dict(
                air={"fan_pa": 28},
                refrigerant={"gas_m": 6, "liquid_m": 6},
                condensate={"plan_m": 4},
            ),
        ),
    )


@pytest.mark.parametrize(
    "fields,value,reason",
    [
        ("q_lps", 220, "equipment"),
        ("diameter_mm", 250, "equipment"),
        ("stress.clean", 0.91, "coverage"),
        ("stress.loaded", 0.81, "coverage"),
        ("stress.low", 0.79, "coverage"),
        ("services.air.fan_pa", 29, "pressure"),
        ("services.refrigerant.gas_m", 7, "pipe"),
        ("services.refrigerant.liquid_m", 7, "pipe"),
        ("services.condensate.plan_m", 5, "pipe"),
    ],
)
def test_local_service_protection(fields, value, reason):
    before = record()
    after = record()
    assert search.reject(before, after) is None
    path = fields.split(".")
    p = after["row"]
    for key in path[:-1]:
        p = p[key]
    p[path[-1]] = value
    assert search.reject(before, after) == reason


def test_do_not_swap_a_failed_tap_or_reduce_low_duty():
    before = record()
    before["row"].update(
        speed_checks=[
            dict(q_lps=120, status="pass", coverage=0.89),
            dict(q_lps=168, status="review", coverage=0.78),
        ],
        low_duty=dict(status="Model", clean=0.91, loaded=0.86),
    )
    after = deepcopy(before)
    a, b = after["row"]["speed_checks"]
    a["status"], b["status"] = b["status"], a["status"]
    assert search.reject(before, after) == "outlet"
    a["status"] = "pass"
    a["coverage"] -= 0.03
    assert search.reject(before, after) == "outlet"
    after = deepcopy(before)
    after["row"]["low_duty"]["loaded"] -= 0.03
    assert search.reject(before, after) == "low_duty"


def test_native_orientation_must_match_both_annual_calculations(tmp_path, monkeypatch):
    mask = np.ones(4, dtype=bool)
    weather = np.array([0.0, 90.0, 180.0, 270.0]), np.full(4, 6.0)
    monkeypatch.setattr(search.wind, "station", lambda *a: weather)
    monkeypatch.setattr(search.wind, "duties", lambda *a: {"Z001": (mask, ~mask)})
    own = history(1, 1, 0, 1)
    used = {m: dict(own) for m in search.MODES}
    plan = dict(
        control_study=dict(
            siting=dict(
                status="moved",
                worst_dba=47,
                selected_dba=45,
                rooms={"Z001": dict(selected_deg=0, selected=used)},
            )
        )
    )
    data = dict(missing_weather_hours=0, units={"O001": dict(**own, discharge_deg=360)})
    service = dict(wind=data, noise=dict(floor=dict(worst_dba=45)))

    def verify():
        search.verify(plan, service, {}, {"near_rating": {}}, tmp_path)

    verify()
    service["noise"]["floor"]["worst_dba"] = 47
    with pytest.raises(ValueError, match="sound"):
        verify()
    service["noise"]["floor"]["worst_dba"] = 45
    data["units"]["O001"]["discharge_deg"] = 90
    with pytest.raises(ValueError, match="Z001"):
        verify()
    data["units"]["O001"]["discharge_deg"] = 0
    used["near_rating"]["heating_hours"] = 1
    with pytest.raises(ValueError, match="Z001"):
        verify()
    data["missing_weather_hours"] = 1
    with pytest.raises(ValueError, match="scope"):
        verify()


def test_scope_and_table():
    assert math.isclose(search.direction(dict(along=[-1, 0])), 0)
    assert math.isclose(search.direction(dict(along=[0, 1])), 90)
    data = {m: history(1, 1, 0, 1) for m in search.MODES}
    r = dict(
        moved=False,
        fixed=True,
        alternatives=0,
        original_deg=90,
        selected_deg=90,
        original=data,
        selected=data,
    )
    proof = dict(status="no_improvement", rooms=dict(Z004=r), worst_dba=40.0)
    reason = search.REASONS[proof["status"]]
    body = " ".join(
        [search.TITLE, search.summary(proof), reason, *search.fields("Z004", r)]
    )
    search.verify_report(body, proof)
    assert search.receipt(proof)["component_unit_hours"]["near_rating"] == [1, 1]
    with pytest.raises(ValueError, match="decision"):
        search.verify_report(body.replace(reason, search.REASONS["moved"]), proof)
    with pytest.raises(ValueError, match="Z004"):
        search.verify_report(body.replace("Fixed", "Moved"), proof)
    assert not search.eligible({"units": "unknown"}, {})


def test_joint_move_beats_baseline_only_if_sound_and_clearance_are_protected():
    import shapely as sh

    def option(position, hours, level):
        return dict(
            ok=True,
            score=80,
            energy=10 ** (np.array(level) / 10),
            component_hours=hours,
            footprint=sh.box(position, 0, position + 1, 1),
        )

    b = dict(split=dict(window_dba=55))
    fixed = option(0, 25, [42, 30])
    old = option(2, 15, [35, 42])
    overlap = option(0, 0, [25, 28])
    louder = option(6, 1, [41, 30])
    quiet = option(4, 3, [34, 36])
    for options in [[old, overlap], [old, louder], [old, overlap, louder]]:
        chosen, r = search.select([[fixed], options], b)
        assert chosen[1] is old and r["status"] == "receiver_or_clearance"
    chosen, r = search.select([[fixed], [old, overlap, louder, quiet]], b)
    assert chosen[0] is fixed and chosen[1] is quiet
    assert r["status"] == "moved" and r["selected_dba"] < r["worst_dba"]
    old["ok"] = False
    chosen, r = search.select([[fixed], [old, quiet]], b)
    assert chosen[1] is old and r["status"] == "service_review"


def test_seed_cannot_override_engineering_checks():
    position = dict(
        key="Z006", mount=0, span_m=1.7, depth_m=1.1, sense=1, indoor="a", outdoor="b"
    )
    seed = dict(
        choices=[position],
        construction_approved=False,
        building="Test",
        input_sha256=["a", "b"],
    )
    search.check_seed(seed)
    for trial in [
        dict(seed, construction_approved=True),
        dict(seed, revision={}),
        dict(seed, control_study={}),
        dict(seed, choices=[dict(position, coverage=1)]),
        dict(seed, choices=[dict(position, depth_m=math.nan)]),
    ]:
        with pytest.raises(ValueError, match="siting seed"):
            search.check_seed(trial)


def test_incomplete_year_cannot_be_reported_as_zero_hours():
    partial = dict(status="incomplete_weather", site_verified=False)
    assert search.receipt(partial) == dict(partial, moved=[])
    search.verify_report(
        " ".join(
            [search.TITLE, search.summary(partial), search.REASONS[partial["status"]]]
        ),
        partial,
    )
