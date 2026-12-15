"""Synthetic occupied bays exercise shared-air selection without host installations."""

import copy
import json
from pathlib import Path

import pytest
import shapely as sh

from bsa import drawing_document
from bsa.field import spaces
from bsa.plant import (
    bank_columns,
    bank_graph,
    bank_rooms,
    bank_sheet,
    bank_space,
    banks,
)
from bsa.roomair import design

ROOT = Path(__file__).resolve().parents[1]


def brief():
    return json.loads(
        (ROOT / "benchmarks/independent-hvac/shared-air.json").read_bytes()
    )


def geometry(n=5, width=2.8):
    els = []
    rooms = []
    for i in range(n):
        x = i * (width + 0.2)
        y = 4.4
        p = sh.box(x, 0, x + width, y)
        r = dict(
            id=f"t{i}",
            key=f"Z{i + 1:03d}",
            floor="A",
            kind="OFFICE",
            wkt=p.wkt,
            z=3.0,
            h=2.7,
            net_area_m2=p.area,
            base=False,
            roof=False,
            facade_m=width + (y if i == 0 else 0),
            glass_m2=1.5 * round(width / 1.5),
            edges=[dict(out=i == 0, length=y, a=[x, 0], b=[x, y])],
        )
        rooms.append(r)
        els.extend(
            [
                dict(r, category="area"),
                dict(
                    id=f"wall{i}",
                    floor="A",
                    category="structure",
                    kind="WALL",
                    z=3.0,
                    h=2.7,
                    wkt=sh.box(x - 0.2, 0, x, y).wkt,
                    guid="W" + str(i),
                ),
            ]
        )
    return dict(
        building="Analytic",
        ifc_sha256="9" * 64,
        ifc_rooms={r["id"]: dict(number=str(i)) for i, r in enumerate(rooms)},
        ifc_scope=dict(storey="Floor A"),
        zones=rooms,
        source="Synthetic",
        credit="Synthetic example",
        elements=els,
    )


def test_outdoor_counted_once_and_omni_bounded():
    m = geometry()
    r = m["zones"][1]
    b = brief()
    central = design.duty(r, b, central_outdoor=True)
    split = design.duty(r, b)
    for key in ("sensible_w", "latent_w", "heating_w"):
        assert split[key] - central[key] == pytest.approx(
            split["program"]["outdoor_" + key]
        )
    assert "fan_each_w" not in central["program"]
    point = bank_rooms.terminal("OMNI8", 209 * 0.4719474432)
    assert point["throw_m"] == pytest.approx(9 * 0.3048)
    assert point["face_pa"] == pytest.approx(0.040 * 249.08891)
    assert point["nc_bound"] == 10
    with pytest.raises(ValueError, match="curve"):
        bank_rooms.terminal("OMNI8", 60)


def test_all_rooms_trace_and_fail_closed(tmp_path):
    m = geometry()
    b = brief()
    p = banks.plan(m, b, ["a", "b"])
    assert len(p["banks"]) == 1
    bank = p["banks"][0]
    assert len(bank["rooms"]) == 5 and len(bank["cuts"]) == 10
    assert bank["heights"]["head_m"] >= b["shared_air"]["opening_head_m"] - 1e-8
    assert bank["performance"]["sides"]["S"]["q_m3h"] == sum(
        r["flow_lps"] * 3.6 for r in bank["rooms"].values()
    )
    assert all(
        k in bank["network"]["ducts"] for k in ["MS005A", "BE002A", "DOA01W", "DEA01W"]
    )
    level = dict(id="A", rooms=m["zones"], h=2.7, z=3)
    for fn in (bank_sheet.floor, bank_sheet.section):
        doc = fn(m, level, p)
        drawing_document.validate(doc)
        cad, _ = drawing_document.author(doc)
        path = tmp_path / (doc["sheet"]["number"] + ".dxf")
        cad.saveas(path)
        assert bank_sheet.verify(doc, path) > 30
        tag = next(iter(cad.modelspace().query("TEXT")))
        tag.dxf.text = "Altered"
        cad.saveas(path)
        with pytest.raises(ValueError, match="DWG text"):
            bank_sheet.verify(doc, path)
    invalid = copy.deepcopy(bank["network"])
    invalid["ducts"]["MS002A"]["q"] -= 5
    with pytest.raises(ValueError, match="flow mismatch"):
        bank_graph.solve(invalid, bank_rooms.conditions(b), "S")
    m["zones"][0]["edges"][0]["out"] = False
    with pytest.raises(ValueError, match="no exterior end"):
        banks.plan(m, b, ["a", "b"])


