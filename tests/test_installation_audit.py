"""Hand checks on contract dimensions and the unchanged budget comparison."""

from math import inf, nextafter
from types import SimpleNamespace

import pytest

from bsa.lifecycle import PriceBook
from bsa.lifecycle.quotation import amount
from bsa.mep_design.installation_audit import Audit, _comparison, _length, _runs


def _station():
    source = dict(node="a", id="s001", box_min_m=[1.10, -.15, -.15], box_max_m=[1.40, .15, .15])
    grid = SimpleNamespace(xyz={"a": (1.25, 0, 0), "b": (3.65, 0, 0)}, diameter=.2,
                           sources={"s001": source}, axis=lambda a, b: 0,
                           site={"brief": {"connections": {"source_box_m": [.3, .3, .3]}}})
    run = dict(a="a", b="b", axis_length_m=2.4, length_m=2.1500000000000004)
    tree = dict(source="s001", runs=[run],
                nodes=dict(a=dict(kind="source", connection=source), b=dict(kind="tee")))
    return grid, tree, run


def test_charged_lengths_use_station_faces_and_cable_continues_to_centre():
    grid, tree, run = _station()
    for a, b in [("a", "b"), ("b", "a")]:
        run.update(a=a, b=b)
        assert _length(grid, tree, run, False) == amount(2.15)
        assert _length(grid, tree, run, True) == amount(2.25)
    # Insert a cable junction. Each side is billed to its centre.
    grid.xyz["m"] = (2.0, 0, 0)
    tree["nodes"]["m"] = dict(kind="tee")
    left = dict(a="a", b="m", axis_length_m=.75, length_m=.5)
    right = dict(a="m", b="b", axis_length_m=1.65, length_m=1.45)
    assert sum(_length(grid, tree, r, True) for r in [right, left]) == amount(2.25)
    assert sum(_length(grid, tree, r, False) for r in [left, right]) == amount(1.95)


def test_sizing_and_geometry_fail_closed():
    grid, tree, run = _station()
    segment = dict(id="W-s001-D001", length_m=2.15, section="B")
    case = dict(segments=[segment], failures=[])
    assert dict(_runs("water", grid, [tree], [case])) == {("W-s001-D001", "water.pipe.B"): amount(2.15)}
    with pytest.raises(ValueError, match="segment"):
        list(_runs("power", grid, [tree], [case]))
    case["failures"].append("pressure")
    with pytest.raises(ValueError, match="duty"):
        list(_runs("water", grid, [tree], [case]))
    grid.diameter = .22
    with pytest.raises(ValueError, match="face spacing"):
        _length(grid, tree, run, False)
    grid.xyz["b"] = (3.65, .1, 0)
    with pytest.raises(ValueError, match="orthogonal"):
        _length(grid, tree, run, False)


def test_unrounded_limits_preserve_each_side_of_the_boundary():
    quote = amount(7214.38)
    lower = nextafter(7214.38, -inf)
    assert _comparison(lower, lower, quote, 7214.38) == dict(
        limit=lower, service_sum_within=True, schedule_within=False, ledger_within=False)
    assert not _comparison(7158.37, nextafter(7158.37, inf), amount(7158.37), 7158.37)["service_sum_within"]
    assert _comparison(None, lower, quote, 7214.38) is None
    with pytest.raises(ValueError):
        _comparison(float("nan"), lower, quote, 7214.38)


def test_issued_comparison_does_not_waive_original_limit(monkeypatch):
    grid, tree, run = _station()
    monkeypatch.setattr("bsa.mep_design.installation_audit.Grid", lambda site: grid)
    end = dict(node="b", id="t001", box_min_m=[3.5, -.15, -.15], box_max_m=[3.8, .15, .15])
    grid.terminals = {"t001": end}
    grid.site["brief"]["connections"]["terminal_box_m"] = [.3] * 3
    grid.site["brief"]["layer"] = dict(above_floor_m=2)
    tree["nodes"]["b"] = dict(kind="terminal", connection=end)
    run["length_m"] = 2.1
    routes = dict(layouts={"L": dict(trees=["T"])}, trees={"T": tree})
    variant = dict(id="J", annual_job="annual", initial_cost=sum([2.1] * 3))
    network = dict(variant=variant)
    rates, registries, planes, bill = {}, {}, {}, []
    for name, plane, prefix, code in (("air", "A", "", "duct.S"), ("power", "E1", "E-", "power.cable.S"),
                                     ("water", "W1", "W-", "water.pipe.S")):
        variant[name] = name
        mark = prefix + "s001-D001"
        rates[code] = dict(unit="m", installed=1, life_years=10, annual_maintenance=0, replacement=1,
                           residual_fraction=0, removal=0, source="test")
        entry = dict(job="annual", geometry=plane + "-L" if prefix else "L", initial_cost=2.1,
                     choices=dict(layout="L", height_m=2))
        registries[name] = dict(variants={name: entry})
        planes[plane] = grid.site, routes
        network[name] = [dict(failures=[], segments=[dict(id=mark, section="S", length_m=2.1)])]
        bill.append(dict(asset=mark, rate=code, quantity=2.1, unit="m"))
    scenario = dict(source="test", item_factors={}, electricity_per_kwh=0, real_water_growth=0,
                    real_discount_rate=0, real_energy_growth=0, peak_per_kw_year=0, water_per_m3=0)
    book = PriceBook(dict(schema="bsa.lifecycle/1", reference="base", rates=rates, scenarios=dict(base=scenario),
                          source="test", currency="XTS", basis_date="2025-01-01", period_years=5,
                          end_condition="continued_use"))
    costs = dict(bill=bill, scenarios=book.evaluate(bill, electricity_kwh=0, peak_electric_kw=0, water_m3=0))
    audit = Audit(book, registries, planes)
    result = audit.check(network, costs, budget=6.3)
    assert result["schedule"]["installed"] == "6.3" and result["runs"] == 3
    assert result["budget"]["schedule_within"] and not result["budget"]["service_sum_within"]
    assert not result["design_accepted"]
    costs["scenarios"]["base"]["present"]["installed"] = 6
    with pytest.raises(ValueError, match="Ledger"):
        audit.check(network, costs, budget=6.3)
