"""The geometric routing kernel never treats electrical load as volumetric flow."""

from copy import deepcopy

import pytest

from bsa import routing_site, workspace
from bsa.readback.codec import load_json
from bsa.routing_site.brief import Brief
from bsa.service_routes import branches, generate
from bsa.service_routes.grid import Grid
from test_service_routes import settings, small_site, signature


def test_identical_trees_with_distinct_physical_quantities():
    liquid = small_site()
    power = deepcopy(liquid)
    power["units"] = {"length": "m", "electrical": "kW"}
    for row in power["rooms"] + power["terminals"]:
        row["electrical_kw"] = row.pop("flow_l_s") / 10
    g = Grid(power)
    assert g.duty_key == "electrical_kw"
    ref = generate(liquid, settings())
    actual = generate(power, settings())
    assert {signature(ref, row) for row in ref["layouts"].values()} == {
        signature(actual, row) for row in actual["layouts"].values()
    }
    for row in actual["layouts"].values():
        trees = [actual["trees"][k] for k in row["trees"]]
        assert sum(t["electrical_kw"] for t in trees) == pytest.approx(3.7)
        for tree in trees:
            paths, loads = branches.downstream(g, tree)
            assert set(paths) == set(tree["outlets"]) and all(loads)
            schedule = [{"through_kw": 2, "section": "A"}, {"through_kw": 4, "section": "B"}]
            branches.schedule(schedule, {"A", "B"}, "through_kw", tree["electrical_kw"])
            picked = branches.sections(tree, schedule, "electrical_kw", "through_kw")
            for run, section in zip(tree["runs"], picked, strict=True):
                assert section == ("A" if run["electrical_kw"] <= 2 else "B")
            assert "flow_l_s" not in tree
            assert all("electrical_kw" in r and "flow_l_s" not in r for r in tree["runs"])
    power["terminals"][0].update(flow_l_s=1)
    with pytest.raises(ValueError, match="Mixed"):
        Grid(power)


def test_bound_office_branch_demand():
    pytest.importorskip("ifcopenshell")
    path = workspace.ROOT / "examples/routing-site"
    brief = load_json(path / "office-supply.json")
    service = brief["service"]
    service.update(by_kind_kw=dict(Office=4, East=2.5, Annex=2))
    with pytest.raises(ValueError, match="one room duty"):
        Brief.read(brief)
    del service["by_kind_l_s_m2"]
    service["source"] = "Example connected active loads at three room service points."
    site = routing_site.build(brief, model=path / "office.ifc")
    assert site["units"] == {"length": "m", "electrical": "kW"}
    assert sum(Grid(site).demand.values()) == 8.5
    assert all("electrical_kw" in t and "flow_l_s" not in t for t in site["terminals"])
    with pytest.raises(ValueError, match="volumetric"):
        Brief.read(brief).flow(None)
    routing_site.verify(brief, model=path / "office.ifc", site=site)
