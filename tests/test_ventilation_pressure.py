"""Keep fan power reductions subordinate to whole-floor checks in both rating cases."""

from copy import deepcopy

import pytest

from bsa.roomair import controls, program, pressure_report
from bsa.split_system import rating, ventilation_pressure as reset


def brief():
    return dict(
        control_study=dict(
            ventilation_pressure=dict(
                source="Example duty",
                basis="assumption",
                minimum_pa=75,
                trim_pa=2,
                step_pa=1,
            )
        ),
        split=dict(balanced_ventilation={}),
    )


def branch(zone, side, flow, pa):
    return dict(
        entry=dict(zone=zone, code=side, lps=flow, fan_pa=100, hood="H"),
        network=dict(ducts={"DH": dict(m=1, gradient=2)}),
        duty=dict(path_pa=pa, balance_pa=100 - pa, margin_pa=5),
    )


def plan():
    circuits = {
        "S": branch("A", "S", 20, 78),
        "E": branch("A", "X", 12, 81),
        "WC": branch("A", "X", 8, 86.98),
        "S2": branch("B", "S", 18, 79),
        "E2": branch("B", "X", 18, 70),
        "S3": branch("C", "S", 18, 76),
        "E3": branch("C", "X", 18, 74),
    }
    return dict(circuits=circuits, noise=dict(hood_allowance=dict(travel_m=0.02)))


def test_donor_includes_wet_branch_and_spool():
    cfg = brief()
    reset.validate(cfg)
    rules = cfg["control_study"]["ventilation_pressure"]
    study = reset.limits(plan(), rules, {"B"})
    assert study["A"]["index"] == "WC"
    assert study["A"]["path_pa"] == pytest.approx(87.02)
    assert study["A"]["proposed_pa"] == 90
    assert study["B"]["proposed_pa"] == 100
    assert study["C"]["proposed_pa"] == 79
    rules["minimum_pa"] = 99
    assert reset.limits(plan(), rules, set())["A"]["proposed_pa"] == 99
    rules["step_pa"] = 5
    assert reset.limits(plan(), rules, set())["A"]["reason"] == "Keep design pressure"


@pytest.mark.parametrize(
    "field,bad",
    [
        ("step_pa", 0),
        ("trim_pa", -1),
        ("minimum_pa", float("nan")),
        ("source", " "),
        ("basis", "measured"),
    ],
)
def test_pressure_needs_authority(field, bad):
    cfg = brief()
    cfg["control_study"]["ventilation_pressure"][field] = bad
    with pytest.raises(ValueError):
        reset.validate(cfg)


@pytest.mark.parametrize(
    "where,key,value",
    [
        ("entry", "lps", 0),
        ("entry", "lps", float("nan")),
        ("duty", "margin_pa", float("nan")),
        ("duty", "balance_pa", float("nan")),
        ("network", "gradient", float("inf")),
        ("entry", "fan_pa", 120),
        ("duty", "margin_pa", -0.1),
        ("duty", "path_pa", 41),
    ],
)
def test_inconsistent_donor_rejected(where, key, value):
    layout = plan()
    record = layout["circuits"]["WC"][where]
    if where == "network":
        record = record["ducts"]["DH"]
    record[key] = value
    with pytest.raises(ValueError):
        reset.limits(layout, brief()["control_study"]["ventilation_pressure"], set())


def case():
    z = dict(
        comfort=dict(
            inside_hours=2837,
            unavailable_hours=0,
            status="pass",
            fraction=0.86,
            hours=3285,
        ),
        sensitivity=dict(
            inside_hours=2750,
            unavailable_hours=0,
            status="pass",
            fraction=0.84,
            hours=3285,
        ),
        heat_c=23,
        unmet_pass=True,
        unmet_heating_h=0.5,
        unmet_cooling_h=0.1,
    )
    model = dict(
        zones={k: deepcopy(z) for k in "ABC"},
        hours=8760,
        shgc=0.35,
        solar_targets=[],
        warnings=[],
        hvac_kwh=4000,
        total_kwh=4800,
        hvac_peak_hour_kw=4.2,
        peak_hour_kw=5.0,
    )
    model["zones"]["B"]["sensitivity"].update(
        inside_hours=2000, status="fail", fraction=0.61
    )
    return {mode: deepcopy(model) for mode in controls.MODES}


def pressure_test():
    source = case()
    reports = [source]
    trials = [dict(heating_c=23, reasons=["B comfort"], cases=controls.compact(source))]

    def evaluate(record, settings):
        assert settings == {}
        option = deepcopy(source)
        for q in option.values():
            q["hvac_kwh"] -= 8
            q["total_kwh"] -= 8
        if "C" in record["fan_pa"]:
            option["near_rating"]["zones"]["C"]["comfort"]["inside_hours"] -= 1
        record.update(cases=controls.compact(option), reasons=["B comfort"])
        reports.append(option)
        trials.append(record)

    selected, result = reset.study(brief(), plan(), trials, reports, 0, {}, evaluate)
    return dict(attempts=trials, selected=selected, ventilation_pressure=result)


