"""Compare coordination witnesses to full physical products, including ties."""

from itertools import product
from math import inf, nan, nextafter
from random import Random
from types import SimpleNamespace

import pytest

from bsa.mep_design import catalogue, spatial
from bsa.mep_design.join import Join
from bsa.mep_design.rank import rank, tie_counts


REDUCED = dict(method="strict_dominance", source="Check against every member of the same product.")


def _case():
    from bsa.radial_design.profiles import Profile

    def tariff(peak):
        spec = dict(water_per_m3=0, electricity_per_kwh=0, peak_per_kw_year=peak)
        return SimpleNamespace(energy_factor=1, water_factor=1, spec=spec)

    book = SimpleNamespace(reference="peak", scenarios=dict(peak=tariff(20), flat=tariff(0)))
    profiles = {}
    policy = dict(criterion="minimax_regret", capital_budget=None, electricity_weight=2)
    pools = [catalogue.Catalogue(k, dict(hardware=dict(hour_endings=[2]))) for k in ("air", "water", "power")]

    def add(uid, cap, position, *, feeds=1, load=(500, 500), pump=0, volume=2, flat=None):
        pool = pools["awe".index(uid[0])]
        box = spatial.Box(uid, (position, 0, 0), (position + .1, .1, .1))
        pool.layouts[uid] = catalogue.Layout(None, [], (box,))
        costs = dict(peak=cap, flat=cap if flat is None else flat)
        fields = dict(source_count=feeds)
        if pool.service == "air":
            profiles[uid] = Profile({"room": load}, dict(power_factor=1, supply_voltage_v=230))
            fields.update(electricity_kwh=sum(load) / 1000)
        if pool.service == "water":
            fields.update(electricity_kwh=pump / 1000, booster_w=pump, water_m3=volume)
        pool.variants[uid] = catalogue.Variant(uid, uid, {}, fields, [], [], costs, cap, uid)

    return (pools, profiles, book, dict(policy=policy, clearance_m=.04)), add


def _check(data, *, milp=False):
    pools, profiles, book, brief = data
    full = Join(*data)
    small = Join(pools, profiles, book, dict(brief, coordination=REDUCED))
    census = {k: small.counts[k] for k in full.counts}
    assert census == full.counts
    assert small.counts["retained"] == len(small.eligible)
    assert small.counts["strictly_dominated"] == len(full.eligible) - len(small.eligible)
    direct = {v.uid: v for v in full.eligible}
    retained = {v.uid: v for v in small.eligible}
    assert list(retained) == [k for k in direct if k in retained]
    for criterion in ("capital", "weighted", "electricity", "minimax_regret"):
        brief["policy"]["criterion"] = criterion
        decision = rank(small)
        assert decision == rank(full)
        assert tie_counts(retained, decision["winners"]) == tie_counts(direct, decision["winners"])
    audit = small.reduction.record()
    for uid, row in direct.items():
        reconstructed = small.omitted(row.ids, decision["best_cost"])
        if uid in retained:
            assert reconstructed is None
            assert retained[uid].record() == row.record()
            continue
        assert reconstructed.record() == row.record()
        i = next(k for k, p in enumerate(audit["pairs"])
                 if (p["air"], p["power"]) == (row.ids[0], row.ids[2]))
        p = audit["pairs"][i]
        w = audit["supports"][p["support"]]
        j = w["water"].index(row.ids[1])
        other = audit["pairs"][p["witness"]]
        assert other["support"] == p["support"] and int(uid[1:]) == p["offset"] + j + 1
        better = retained[f'J{other["offset"] + w["witness"][j] + 1:07d}']
        assert better.feeds == row.feeds
        assert better.capital < row.capital and better.kwh <= row.kwh and better.peak <= row.peak
        assert all(better.prices[k] < v for k, v in row.prices.items())
        assert better.weighted < row.weighted and better.regret < row.regret
    if milp:
        from bsa.mep_design.bound import certify
        proof = certify(small, decision)
        audit = proof.pop("full_product")
        assert audit["eligible"] == len(direct)
        assert audit["best_by_feeds"].keys() == decision["best_by_feeds"].keys()
        assert proof == certify(full, decision)
    return small


