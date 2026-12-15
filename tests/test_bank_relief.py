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


def choose(m, b, parent, result):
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


def test_rollback_when_no_bores_remain_or_access_is_lost(monkeypatch):
    name, proof, seen = choose(*example(15), annual())
    assert name == "reset" and not seen and "No remaining bore" in proof["reason"]
    m, b, parent = example()

    def clash(*a):
        raise ValueError("service clash")

    monkeypatch.setattr(banks, "coordinated_services", lambda *args: clash)
    name, proof, seen = choose(m, b, parent, annual())
    assert name == "reset" and proof["reason"] == "service clash" and not seen
    monkeypatch.setattr(
        banks, "coordinated_services", lambda *args: lambda _: dict(condensate={})
    )
    name, proof, seen = choose(m, b, parent, annual())
    assert name == "reset" and proof["status"] == "infeasible" and not seen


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