@pytest.mark.parametrize("key", ["B", "C"])
def test_trim_cannot_trade_passing_hours_at_equal_totals(key):
    from bsa.roomair import comfort_shift

    src = case()
    s = dict(awake_hours=list(range(9, 18)), vr_ms=0.1, sensitivity_ms=0.2)
    for model in src.values():
        states = {}
        for k, z in model["zones"].items():
            for test, name in comfort_shift.TESTS.items():
                z[test]["vr_ms"] = s[name]
                states.setdefault(k, {})[test] = ("P" * z[test]["inside_hours"]).ljust(
                    3285, "C"
                )
        model["occupied_states"] = states
    src["weather_sha256"] = "fixed"
    reports = [src]
    records = [dict(heating_c=23, reasons=[], cases=controls.compact(src))]

    def evaluate(trial, selection):
        q = deepcopy(src)
        for m in controls.MODES:
            q[m]["hvac_kwh"] -= 2
        if "C" in trial["fan_pa"]:
            z = q["near_rating"]["occupied_states"][key]
            z["sensitivity"] = z["sensitivity"][1:] + "P"
        trial.update(comfort_shift.trial(src, q, dict(simulation=s), 0), reasons=[])
        reports.append(q)
        records.append(trial)

    selected, result = reset.study(brief(), plan(), records, reports, 0, {}, evaluate)
    first = result["trials"][0]
    if key == "C":
        assert first["blocked"] == {"C": "near_rating lost occupied hours"}
        assert selected == 2 and result["selected_pa"] == {"A": 90}
    else:
        assert first["reasons"] == ["near_rating B lost occupied hours"]
        assert selected == 0 and not result["selected_pa"]


def test_rollback_only_the_room_that_slipped_and_resimulate():
    study = pressure_test()
    result = study["ventilation_pressure"]
    assert study["selected"] == 2
    assert study["attempts"][1]["fan_pa"] == {"A": 90, "C": 79}
    assert result["trials"][0]["blocked"] == {"C": "near_rating room regression"}
    assert result["selected_pa"] == {"A": 90}
    assert result["field_verified"] is False
    assert study["attempts"][2]["reasons"] == ["B comfort"]
    content = []
    pressure_report.pages(
        study,
        lambda *args: content.extend(args),
        lambda y, x, v, *args: content.extend(v),
        lambda x, y, v, *args: content.append(v),
        0,
        0,
    )
    body = " ".join(content)
    pressure_report.verify(body, study)
    with pytest.raises(ValueError, match="schedule"):
        pressure_report.verify(body.replace("90", "85"), study)


@pytest.mark.parametrize("error", ["peak", "warning", "electric", "protected", "unmet"])
def test_system_regression_blocks_selection(error):
    origin = case()
    option = deepcopy(origin)
    for q in option.values():
        q["hvac_kwh"] -= 8
    near = option["near_rating"]
    if error == "peak":
        near["hvac_peak_hour_kw"] += 0.3
    if error == "warning":
        near["warnings"] = ["new"]
    if error == "electric":
        near["hvac_kwh"] += 8
    if error == "protected":
        near["zones"]["B"]["sensitivity"]["inside_hours"] -= 1
    if error == "unmet":
        near["zones"]["C"]["unmet_cooling_h"] += 0.1
    blocked, reasons = reset.guard(origin, option, {"A", "C"})
    assert blocked or reasons


def test_sizing_gain_keeps_the_full_design_pressure():
    b = brief()
    b["room_program"] = dict(
        basis="assumption",
        source="Test",
        rooms={},
        uses={
            "OFFICE": dict(
                m2_person=12,
                sensible_w_person=70,
                latent_w_person=45,
                outdoor=dict(
                    method="Sum",
                    lps_person=5,
                    lps_m2=0.3,
                    fixed_lps=0,
                    ach=0,
                    fan_pa=100,
                    fan_efficiency=0.5,
                ),
            )
        },
    )
    b["loads"] = dict(
        rho=1.2,
        cp=1006,
        hot_c=33,
        cool_c=24,
        latent_heat=2500000,
        delta_w=0.004,
        heat_c=23,
        cold_c=-7,
    )
    room = dict(id="r", key="A", kind="OFFICE", net_area_m2=35, h=3)
    before = program.design_gains(room, b)
    after = program.design_gains(room, dict(b, _ventilation_pa={"A": 90}))
    assert after["fan_each_w"] == pytest.approx(0.9 * before["fan_each_w"])
    assert after["sizing_fan_w"] == before["fan_each_w"]
    assert before["outdoor_sensible_w"] == after["outdoor_sensible_w"]


def test_cooling_comparison_covers_second_speed_and_unmet_time(monkeypatch, tmp_path):
    report = case()
    for mode in controls.MODES:
        report[mode].update(windows={}, heat_c=23, area_m2=100.0)
    report["near_rating"]["zones"]["C"]["unmet_pass"] = False
    report["cooling_basis"] = dict(
        rooms={k: dict(original_in_range=True, variant_in_range=True) for k in "ABC"}
    )
    monkeypatch.setattr(rating, "check_pair", lambda root, study: None)
    rating.finish(tmp_path, report)
    study = report["cooling_basis"]
    assert study["review_rooms"] == ["B", "C"]
    text = rating.review_line(study)
    rating.verify_review(text, study)
    with pytest.raises(ValueError, match="comfort count"):
        rating.verify_review(text.replace("2 total", "1 total"), study)
    with pytest.raises(ValueError, match="comfort count"):
        rating.verify_review(
            "Rooms requiring a comfort or unmet-hours review 0 table", study
        )
