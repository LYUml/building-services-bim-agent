"""Check design, quantities, pressure and energy for all small-grid forests."""

from collections import Counter
from math import pi

import pytest

from bsa import workspace
from bsa.optimization import solve
from bsa.readback.codec import load_json
from bsa.system_design import economics
from bsa.system_design.domain import Domain
from test_service_routes import settings, small_site


def example():
    p = load_json(workspace.ROOT / "examples/optimization/office-distribution.json")
    p["routing"] = settings()
    return p


def test_small_grid_designs():
    p = example()
    d = Domain(p, small_site())
    result = solve(p["policy"], d)
    assert result["search_complete"] and result["evaluated_count"] == 9 * 12
    assert result["feasible_count"] and result["selected_id"]
    best = min((r for r in result["candidates"] if r["feasible"]),
               key=lambda r: (r["metrics"]["life_cycle_cost"] + 2 * r["metrics"]["electricity_kwh"], r["id"]))
    assert best["id"] == result["selected_id"]
    costs = economics.summarize(d, result)
    assert costs["policy_id"] == best["id"]
    assert set(costs["by_source_count"]) == {"1", "2"}
    for row in result["candidates"]:
        x = row["choices"]
        trees, cases = d.assemble(x, detail=True)
        m = row["metrics"]
        assert m["flow_l_s"] == pytest.approx(37)
        assert m["tee_count"] + m["source_count"] == 3
        assert m["life_cycle_cost"] == pytest.approx(sum(m[k] for k in (
            "initial_cost", "maintenance_pv", "replacement_pv", "removal_pv", "energy_pv", "residual_credit_pv"
        )))
        series = d.combine(x, trees, cases, detail=True)["details"]["bill"]
        rates = Counter(e["rate"] for e in series)
        for kind, expected in dict(entry=m["source_count"], terminal=3, elbow=m["elbow_count"],
                                   tee=m["tee_count"], opening=m["opening_count"]).items():
            assert rates[kind] == expected
        assert sum(e["quantity"] for e in series if e["unit"] == "m") == pytest.approx(m["duct_length_m"])
        supply_wh = 0
        for tree, case in zip(trees, cases, strict=True):
            net = case["design"]["network_at_budget"]
            assert net["supply_flow_m3_s"] == pytest.approx(tree["flow_l_s"] / 1000)
            segments = {v["id"]: v for v in case["segments"]}
            for s in net["segments"]:
                segment = segments[s["id"]]
                v = 4 * s["flow_m3_s"] / (pi * segment["diameter_m"] ** 2)
                assert v == pytest.approx(s["velocity_m_s"])
                k = d.config["losses"][segment["loss_reference"]]
                assert s["minor_pa"] == pytest.approx(0.5 * d.config["fluid"]["density_kg_m3"] * v ** 2 * k)
            for name, b in case["bins"].items():
                spec = d.config["operation"]["bins"][name]
                q = tree["flow_l_s"] * spec["fraction"] / 1000
                supply_wh += q * b["command_pa"] / d.config["fans"][x["fan"]]["efficiency"] * spec["hours"]
                if x["control"] == "hold":
                    assert b["command_pa"] == case["design"]["command_pa"]
                else:
                    assert min(b["terminal_surplus_pa"].values()) == pytest.approx(2)
        assert m["electricity_kwh"] == pytest.approx(supply_wh / 1000)


@pytest.mark.parametrize("defect", [
    "missing", "unit", "fixed", "diameter", "hole", "inverted", "fan", "hours", "budget", "penalty",
])
def test_invalid_designs_fail_before_search(defect):
    p = example()
    c = p["distribution"]
    rates = p["prices"]["rates"]
    {
        "missing": lambda: rates.pop("opening"),
        "unit": lambda: rates["duct.D80"].update(unit="item"),
        "fixed": lambda: c.update(common_items=[dict(asset="duplicate", rate="entry", quantity=1, unit="item")]),
        "diameter": lambda: c["sections"]["D100"].update(outer_m=.201),
        "hole": lambda: c["sizing"]["compact"].pop(),
        "inverted": lambda: c["sizing"]["medium"][2].update(section="D80"),
        "fan": lambda: c["fans"]["basic"].update(efficiency=1.1),
        "hours": lambda: next(iter(c["operation"]["bins"].values())).update(hours=9000),
        "budget": lambda: p["policy"]["search"].update(max_evaluations=100),
        "penalty": lambda: c["losses"].update(elbow_k=-1),
    }[defect]()
    with pytest.raises(ValueError):
        Domain(p, small_site())


def test_physical_failures_cannot_be_bought_off():
    p = example()
    for fan in p["distribution"]["fans"].values():
        fan.update(input_limit_w=.001, flow_limit_l_s=1, available_pa=50)
    d = Domain(p, small_site())
    result = solve(p["policy"], d)
    assert result["feasible_count"] == 0
    assert result["selected_id"] is None and not result["pareto_ids"]
    for row in result["candidates"]:
        for kind in ("electrical input", "flow", "pressure"):
            assert any(kind + " limit" in f for f in row["failures"])
    assert economics.summarize(d, result)["issued_ids"] == [result["baseline_id"]]
