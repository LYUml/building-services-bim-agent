"""Design-gap changes must reconsider cheaper layouts that vanished from the first decision table."""

from math import inf, nan, nextafter
from random import Random
from types import SimpleNamespace

import pytest

from bsa.mep_design import catalogue, clearance_study, spatial
from bsa.mep_design.join import Join
from bsa.mep_design.rank import rank


def _brief(values, budget=None):
    return dict(clearance_m=.035, policy=dict(criterion="minimax_regret", capital_budget=budget, electricity_weight=1),
                coordination=dict(method="strict_dominance", source="Test sensitivity", clearance_checks_m=values))


def _fixture(gaps, *, budget=None, seed=0):
    pytest.importorskip("numpy")
    from bsa.radial_design.profiles import Profile

    def price(rate):
        return SimpleNamespace(energy_factor=1, water_factor=1,
                               spec=dict(electricity_per_kwh=rate, water_per_m3=0, peak_per_kw_year=0))

    book = SimpleNamespace(reference="low", scenarios=dict(low=price(.2), high=price(.6)))
    profiles = dict(load=Profile(dict(zone=[460, 690]), dict(supply_voltage_v=230, power_factor=1)))
    pools = [catalogue.Catalogue(k, dict(hardware=dict(hour_endings=[2]))) for k in ("air", "water", "power")]

    def add(pool, uid, x, cost, **metrics):
        box = spatial.Box(uid, (x, 0, 0), (x + .1, .1, .1))
        pool.layouts[uid] = catalogue.Layout(None, [], (box,))
        cases = []
        if pool.service == "power":
            cases.append(dict(segments=[dict(rooms=["zone"], design_a=3, loop_ohm=.5)]))
        pool.variants[uid] = catalogue.Variant(uid, uid, {}, dict(metrics, source_count=1), cases,
                                               [], dict(low=cost, high=cost), cost, "load")

    add(pools[0], "A", 0, 10, electricity_kwh=1.15)
    add(pools[1], "W", 1, 5, electricity_kwh=.1, booster_w=100, water_m3=1)
    # All four electrical alternatives face the same water choices, and have identical loads.
    alternatives = [("E1", .14, 1), ("E1-twin", .14, 1), ("E2", .15, 2), ("E3", .16, 3)]
    Random(seed).shuffle(alternatives)
    for option in alternatives:
        add(pools[2], *option)
    brief = _brief(gaps, budget)
    original = Join(pools, profiles, book, brief)
    return brief, original, rank(original)


def test_study_secures_original_ids_rechecks_a_hidden_winner_and_handles_no_solution():
    args = _fixture([.061, .040, .05, .06, .040 + .9 * spatial.TOL, .040 + 1.1 * spatial.TOL])
    brief, baseline, decision = args
    assert {r.ids[2] for r in baseline.eligible} == {"E1", "E1-twin"}
    study = clearance_study.evaluate(*args)
    trials = study["trials"]
    assert study["requested_m"] == brief["coordination"]["clearance_checks_m"]
    assert [t["required_m"] for t in trials] == [.035, *sorted(study["requested_m"])]
    assert [t["counts"]["eligible"] for t in trials] == [4, 4, 4, 2, 2, 1, 0]
    assert [t["selection"]["power"] for t in trials[:-1]] == ["E1", "E1", "E1", "E2", "E2", "E3"]
    assert [t["ties"]["minimax_regret"] for t in trials[:-1]] == [2, 2, 2, 1, 1, 1]
    for item, cost, gap in zip(trials[:-1], (16, 16, 16, 17, 17, 18), (.04, .04, .04, .05, .05, .06), strict=True):
        row = item["selection"]
        assert "id" not in row and row["annual_job"] == "load"
        # (2^2 + 3^2) * 0.5 Wh + 1150 Wh source + 100 Wh pump. Peak is the second hour.
        assert item["hourly_check"]["import_kwh"] == pytest.approx(1.2565)
        assert item["hourly_check"]["import_peak_kw"] == pytest.approx(.7945)
        assert item["best_cost"]["low"] == pytest.approx(cost + .2 * 1.2565)
        assert item["best_cost"]["high"] == pytest.approx(cost + .6 * 1.2565)
        assert row["max_regret"] == 0
        check = item["reservation_check"]
        assert check["minimum_gap_m"] == pytest.approx(gap)
        assert check["closest"] == ["A", row["power"]] and check["passes"]
        assert item["winners"]["minimax_regret"] == dict(air="A", water="W", power=row["power"])
    assert not trials[3]["previous_choice"]["passes"]
    assert trials[-1]["selection"] is None and trials[-1]["status"] == "no_coordinated_choice"
    assert trials[-1]["previous_choice"]["closest"] == ["A", "E3"]
    assert trials[-1]["reservation_check"] is None and not trials[-1]["winners"]
    assert rank(baseline) == decision


