"""Check the combined search against a Cartesian product and full cash flows."""

from itertools import combinations, product
from math import inf, nan, nextafter
from random import Random
from types import SimpleNamespace

import pytest

from bsa import workspace
from bsa.mep_design import catalogue, spatial
from bsa.mep_design.join import Join
from bsa.mep_design.rank import rank
from bsa.readback.codec import load_json

DEMO = workspace.ROOT / "examples/optimization"


def samples():
    spec = load_json(DEMO / "office-services.json")
    air = load_json(DEMO / "office-annual-distribution.json")
    return spec, air["prices"]


@pytest.mark.parametrize("defect", ["level", "fee", "mode", "budget", "tag", "scenario", "rate"])
def test_bad_policy_and_inconsistent_accounting_boundary(defect):
    spec, prices = samples()
    {
        "level": lambda: spec["power"].update(levels_m=[1, 1]),
        "fee": lambda: prices["scenarios"]["base"].update(water_per_m3=0),
        "mode": lambda: spec["policy"].update(criterion="unquantified"),
        "budget": lambda: spec["policy"].update(capital_budget=-1),
        "tag": lambda: spec["power"]["layer"].update(above_floor_m=3),
        "scenario": lambda: spec["prices"]["scenarios"].pop("dear"),
        "rate": lambda: spec["prices"]["rates"].update(unrelated={}),
    }[defect]()
    with pytest.raises(ValueError):
        catalogue.check(spec)
        catalogue.economics(prices, spec["prices"])


@pytest.mark.parametrize("gap", [0, .035, .1, .22])
def test_vectorized_reservations_against_exact_3d_pairs(gap):
    pytest.importorskip("numpy")
    rnd = Random(100)

    def box(i):
        lo = tuple(rnd.randrange(20) / 20 for _ in range(3))
        return spatial.Box(str(i), lo, tuple(v + .1 for v in lo))
    left = {i: [box(i), box(i)] for i in range(40)}
    right = {i: [box(i)] for i in range(23)}
    result = spatial.conflicts(left, right, gap)
    for (i, a), (j, b) in product(left.items(), right.items()):
        assert bool(result[i, j]) == bool(spatial.detail(a, b, gap)["failures"])


@pytest.mark.parametrize("gap", [0, spatial.TOL, .125, .5 + spatial.TOL])
def test_shared_boxes_distinct_marks_and_block_boundaries(gap, monkeypatch):
    np = pytest.importorskip("numpy")
    monkeypatch.setattr(spatial, "_BATCH", 5)

    def make(mark, x, y, z):
        return spatial.Box(mark, (x, y, z), (x + .25, y + .25, z + .25))

    # Crossing a byte boundary and forcing two-axis tiling must preserve
    # the order of each input mapping. The same mark can move between rooms.
    fixed = make("outlet", 0, 0, 0)
    left = {k: [make("outlet", k / 4, .25, 0), fixed, fixed] for k in reversed(range(11))}
    right = {k: [make(str(k), .25, k / 4, 0), make("other", 0, 0, .25)] for k in range(20)}
    right["diagonal"] = [make("diagonal", .55, .65, 0)]
    right["coincident"] = [make("duplicate", 0, 0, 0)]
    right["almost"] = [make("near", nextafter(.25, 0), 0, 0)]
    expected = np.array([[bool(spatial.detail(a, b, gap)["failures"]) for b in right.values()]
                         for a in left.values()])
    assert np.array_equal(spatial.conflicts(left, right, gap), expected)
    assert np.array_equal(spatial.conflicts(right, left, gap), expected.T)
    assert spatial.conflicts(left, {}, gap).shape == (11, 0)


def test_clearance_shares_only_identical_rows_within_each_table():
    from bsa.mep_design.join import Clearance

    def box(i):
        return spatial.Box(str(i), (i, 0, 0), (i + .25, .25, .25))

    # Exercise empty and full support, repeated masks and more than 64 distinct masks.
    right = {i: [box(i)] for i in reversed(range(7))}
    left = {k: [box(10)] + [box(i) for i in right if k & (1 << i)] for k in range(128)}
    left[128] = [box(11)]
    def pool(layouts):
        return SimpleNamespace(physical=lambda: layouts)

    check = Clearance(pool(left), pool(right), pool({i + 20: v for i, v in right.items()}), 0)
    for k, boxes in left.items():
        free = {i for i, parts in right.items() if not spatial.detail(boxes, parts, 0)["failures"]}
        assert check.aw[k] == free
        assert check.ae[k] == {i + 20 for i in free}
    assert isinstance(check.aw[0], frozenset)
    assert check.aw[0] is check.aw[128]
    assert check.tables["air_water"] == dict(tested=903, rejected=448, compatible=455)


