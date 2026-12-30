"""Independent checks for the hydraulic and electrical branches of a building study."""

from copy import deepcopy
from math import pi

import pytest

from bsa import radial_design, service_routes, water_branches, workspace
from bsa.readback.codec import load_json
from bsa.service_routes.grid import Grid

EXAMPLE = workspace.ROOT / "examples/optimization/office-services.json"


def network(name):
    cfg = load_json(EXAMPLE)[name]
    electric = name == "power"
    key = "electrical_kw" if electric else "flow_l_s"
    kw_or_l_s = (4.0, 2.5) if electric else (0.16, 0.13)
    xyz = dict(A=[0, 0, 2.4], B=[2, 0, 2.4], C=[4, 0, 2.4], D=[2, 2, 2.4])
    rooms = [dict(id=room, **{key: q}) for room, q in zip(("X", "Y"), kw_or_l_s)]

    def port(k, field, **spec):
        return dict(id="p" + k, node=k, keepout_nodes=[], keepout_edges=[],
                    box_min_m=[x - .1 for x in xyz[k]], box_max_m=[x + .1 for x in xyz[k]],
                    **{field: ["B"]}, **spec)
    site = dict(
        frame="test", units=dict(electrical="kW") if electric else {},
        max_outer_diameter_m=cfg["layer"]["max_outer_diameter_m"], z_m=2.4, clearance_m=.025,
        nodes=[dict(id=k, xyz_m=v) for k, v in xyz.items()],
        edges=[dict(a=a, b=b, length_m=2, penetrations=[]) for a, b in ("AB", "BC", "BD")],
        rooms=rooms, sources=[port("A", "first_nodes")],
        terminals=[port(k, "last_nodes", room=r["id"], **{key: r[key]}) for k, r in zip("CD", rooms)],
    )
    grid = Grid(site)
    result = service_routes.generate(site, dict(cfg["routing"], max_sources=1, max_rooms_per_source=2))
    tree, = result["trees"].values()
    return grid, tree, cfg["hardware"]


def test_pressure_budget_uses_residual_head_and_incremental_electricity():
    grid, tree, data = network("water")
    water_branches.validate(data, grid)
    direct = water_branches.evaluate(grid, tree, data, "normal", "direct")
    lift = water_branches.evaluate(grid, tree, data, "normal", "lift", days=366)
    assert not direct["failures"] and not lift["failures"]
    assert direct["electricity_kwh"] == 0
    assert lift["water_m3"] == pytest.approx(0.29 * 3.6 * 2 * 366)
    assert lift["electricity_kwh"] == pytest.approx(.29 * 9.80665 * 3.2 / .55 * 732 / 1000)
    assert {s["reference"] for s in lift["segments"]} == {"entry_k", "tee_through_k", "tee_turn_k"}
    for k, value in direct["terminal_head_m"].items():
        assert lift["terminal_head_m"][k] == pytest.approx(value + 3.2)
        assert value == pytest.approx(9.4 - sum(s["model_head_loss_m"]
                                              for s in direct["segments"] if k in s["rooms"]))
    trunk, = [s for s in direct["segments"] if len(s["rooms"]) == 2]
    assert trunk["velocity_m_s"] == pytest.approx(.00029 * 4 / pi / .020**2)
    low = dict(data, inlet_head_m=7.9)
    assert len(water_branches.evaluate(grid, tree, low, "normal", "direct")["failures"]) == 2
    dims = {s["id"]: (s["outer_m"], s["length_m"]) for s in direct["segments"]}
    with pytest.raises(ValueError, match="section"):
        water_branches.evaluate(grid, tree, data, "normal", "direct", measured=dims)


def test_cable_whole_path_voltage_includes_shared_current_and_box_allowance():
    grid, tree, data = network("power")
    radial_design.validate(data, grid)
    result = radial_design.evaluate(grid, tree, data, "medium")
    assert not result["failures"]
    assert result["full_load_a"] == pytest.approx(6500 / 207)
    assert len(result["topology"]["feeders"]) == 1
    for s in result["segments"]:
        assert s["length_m"] == pytest.approx(1.9)
        assert s["junction_allowance_m"] == pytest.approx(.04)
        assert s["design_a"] == pytest.approx(sum(grid.demand[t] for t in s["rooms"]) * 1000 / 207)
    assert result["max_drop_percent"] == pytest.approx(1.9 * (6.5 * 7.3 + 2.5 * 18) / 207 / 2.3)
    limited = radial_design.evaluate(grid, tree, dict(data, source_limit_a=30, max_vd_percent=.01), "medium")
    assert any("at origin" in s for s in limited["failures"])
    assert any("whole-path" in s for s in limited["failures"])
    bad = deepcopy(data)
    bad["sections"]["C3"]["correction_factor"] = .7
    assert radial_design.evaluate(grid, tree, bad, "medium")["failures"]


@pytest.mark.parametrize("name", ["water", "power"])
def test_unit_and_load_integrity(name):
    grid, tree, data = network(name)
    wrong = radial_design if name == "water" else water_branches
    with pytest.raises(ValueError):
        wrong.validate(data, grid)
    tree["runs"][0][grid.duty_key] *= 2
    with pytest.raises(ValueError, match="downstream"):
        if name == "water":
            water_branches.evaluate(grid, tree, data, "normal", "direct")
        else:
            radial_design.evaluate(grid, tree, data, "medium")


@pytest.mark.parametrize("key,val", [
    ("hour_endings", [1, 1]), ("hour_endings", [0]), ("hour_endings", [True]),
    ("relative_viscosity", .001), ("inlet_head_m", -1), ("roughness_m", .002),
])
def test_nonphysical_water_assumptions(key, val):
    grid, _, data = network("water")
    with pytest.raises(ValueError):
        water_branches.validate(dict(data, **{key: val}), grid)


def test_quadratic_losses_keep_cross_terms_and_coincident_peaks():
    pytest.importorskip("numpy")
    from bsa.radial_design.profiles import Profile

    cfg = dict(supply_voltage_v=200, power_factor=1)
    p = Profile({"X": [200, 0, 400], "Y": [400, 200, 0]}, cfg)
    lines = [dict(rooms=["X", "Y"], loop_ohm=.1, design_a=3),
             dict(rooms=["Y"], loop_ohm=.2, design_a=2)]
    assert not p.gate({"X": .4, "Y": .4})
    assert p.gate({"X": .1, "Y": .4})
    with pytest.raises(ValueError):
        p.gate({"X": .5})
    assert p.loss_kwh(lines) == pytest.approx(((9 + 1 + 4) * .1 + (4 + 1) * .2) / 1000)
    assert p.peaks(lines, [2]) == pytest.approx((601.7, 200.3))
    for pump, peak in ((300, 601.7), (500, 700.3)):
        result = p.replay(lines, booster_w=pump, booster_hours=[2])
        assert result["import_peak_kw"] == pytest.approx(peak / 1000)
        assert result["import_kwh"] == pytest.approx((1200 + 2.4 + pump) / 1000)
    with pytest.raises(ValueError, match="current"):
        p.replay([dict(lines[0], design_a=2)])
    with pytest.raises(ValueError):
        Profile({"X": [float("inf")]}, cfg)
