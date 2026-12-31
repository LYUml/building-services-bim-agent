"""Selection, rollback and independent fixed-duty duct checks."""

from copy import deepcopy
from pathlib import Path

import pytest

from bsa.plant import bank_relief, banks
from test_shared_air import brief, geometry, loading_spec


def example(load=5):
    m, b = geometry(), brief()
    b["shared_air"]["filter_loading"] = loading_spec(load, load)
    return m, b, banks.plan(m, b, ["a", "b"])


def annual():
    return dict(
        status="pass",
        hvac_kwh=1200.0,
        hvac_peak_hour_kw=5.0,
        zones={
            k: dict(
                unit="AH",
                people=2,
                supply_lps=110.0,
                outdoor_lps=22.0,
                trim_w=0,
                comfort=dict(inside_hours=2200),
                sensitivity=dict(inside_hours=2150),
                unmet_h=8.0,
            )
            for k in ("left", "right")
        },
    )


def choose(m, b, parent, result, *, bounded=True):
    base = annual()
    seen = []

    def test(key, why, *, initial, **kw):
        seen.append(initial)
        assert key == "resize"
        return result

    before = deepcopy(parent)
    name, proof = bank_relief.compare(
        m,
        b,
        "reset",
        {"reset": parent},
        {"reset": base},
        {"reset": dict(reset="warmest", trim_target={}, flow_floors={})},
        test,
        None,
        bounded=bounded,
    )
    assert before == parent and base == annual()
    return name, proof, seen


@pytest.mark.parametrize("load", [2, 5, 7, 10])
def test_independent_pressure_area_and_openings(monkeypatch, load):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks/independent-hvac")
    )
    from check_shared_margin import check_bank, compare_geometry

    m, b, parent = example(load)
    name, proof, seen = choose(m, b, parent, dict(annual(), hvac_kwh=1190.0))
    assert name == "resize" and proof["status"] == "selected" and len(seen) == 1
    assert proof["effect"]["holds"] == []
    air = dict(b["shared_air"], rho=b["loads"]["rho"])
    trial = seen[0]
    check = compare_geometry(parent, trial, air, proof)
    assert check["saved_w"] > 0 and check["extra_m2"] > 0
    assert check["margin_pa"][0] < load < check["margin_pa"][1]
    wrong = deepcopy(trial["banks"][0])
    next(iter(wrong["rooms"].values()))["flow_lps"] -= 1
    with pytest.raises(ValueError, match="terminal duty"):
        check_bank(air, wrong)
    assert all(r["margin_pa"] >= load - 1e-7 for r in proof["after"].values())
    assert all(
        r["reserve_pa"] == air["fan_reserve_pa"] for r in proof["after"].values()
    )
    bad = deepcopy(proof)
    next(iter(bad["after"].values()))["margin_pa"] += 1
    with pytest.raises(ValueError, match="pressure evidence"):
        compare_geometry(parent, trial, air, bad)
    wrong = deepcopy(trial)
    wrong["banks"][0]["cuts"][0]["opening_m"] += 0.01
    with pytest.raises(ValueError, match="resized sleeve"):
        compare_geometry(parent, wrong, air, proof)
    wrong = deepcopy(trial)
    tag = proof["changes"][0]["duct"]
    wrong["banks"][0]["network"]["ducts"][tag]["mm"] = proof["changes"][0]["before_mm"]
    with pytest.raises(ValueError):
        compare_geometry(parent, wrong, air, proof)


def test_keep_legacy_replay_and_rollback_when_access_is_lost(monkeypatch):
    name, proof, seen = choose(*example(15), annual(), bounded=False)
    assert name == "reset" and not seen and "No remaining bore" in proof["reason"]
    m, b, parent = example()

    def clash(*a):
        raise ValueError("service clash")

    monkeypatch.setattr("bsa.plant.bank_routes.coordinated_services", lambda *args: clash)
    name, proof, seen = choose(m, b, parent, annual())
    assert name == "reset" and proof["reason"] == "service clash" and not seen
    monkeypatch.setattr(
        "bsa.plant.bank_routes.coordinated_services", lambda *args: lambda _: dict(condensate={})
    )
    name, proof, seen = choose(m, b, parent, annual())
    assert name == "reset" and proof["status"] == "infeasible" and not seen