def test_full_ids_equal_meter_multiplicity_and_strict_capital_boundaries():
    pytest.importorskip("numpy")
    data, add = _case()
    add("a2", 20, 1)
    add("a1", 10, 1)
    add("w2", 5, 2)
    add("w1", 3, 2)
    add("e1", 1, 3)
    for budget, count in ((None, 4), (26, 4), (nextafter(26, -inf), 3), (24, 3),
                          (nextafter(24, -inf), 2), (14, 1), (nextafter(14, -inf), 0)):
        data[-1]["policy"]["capital_budget"] = budget
        study = _check(data)
        assert study.counts["eligible"] == count
        assert study.omitted(("a2", "w1", "missing"), {}) is None
        if count:
            winner, = study.eligible
            assert winner.uid == "J0000003" and winner.electricity_ties == count
        else:
            assert study.omitted(("a2", "w2", "e1"), {}) is None


def test_clearance_step_changes_the_cheapest_substitute_at_a_hard_budget():
    """Enumerate physical IDs without trusting either join's support or ranking."""
    pytest.importorskip("numpy")
    distance = .14 - .1
    edge = distance + 1e-7
    # The two tied air layouts can use cheap water only at the lower gap.
    # Moving to a3 costs one more, less than switching to w2 at the tight gap.
    air = [("a1", 10, 0), ("a2", 10, 0), ("a3", 11, 1)]
    water = [("w1", 3, .14), ("w2", 5, 2)]
    power = [("e1", 1, 3), ("e2", 2, 3)]
    for reverse in (False, True):
        data, add = _case()
        items = air + water + power
        for args in reversed(items) if reverse else items:
            add(*args)
        for gap in (edge, nextafter(edge, inf)):
            data[-1]["clearance_m"] = gap
            for budget in (nextafter(14, -inf), 14, nextafter(15, -inf), 15, 18):
                data[-1]["policy"]["capital_budget"] = budget
                expected = []
                for a, w, e in product(air, water, power):
                    if a[2] == 0 and w[0] == "w1" and distance < gap - 1e-7:
                        continue
                    cost = a[1] + e[1] + w[1]
                    if cost <= budget:
                        expected.append((cost, (a[0], w[0], e[0])))
                study = _check(data)
                assert study.counts["eligible"] == len(expected)
                result = rank(study)
                rows = {r.uid: r for r in study.eligible}
                if not expected:
                    assert result["selected"] is None and not rows
                    continue
                # Identical two-hour demand, zero pumping and equal tariff adders.
                low, winner = min(expected)
                assert {rows[k].ids for k in result["winners"].values()} == {winner}
                assert {rows[k].ids for k in result["pareto_ids"]} == {
                    ids for cost, ids in expected if cost == low}
                ties = tie_counts(rows, result["winners"])
                assert ties["electricity"] == len(expected)
                assert ties["capital"] == sum(cost == low for cost, _ in expected)


def test_cheap_low_kwh_pair_loses_on_peak_when_pump_starts():
    pytest.importorskip("scipy")
    data, add = _case()
    add("a1", 10, 1, load=(200, 800))
    add("a2", 11, 1, load=(900, 200))
    add("w1", 1, 2, pump=400)
    add("e1", 1, 3)
    # 12 + 20 * 1.2 versus 13 + 20 * .9, despite 1.4 versus 1.5 kWh.
    study = _check(data, milp=True)
    assert [r.lcc for r in study.eligible] == [36, 31]
    assert rank(study)["winners"]["lcc.peak"] == "J0000002"