def test_gap_is_three_dimensional_and_strict_after_tolerance():
    pytest.importorskip("numpy")
    a = spatial.Box("a", (-1, -1, -1), (0, 0, 0))
    b = spatial.Box("b", (.3, 0, .4), (1, 1, 1))
    threshold = .5 + spatial.TOL
    for limit, blocked in ((threshold, False), (nextafter(threshold, inf), True)):
        assert bool(spatial.conflicts({1: [a]}, {1: [b]}, limit)[0, 0]) is blocked
        assert bool(spatial.detail([a], [b], limit)["failures"]) is blocked


def test_one_empty_network_cannot_bypass_clash_check():
    pytest.importorskip("numpy")
    item = spatial.Box("filled", (0, 0, 0), (1, 1, 1))
    with pytest.raises(ValueError, match="physical part"):
        spatial.conflicts({"a": [item], "b": []}, {"c": [item]}, .1)
    with pytest.raises(ValueError, match="physical part"):
        spatial.detail([], [item], 0)
    for gap in (True, nan, inf, -.01):
        with pytest.raises(ValueError, match="gap"):
            spatial.conflicts({1: [item]}, {1: [item]}, gap)


def test_hourly_bound_preserves_room_order_and_separate_profile_masks():
    import numpy as np
    from bsa.mep_design.bound import _hourly_load

    profile = SimpleNamespace(facility_w=np.array([0., 10.]), hours=1,
                              hour_endings=np.array([1, 2]), index=dict(a=0, b=1, c=2),
                              currents=np.array([[2.**53, 1.], [1., 2.], [1., 3.]]))
    first = _hourly_load(profile, [1])
    second = _hourly_load(profile, [2])
    for rooms in ("abc", "cba", "abc"):
        segments = [dict(rooms=list(rooms), loop_ohm=r) for r in (0.25, 0.5)]
        values = []
        for i, watts in enumerate(profile.facility_w):
            # Match ordered array additions, without Python's compensated float sum.
            amps = 0.
            for r in rooms:
                amps += float(profile.currents[profile.index[r], i])
            values.append(watts + amps * amps * .25 + amps * amps * .5)
        a, b = values
        assert first(segments) == ((a + b) / 1000, a / 1000, b / 1000)
        assert second(segments) == ((a + b) / 1000, b / 1000, a / 1000)


def cases(budget):
    from bsa.radial_design.profiles import Profile

    spec, prices = samples()
    spec["policy"]["capital_budget"] = budget
    for plan in prices["scenarios"].values():
        plan["peak_per_kw_year"] = 20
    book = catalogue.economics(prices, spec["prices"])
    profiles = {}
    air = catalogue.Catalogue("air", {})
    water = catalogue.Catalogue("water", dict(hardware=dict(hour_endings=[2])))
    power = catalogue.Catalogue("power", {})

    def add(pool, uid, x, cost, cases, job="", **metrics):
        box = spatial.Box(uid, (x, 0, 0), (x + .1, .1, .1))
        pool.layouts[uid] = catalogue.Layout(None, [], (box,))
        rate = {"air": "light", "power": "power.entry", "water": "water.entry"}[pool.service]
        line = dict(rate=rate, quantity=cost, unit="item", asset=uid)
        pool.add(book, uid, uid, {}, dict(metrics, source_count=1), cases, [line], [], job)

    for i, (x, values) in enumerate(((0, [900, 400]), (1, [450, 800]), (2, [450, 800]))):
        job = f"job{i}"
        profiles[job] = Profile({"a": values}, spec["power"]["hardware"])
        add(air, f"a{i}", x, 3 if not i else 4, [], job, electricity_kwh=sum(values) / 1000)
    for i, x in enumerate((0, 1, 1.2)):
        parts = [dict(rooms=["a"], loop_ohm=.24 / (i + 1), design_a=10)]
        add(power, f"e{i}", x, 1 + i, [dict(segments=parts)])
    for i, (x, booster) in enumerate(((0, 0), (1, 200), (1.2, 700), (2, 0))):
        add(water, f"w{i}", x, 4 - i, [], booster_w=booster, electricity_kwh=booster / 1000, water_m3=i)
    return (air, water, power), profiles, book, spec