def test_peak_reset_and_automatic_duct_revisions():
    m = geometry(width=5.8)
    b = brief()
    bank = banks.plan(m, b, ["a", "b"])["banks"][0]
    assert bank["unit"] == "B"
    assert bank["heights"]["shift_m"] == pytest.approx(0.035)
    assert min(r["free_m"] for r in bank["rooms"].values()) > 2.1
    assert bank["performance"]["changes"]
    for side, row in bank["performance"]["sides"].items():
        assert row["required_pa"] <= bank["performance"]["limits_pa"][side]
    for q in bank["controls"].values():
        assert max(v["deviation_k"] for v in q.values()) <= 1
    b["shared_air"]["opening_head_m"] = 0.15
    with pytest.raises(ValueError, match="No supported service route"):
        banks.plan(m, b, ["a", "b"])


def loading_spec(s=5, e=5):
    return dict(
        control="constant_volume",
        source="Synthetic comparison",
        basis="assumption",
        added_pa=dict(S=s, E=e),
    )


def test_loaded_design_reselects_ducts_and_preserves_project_reserve():
    b = brief()
    old = banks.plan(geometry(), b, ["a", "b"])["banks"][0]
    assert "loaded" not in old["performance"]
    b["shared_air"]["filter_loading"] = loading_spec()
    air = bank_rooms.conditions(b)
    selected = next(p for p in air["units"] if p["id"] == old["unit"])
    with pytest.raises(ValueError, match="Loaded fan pressure shortfall.*E"):
        bank_graph.performance(
            copy.deepcopy(old["network"]),
            air,
            selected,
            old["supply_c"],
            old["heat_supply_c"],
        )
    bank = banks.plan(geometry(), b, ["a", "b"])["banks"][0]
    p = bank["performance"]
    loaded = p["loaded"]
    assert bank["unit"] == old["unit"]
    assert len(p["changes"]) > len(old["performance"]["changes"])
    assert loaded["field_verified"] is False
    assert loaded["sides"]["E"]["initial_margin_pa"] < 0
    assert loaded["reserve_pa"] == air["fan_reserve_pa"]
    assert loaded["added_fan_w"] == pytest.approx(
        10 * p["plant"]["q"] / 3600 / air["fan_eff"]
    )
    for i, code in enumerate("SE"):
        clean = p["sides"][code]
        state = loaded["sides"][code]
        assert state["margin_pa"] >= 0
        assert state["margin_pa"] == pytest.approx(
            p["limits_pa"][code] - clean["required_pa"] - 5
        )
        assert loaded["plant"]["static_pa"][i] == pytest.approx(
            clean["required_pa"] + 5
        )
        assert state["terminal_lps"].keys() == clean["paths"].keys()
        for mark, path in clean["paths"].items():
            assert state["terminal_lps"][mark] == pytest.approx(
                clean["duct_m3h"][path[-1]] / 3.6
            )
            assert state["path_pa"][mark] == pytest.approx(clean["path_pa"][mark] + 5)
    assert loaded["plant"]["reheat_kw"] < p["plant"]["reheat_kw"]


def test_loaded_design_can_reselect_handler_or_reject_all():
    b = brief()
    m = geometry(width=5.8)
    base = banks.plan(m, b, ["a", "b"])["banks"][0]
    b["shared_air"]["filter_loading"] = loading_spec(23, 23)
    loaded = banks.plan(m, b, ["a", "b"])["banks"][0]
    assert (base["unit"], loaded["unit"]) == ("B", "C")
    b["shared_air"]["filter_loading"] = loading_spec(800, 0)
    with pytest.raises(ValueError, match="No remaining bore"):
        banks.plan(m, b, ["a", "b"])


@pytest.mark.parametrize(
    "change",
    [
        {"basis": "measured"},
        {"source": " "},
        {"control": "fixed_speed"},
        {"added_pa": {"S": True, "E": 4}},
        {"added_pa": {"E": 0}},
        {"added_pa": {"S": -1, "E": 5}},
        {"added_pa": {"S": 0, "E": 0}},
        {"added_pa": {"S": 4, "E": float("inf")}},
    ],
)
def test_filter_source_and_physical_bounds(change):
    b = brief()
    b["shared_air"]["filter_loading"] = loading_spec() | change
    with pytest.raises(ValueError, match="filter"):
        banks.plan(geometry(), b, ["a", "b"])