def test_distinct_support_feed_count_scenario_or_tiny_cost_change_is_preserved():
    pytest.importorskip("numpy")
    data, add = _case()
    add("a1", 10, 1)
    add("a2", 10 + 1e-9, 1)
    add("a3", 11, 1, flat=8)
    add("a4", 11, 1, feeds=2)
    add("a5", 12, 2)
    add("w1", 1, 1)
    add("w2", 20, 3)
    add("e1", 1, 4)
    study = _check(data)
    # Only w2 at a5 has a cheaper compatible substitute. At a1..4 w1 clashes.
    assert study.counts["eligible"] == 6 and len(study.eligible) == 5
    assert rank(study)["winners"]["capital"] == "J0000005"


def test_shuffled_catalogues_and_partial_supports_match_each_exhaustive_winner():
    pytest.importorskip("numpy")
    for i in range(16):
        rng = Random(i)
        data, add = _case()
        for letter, pos in zip("awe", [1, 2, 3], strict=True):
            for uid in rng.sample(range(8), 8):
                add(letter + str(uid), rng.choice([1, 1, 2, 3, 5]), rng.choice([pos, pos, 4]),
                    feeds=rng.choice([1, 1, 2]), pump=rng.choice([0, 0, 200]),
                    load=rng.choice([(500, 500), (500, 500), (500, 600), (700, 300)]))
        data[-1]["policy"]["capital_budget"] = rng.choice([None, 6, 9])
        _check(data)


@pytest.mark.parametrize("bad", [None, {}, dict(REDUCED, source=""), dict(REDUCED, extra=True),
                                  dict(REDUCED, method="unknown")])
def test_request_cannot_silently_change_mode(bad):
    with pytest.raises(ValueError, match="[Cc]oordination"):
        catalogue.reduced(dict(coordination=bad))


@pytest.mark.parametrize("bad", [nan, inf, -inf])
def test_an_invalid_skipped_cost_cannot_be_hidden(bad):
    pytest.importorskip("numpy")
    data, add = _case()
    add("a1", 10, 1)
    add("a2", 12, 1, flat=bad)
    add("w1", 1, 2)
    add("e1", 1, 3)
    data[-1]["coordination"] = REDUCED
    with pytest.raises(ValueError, match="Nonfinite"):
        Join(*data)


@pytest.mark.parametrize("defect", ["rank", "feed", "counts", "load"])
def test_all_original_columns_are_checked_even_when_one_row_remains(defect):
    pytest.importorskip("scipy")
    from bsa.mep_design.bound import certify

    data, add = _case()
    add("a1", 1, 1)
    add("a2", 4, 1, load=(800, 800))
    add("w1", 1, 2)
    add("w2", 3, 2)
    add("e1", 1, 3)
    data[-1]["coordination"] = REDUCED
    study = Join(*data)
    decision = rank(study)
    row, = study.eligible
    assert study.counts["eligible"] == 4
    if defect == "rank":
        row.weighted -= .01
    elif defect == "feed":
        decision["best_by_feeds"].clear()
    elif defect == "counts":
        study.counts["eligible"] -= 1
    else:
        # Only the pruned, dearer choice has changed.
        study.profiles["a2"].facility_w[:] = 0
    with pytest.raises(ValueError, match="full-product|Full product"):
        certify(study, decision)


def test_direct_product_uses_all_blocks_even_for_infeasible_budgets(monkeypatch):
    pytest.importorskip("scipy")
    from bsa.mep_design import census

    split = census._blocks
    monkeypatch.setattr(census, "_blocks", lambda model: split(model, size=2))
    data, add = _case()
    for i in range(5):
        add(f"a{i}", 1 + i, 1)
        add(f"w{i}", 1 + i, 2)
        add(f"e{i}", 1 + i, 3)
    for budget in (None, 2, nextafter(5, -inf), 5):
        data[-1]["policy"]["capital_budget"] = budget
        _check(data, milp=True)