@pytest.mark.parametrize("budget", [None, 0, 700])
def test_independent_census_and_mixed_integer_bounds(budget):
    pytest.importorskip("scipy")
    from bsa.mep_design.bound import certify

    pools, profiles, book, spec = cases(budget)
    study = Join(pools, profiles, book, spec)
    selected = rank(study)
    found = {row.ids: row for row in study.eligible}
    visited = set()
    for triple in product(*(pool.variants.values() for pool in pools)):
        ids = tuple(it.uid for it in triple)
        boxes = [pool.layouts[uid].boxes for pool, uid in zip(pools, ids, strict=True)]
        if any(spatial.detail(a, b, spec["clearance_m"])["failures"] for a, b in combinations(boxes, 2)):
            continue
        a, w, e = triple
        load = profiles[a.job].replay(e.segments, booster_w=w.metrics["booster_w"], booster_hours=[2])
        prices = book.evaluate(a.bill + w.bill + e.bill, electricity_kwh=load["import_kwh"],
                               peak_electric_kw=load["import_peak_kw"], water_m3=w.metrics["water_m3"])
        if budget is not None and prices[book.reference]["present"]["installed"] > budget:
            continue
        visited.add(ids)
        assert found[ids].peak == pytest.approx(load["import_peak_kw"])
        assert found[ids].kwh == pytest.approx(load["import_kwh"])
        for k, v in prices.items():
            assert found[ids].prices[k] == pytest.approx(v["life_cycle_cost"])
    assert visited == found.keys()
    assert 0 < study.counts["coordinated"] < study.counts["pooled"]
    assert selected["pareto_ids"] or not found
    if found:
        front = {r.uid for r in found.values() if not any(
            r.lcc >= t.lcc and r.kwh >= t.kwh and (r.lcc > t.lcc or r.kwh > t.kwh) for t in found.values())}
        assert front == set(selected["pareto_ids"])
    proof = certify(study, selected)
    assert proof["status"] == ("optimal" if found else "infeasible")
    assert all(item["gap"] < 1e-9 for item in proof["outcomes"].values())


def test_sparse_support_has_one_row_per_geometry_set_and_keeps_each_water_option():
    np = pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    from bsa.mep_design.bound import _compatibility

    water = [SimpleNamespace(geometry=k) for k in "abacbd"]
    groups = {frozenset("ba"): [3, 0], frozenset("bc"): [1, 4], frozenset("d"): [2]}
    rows = _compatibility(5, water, groups)
    assert rows.shape == (5, 13) and rows.has_canonical_format
    assert rows.nnz == 11 + 5 + 4 + 3 + 1
    for i, j in product(range(5), range(len(water))):
        chosen = np.zeros(rows.shape[1])
        chosen[i] = chosen[j + 5] = 1
        chosen[-2:] = 500  # Peak and regret must never enter a compatibility row.
        result = rows @ chosen
        assert list(result[:2]) == [1, 1]
        allowed, = [k for k, v in groups.items() if i in v]
        assert bool((result[2:] <= 0).all()) == (water[j].geometry in allowed)


def test_no_milp_tolerance_can_buy_an_over_budget_choice():
    pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    from bsa.mep_design.bound import certify

    study = Join(*cases(None))
    for amount in sorted({r.capital for r in study.eligible}):
        for limit in (nextafter(amount, -inf), amount, nextafter(amount, inf)):
            rows = {r.ids: r for r in study.eligible if r.capital <= limit}
            restricted = Join(*cases(limit))
            decision = rank(restricted)
            proof = certify(restricted, decision)
            assert proof["status"] == ("optimal" if rows else "infeasible")
            assert {r.ids for r in restricted.eligible} == rows.keys()
            for cut in proof.get("capital_cuts", []):
                assert cut["minimum_pair_cost"] + cut["minimum_water_cost"] > limit
            if rows:
                assert proof["outcomes"]["electricity"]["primal"] == pytest.approx(
                    min(r.kwh for r in rows.values()))
                lookup = {r.uid: r for r in restricted.eligible}
                for result in proof["outcomes"].values():
                    assert lookup[result["solver_id"]].capital <= limit
                    assert lookup[result["ranked_id"]].capital <= limit
            else:
                assert decision["selected"] is None and not proof["outcomes"]