def test_penetration_blocker_and_equipment_gap():
    m = geometry()
    b = brief()
    m["elements"].append(
        dict(
            id="obstacle",
            category="structure",
            kind="COLUMN",
            floor="A",
            z=3,
            h=2.7,
            wkt=sh.box(0.4, 0.3, 0.8, 0.9).wkt,
        )
    )
    with pytest.raises(ValueError, match="obstacle"):
        banks.plan(m, b, ["a", "b"])
    m["elements"].pop()
    for unit in b["shared_air"]["units"]:
        unit["cooling_kw"] = 1
    with pytest.raises(ValueError, match="Coil capacity"):
        banks.plan(m, b, ["a", "b"])


def test_replan_quantity_and_spacing():
    r = geometry(width=5.8)["zones"][1]
    b = brief()
    cfg = bank_rooms.conditions(b)
    first = bank_rooms.layout(r, cfg, b, 14)
    assert first["count"] == 1
    b["room_program"]["rooms"][r["id"]] = dict(people=9, source="Change test")
    second = bank_rooms.layout(r, cfg, b, 16)
    assert second["count"] == 2 and second["flow_lps"] > first["flow_lps"]
    assert second["coverage"] >= b["limits"]["minimum_coverage"]
    entry = dict(
        network=dict(
            nodes={k: dict(size=[1] * 3, xyz=[0, 0, 1]) for k in ["k1", "k2"]}, ducts={}
        )
    )
    with pytest.raises(ValueError, match="clash"):
        bank_space.check_spacing([entry], cfg)


def column_room(width=5.8, size=0.48):
    m = geometry(n=1, width=width)
    room = m["zones"][0]
    room.update(glass_m2=1.5, base=True, roof=True, facade_m=width + 8.8)
    m["elements"][0].update(room)
    bounds = sh.box(
        (width - size) / 2, 2.02 - size / 2, (width + size) / 2, 2.02 + size / 2
    )
    m["elements"].append(
        dict(m["elements"][1], kind="COLUMN", id="core", wkt=bounds.wkt)
    )
    return m


def test_column_reselects_terminal_and_rebalances_both_sides():
    m = column_room()
    b = brief()
    empty = copy.deepcopy(m)
    empty["elements"].pop()
    original = banks.plan(empty, b, ["m", "b"])["banks"][0]
    changed = banks.plan(m, b, ["m2", "b"])["banks"][0]
    a = original["rooms"]["Z001"]
    r = changed["rooms"]["Z001"]
    assert a["count"] == 1 and r["count"] == 2
    assert a["terminal"]["model"] == "OMNI10" and r["terminal"]["model"] == "OMNI8"
    assert r["flow_lps"] > a["flow_lps"]
    assert r["coverage"] >= b["limits"]["minimum_coverage"]
    check = r["column_check"]
    assert check["comparisons"]["1 x OMNI10"]["qualified"] == 0
    assert check["columns"] == ["core"] and check["footprint_m2"] == pytest.approx(
        0.48**2
    )
    assert r["column_gap_m"] >= check["minimum_gap_m"]
    for side in "SE":
        t = changed["performance"]["sides"][side]
        assert t["q_m3h"] == r["flow_lps"] * 3.6
        assert set(t["balance_pa"]) == {side + "001A", side + "001B"}
        assert changed["network"]["ducts"]["B" + side + "001B"]["mm"] == 203.2
    solids = {k: low for k, _, low, _ in bank_space.solids(changed["network"])}
    assert solids["S001B"] == pytest.approx(m["zones"][0]["z"] + r["free_m"])