def test_unordered_inputs_ties_and_one_step_below_the_budget():
    expected = None
    for seed in range(8):
        gaps = [.041, .05, .06, .061]
        Random(seed).shuffle(gaps)
        result = clearance_study.evaluate(*_fixture(gaps, budget=nextafter(17, -inf), seed=seed))
        records = result["trials"]
        assert [s["status"] for s in records] == [
            "candidate", "over_capital_budget", "over_capital_budget", "over_capital_budget", "no_coordinated_choice"]
        assert records[1]["counts"]["minimum_coordinated_capital"] == 17
        assert records[1]["selection"] is None
        assert expected is None or records == expected
        expected = records
    exact = clearance_study.evaluate(*_fixture([.05], budget=17))
    assert exact["trials"][1]["selection"]["power"] == "E2"


def test_new_price_minima_can_change_regret_even_when_the_old_choice_still_fits():
    brief, initial, _ = _fixture([.041])
    for uid, v in initial.power.variants.items():
        low, high = {"E2": (8, 3), "E3": (10, 0)}.get(uid, (0, 20))
        v.present = dict(low=low, high=high)
    study = Join((initial.air, initial.water, initial.power), initial.profiles, initial.book, brief)
    base, tight = clearance_study.evaluate(brief, study, rank(study))["trials"]
    # Common charges cancel. Initially best scenario costs (0, 0) give regrets 20, 8 and 10.
    # Removing E1 moves the minima to (8, 0). E2 and E3 now have regrets 3 and 2.
    assert base["selection"]["power"] == "E2"
    assert base["selection"]["max_regret"] == pytest.approx(8)
    assert tight["previous_choice"]["passes"]
    assert tight["selection"]["power"] == "E3"
    assert tight["selection"]["max_regret"] == pytest.approx(2)


@pytest.mark.parametrize("values", [
    [], None, [.035], [.02], [0], [True], ["40"], [nan], [inf], [.05, .05], [1, 1.0], list(range(1, 18))
])
def test_diagnostic_gaps_are_explicit_unique_and_finite(values):
    with pytest.raises(ValueError, match="clearance"):
        catalogue.reduced(_brief(values))


def test_no_annual_support_cannot_produce_any_diagnostic_decision():
    result = clearance_study.evaluate(_brief([.04]), None, None)
    assert [t["required_m"] for t in result["trials"]] == [.035, .04]
    assert all(t["status"] == "no_eligible_annual_design" and t["selection"] is None for t in result["trials"])


def test_invalid_independent_meter_is_detected(monkeypatch):
    args = _fixture([.05])
    profile = args[1].profiles["load"]
    original = profile.replay
    monkeypatch.setattr(profile, "replay", lambda *a, **kw: dict(original(*a, **kw), import_peak_kw=0))
    with pytest.raises(ValueError, match="import_peak_kw"):
        clearance_study.evaluate(*args)


def test_hourly_results_only_shared_inside_one_clearance_sweep(monkeypatch):
    args = _fixture([.04, .041, .05, .06, .061])
    profile = args[1].profiles["load"]
    counts = {"peaks": 0, "replay": 0}

    def monitor(name):
        original = getattr(profile, name)

        def counted(*a, **kw):
            counts[name] += 1
            return original(*a, **kw)

        monkeypatch.setattr(profile, name, counted)

    monitor("peaks")
    monitor("replay")
    result = clearance_study.evaluate(*args)
    trials = result["trials"]
    assert [r["counts"]["loss_calculations"] for r in trials] == [4, 4, 2, 2, 1, 0]
    # Four unique circuits across nine appearances. Each nonempty
    # trial still recomputes its own hourly winner including the pump.
    assert counts == {"peaks": 4, "replay": 5}
    assert clearance_study.evaluate(*args) == result
    assert counts == {"peaks": 8, "replay": 10}


def test_no_design_budget_does_not_create_a_diagnostic_selection():
    trials = clearance_study.evaluate(*_fixture([.04, .061], budget=0))["trials"]
    assert [trial["status"] for trial in trials] == [
        "over_capital_budget", "over_capital_budget", "no_coordinated_choice"]
    assert all(not entry["selection"] and not entry["previous_choice"] for entry in trials)


def test_changed_pair_geometry_cannot_be_kept_on_the_strength_of_a_cached_table():
    args = _fixture([.05])
    edited = args[1].power.layouts["E1"]
    edited.boxes = (spatial.Box("new", (.10, 0, 0), (.2, .1, .1)),)
    with pytest.raises(ValueError, match="direct check"):
        clearance_study.evaluate(*args)


def test_saved_diagnostic_comparison_is_strict_and_does_not_overwrite(tmp_path):
    from bsa.building_design_workflow import clearance_report

    brief, join, decision = _fixture([.05])
    summary = dict(currency="XTS", period_years=20)
    original = clearance_report.publish(tmp_path, brief, summary, join, decision, False)
    assert original == clearance_report.publish(tmp_path, brief, summary, join, decision, True)
    path = tmp_path / "clearance-study.csv"
    changed = path.read_bytes() + b" "
    path.write_bytes(changed)
    with pytest.raises(ValueError, match="clearance-study.csv"):
        clearance_report.publish(tmp_path, brief, summary, join, decision, True)
    assert path.read_bytes() == changed
