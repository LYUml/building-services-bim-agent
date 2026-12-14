"""Synthetic occupied bays exercise shared-air selection without host installations."""

import copy
import json
from pathlib import Path

import pytest
import shapely as sh

from bsa import drawing_document
from bsa.plant import bank_graph, bank_rooms, bank_sheet, bank_space, banks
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