def test_column_shifts_single_terminal_and_preserves_denominator_under_overhang():
    m, b = column_room(2.8, 0.24), brief()
    r = banks.plan(m, b, ["m", "b"])["banks"][0]["rooms"]["Z001"]
    check = r["column_check"]
    assert r["count"] == 1
    assert check["original"]["visible"] == check["original"]["gap_m"] == 0
    assert r["supply"] != check["original"]["supply"]
    room = m["zones"][0]
    m["elements"][-1].update(z=5.2, h=0.5)
    air = bank_rooms.conditions(b)
    s = bank_columns.screen(room, spaces.parse(m)["A"], air)
    grid = design.throw_grid(spaces.polygon(room))
    assert len(s.points) == len(grid) > check["grid_points"]
    assert s.removed_m2 == 0
    across = ((grid[:, 0] - 2.6) ** 2 + (grid[:, 1] - 2.02) ** 2).argmin()
    assert s.distance(0.6, 2.02)[across] == float("inf")
    m["elements"][-1].update(z=3, h=1)
    assert bank_columns.screen(room, spaces.parse(m)["A"], air) is None


def test_column_replay_checks_native_duty_and_locations():
    m, b = column_room(), brief()
    a = banks.plan(m, b, ["m", "b"])["banks"][0]
    cfg = bank_rooms.conditions(b)
    net = a["network"]
    data = {}
    for mark in net["roles"]:
        branch = net["ducts"]["B" + mark]
        node = net["nodes"][mark]
        data[mark] = dict(
            xyz=node["xyz"][:],
            selection=node["selection"],
            airflow=branch["q"],
            ports=[dict(mm=branch["mm"])],
        )
    bank_columns.confirm(m, cfg, a, data, b)
    r = a["rooms"]["Z001"]
    assert r["column_check"]["native"]["covered"] == r["covered_points"]
    data["S001A"]["airflow"] += 10
    with pytest.raises(ValueError, match="terminal throw"):
        bank_columns.confirm(m, cfg, a, data, b)
    data["S001A"]["airflow"] -= 10
    data["S001A"]["xyz"][0] = 2.9
    with pytest.raises(ValueError, match="coverage"):
        bank_columns.confirm(m, cfg, a, data, b)
    m["elements"].pop()
    with pytest.raises(ValueError, match="Column inventory changed"):
        bank_columns.confirm(m, cfg, a, data, b)


def test_column_exhaustion_keeps_limits():
    m, b = column_room(4.4), brief()
    prior = copy.deepcopy((m, b))
    with pytest.raises(ValueError, match="columns core"):
        banks.plan(m, b, ["m", "b"])
    assert prior == (m, b)
    m["elements"][-1]["wkt"] = m["zones"][0]["wkt"]
    with pytest.raises(ValueError, match="No throw area"):
        banks.plan(m, b, ["m", "b"])


def opposing_route():
    m = geometry(n=2)
    # Separate office bays. Both propose weather connections into the same court.
    a, b = m["zones"]
    a["edges"].append(dict(a=[2.8, 0], b=[2.8, 4.4], length=4.4, out=True))
    a["facade_m"] += 4.4
    b["edges"] = [dict(a=[12.8, 0], b=[12.8, 4.4], length=4.4, out=True)]
    b["facade_m"] += 4.4
    b["wkt"] = sh.box(12.8, 0, 15.6, 4.4).wkt
    m["elements"][0].update(a)
    m["elements"][2].update(b)
    m["elements"][3]["wkt"] = sh.box(12.6, 0, 12.8, 4.4).wkt
    m["elements"].append(
        dict(m["elements"][1], id="east", guid="east", wkt=sh.box(2.8, 0, 3, 4.4).wkt)
    )
    return m


def test_courtyard_clash_revises_first_group_on_the_design_source():
    m, b = opposing_route(), brief()
    original = copy.deepcopy(m)
    result = banks.plan(m, b, ["m", "b"])
    assert original == m
    change = result["route_correction"]
    assert "OA01E" in change["cause"] and "DOA02W" in change["cause"]
    assert change["before"][0][0]["sign"] == -1
    assert change["after"][0][0]["sign"] == 1
    assert change["before"][1] == change["after"][1]
    assert change["before_metrics"][0] == result["metrics"][0]
    assert result["metrics"][-1] > change["before_metrics"][-1]
    assert result["metrics"][2] > change["before_metrics"][2]
    assert [x["tag"] for x in result["banks"]] == ["01W", "02W"]
    assert [v["wall"] for bank in result["banks"] for v in bank["cuts"]] == [
        "wall0",
        "wall0",
        "wall1",
        "wall1",
    ]
    bank_space.check_spacing(result["banks"], b["shared_air"])
    assert banks.plan(m, b, ["m", "b"]) == result
