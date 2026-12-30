"""Check the combined search against a Cartesian product and full cash flows."""

from itertools import combinations, product
from random import Random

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