def test_fixed_route_limit_does_not_cancel_another_fan_or_relax_the_brief(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks/independent-hvac")
    )
    from check_shared_margin import compare_geometry

    m, b, plan = example(15)
    name, proof, [option] = choose(m, b, plan, dict(annual(), hvac_kwh=1190))
    assert name == "resize"
    air = dict(b["shared_air"], rho=b["loads"]["rho"])
    checked = compare_geometry(plan, option, air, proof)
    assert checked["saved_w"] > 0 and checked["extra_m2"] > 0
    assert len(checked["optional_gap_pa"]) == 1
    (mark,) = checked["optional_gap_pa"]
    assert mark.endswith("/E") and 0 < proof["search_pa"][mark] < 15
    for tag, row in proof["after"].items():
        assert row["extra_pa"] == 15
        assert row["reserve_pa"] == air["fan_reserve_pa"]
        assert row["margin_pa"] + 1e-7 >= proof["search_pa"][tag]
        if tag != mark:
            assert proof["search_pa"][tag] == 15
    wrong = deepcopy(proof)
    wrong["search_pa"][mark] -= 1
    with pytest.raises(ValueError, match="bore limits"):
        compare_geometry(plan, option, air, wrong)
    wrong.pop("search_pa")
    with pytest.raises(ValueError, match="loaded headroom"):
        compare_geometry(plan, option, air, wrong)
    name, proof, seen = choose(m, b, option, annual())
    assert name == "reset" and not seen and "bore limits" in proof["reason"]
    name, proof, [_] = choose(m, b, plan, annual())
    assert name == "reset" and proof["effect"]["holds"] == ["electricity"]
    plan["banks"][0]["performance"]["loaded"]["sides"]["E"]["margin_pa"] = -0.1
    with pytest.raises(ValueError, match="project fan reserve"):
        choose(m, b, plan, annual())


def test_only_following_approved_prestart_may_change_fixed_duty_plan(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks/independent-hvac")
    )
    from check_shared_margin import issued_design

    parent = {"banks": [dict(tag="G", size=100), dict(tag="H", size=150)]}
    brief = dict(
        shared_alternative=dict(shared_air=dict(room_w=0.0098)),
        simulation=dict(operating_hours=[6, 7]),
    )
    rule = dict(policy="first_hour_wet_bypass", hour_end=6, limit_w=0.0098)
    study = dict(
        parent="resize", status="selected", holds=[], dispatch={"AHG": {}}, rule=rule
    )
    rec = dict(
        selected="prestart",
        prestart_study=study,
        attempts={"prestart": {"parent": "resize"}},
    )
    final = deepcopy(parent)
    final["banks"][0]["prestart"] = rule
    issued_design(rec, "resize", parent, final, brief)
    assert "prestart" not in parent["banks"][0]
    with pytest.raises(ValueError, match="control parent"):
        issued_design(rec, "reset", parent, final, brief)
    for field, value in (("prestart", rule), ("size", 175)):
        wrong = deepcopy(final)
        wrong["banks"][1][field] = value
        with pytest.raises(ValueError, match="control handoff"):
            issued_design(rec, "resize", parent, wrong, brief)


def test_no_repeat_if_loaded_margin_is_sufficient():
    m, b, parent = example()
    upgraded, _ = bank_relief.alternative(m, b, parent)
    name, proof, seen = choose(m, b, upgraded, annual())
    assert name == "reset" and proof["status"] == "retained" and not seen


@pytest.mark.parametrize(
    "defect", ["comfort", "sensitivity", "unmet", "energy", "peak", "service"]
)
def test_energy_gain_cannot_mask_local_or_system_failure(defect):
    trial = dict(annual(), hvac_kwh=1180.0)
    left = trial["zones"]["left"]
    if defect in ("comfort", "sensitivity"):
        left[defect]["inside_hours"] -= 1
    elif defect == "unmet":
        left["unmet_h"] += 0.01
    elif defect == "energy":
        trial["hvac_kwh"] = 1199.95
    elif defect == "peak":
        trial["hvac_peak_hour_kw"] += 0.01
    else:
        trial["status"] = "fail"
    name, proof, seen = choose(*example(), trial)
    assert name == "reset" and len(seen) == 1 and proof["effect"]["holds"]


def test_changed_duty_cannot_claim_a_fan_saving():
    for field in ("people", "outdoor_lps", "supply_lps", "trim_w"):
        base = annual()
        trial = deepcopy(base)
        trial["zones"]["right"][field] += 1
        with pytest.raises(ValueError, match="Room duty"):
            bank_relief.review(base, trial)
    trial = annual()
    trial["zones"].pop("left")
    with pytest.raises(ValueError, match="coverage"):
        bank_relief.review(base, trial)


@pytest.mark.parametrize("duty", [10, 20])
def test_annual_ledger_uses_trial_lengths_before_native_rounding(monkeypatch, duty):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks/independent-hvac")
    )
    from check_shared_margin import proposed_power
    from test_bank_exhaust import project

    m, b, _ = project(duty)
    plan = banks.plan(m, b, ["x", "y"])
    air = dict(b["shared_air"], rho=b["loads"]["rho"])
    service = plan["separate_exhaust"]
    w = service["clean_w"]
    assert proposed_power(plan, air, w + 6e-7) == pytest.approx(w, abs=1e-9)
    with pytest.raises(ValueError, match="fan readback"):
        proposed_power(plan, air, w + 0.01)
    service["circuits"]["PX001"]["network"]["ducts"]["BPX001"]["m"] += 0.01
    with pytest.raises(ValueError, match="auxiliary geometry"):
        proposed_power(plan, air, w)
    with pytest.raises(ValueError, match="missing auxiliary"):
        proposed_power(plan, air, None)
