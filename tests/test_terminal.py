"""Ceiling terminal choice must survive hydraulic, native and paper replay."""

import json
import math
from pathlib import Path
import runpy

import ezdxf
import pytest

from bsa.roomair import design, native, sheet
from bsa.split_system import performance, terminals

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def b():
    return json.loads((ROOT / "benchmarks/exposure/brief.json").read_bytes())


def test_titus_catalogue_and_independent_operating_point(b):
    d = b["devices"][0]
    b["split"]["terminal_models"] = ["TMRA", "TMS20"]
    room = dict(wkt="POLYGON ((0 0,5.6 0,5.6 4.4,0 4.4,0 0))", h=2.7, id="A")
    line = [2.8, 2.2, 4.52, 2.2]
    tmra = design.performance(room, b, d, line)
    tms = design.performance(room, b, d, line, terminal="TMS20")
    assert tmra["speed_checks"][0]["status"] == "fail"
    assert [q["status"] for q in tms["speed_checks"]] == ["pass"] * 3
    fan = performance.air(d, 1.72, b, model="TMS20")
    w = (145 / 0.4719474432 - 273) / 54
    assert tms["terminal_pa"] == pytest.approx((0.032 + 0.013 * w) * 249.08891)
    assert tms["t50_m"] == pytest.approx((10 + w) * 0.3048)
    assert fan["path_pa"] == pytest.approx(tms["external_pa"])
    assert fan["terminal_nc_upper"] == 17
    assert fan["path_pa"] + fan["trim_pa"] == pytest.approx(30.04)
    check = runpy.run_path(str(ROOT / "benchmarks/split-system/judge.py"))["fan"]
    errors = []
    res = check(
        d,
        1.72,
        b,
        lambda valid, name: errors.extend([] if valid else [name]),
        alternative=terminals.TMS["rows"],
    )
    assert not errors
    assert res == pytest.approx(
        tuple(
            fan[x]
            for x in (
                "dirty_lps",
                "trim_pa",
                "t50_m",
                "dirty_t50_m",
            )
        )
    )
    b["split"]["nc_max"] = 16
    assert performance.air(d, 1.72, b, model="TMS20")["status"] == "fail"


def test_scope_neck_and_protrusion(b):
    device = b["devices"][0]
    with pytest.raises(ValueError, match="scope"):
        terminals.check(b, "TMS20", device, {"h": 3})
    b["ifc"] = {}
    assert terminals.models(b) == ["TMRA", "TMS20"]
    with pytest.raises(ValueError, match="neck"):
        terminals.check(b, "TMS20", b["devices"][-1], {"h": 3})
    with pytest.raises(ValueError, match="height"):
        terminals.check(b, "TMS20", device, {"h": 2.57})
    terminals.check(b, "TMS20", device, {"h": 2.57175})
    for box in ([0.5, 0.52, 0.44], [0.52, 0.52, 0.43]):
        with pytest.raises(ValueError, match="incompatible"):
            terminals.assembly(254, box)
    for bad in (None, [], "TMS20", ["TMS20"] * 2, ["TMS"]):
        b["split"]["terminal_models"] = bad
        with pytest.raises(ValueError, match="terminal models"):
            terminals.models(b)
    b["tms20"] = dict(terminals.TMS, rows=[])
    with pytest.raises(ValueError, match="reference"):
        terminals.models(b)


def test_outside_product_data(b):
    d = b["devices"][0]
    d[5] = 100
    with pytest.raises(ValueError, match="outside catalogue"):
        design.hydraulic(d, 1.72, b, terminal="TMS20")
    with pytest.raises(ValueError, match="manufacturer curve"):
        performance.air(d, 1.72, b, model="TMS20")


def test_rim_clearance_and_wrong_revit_solids():
    spec = terminals.assembly(254)
    assert not spec["plenum_approved"] and spec["plate_gap_mm"] == 3.625
    node = dict(diffuser=spec, size=[0.52, 0.52, 0.44])
    rows = [
        [501.65, 501.65, -251.75, -159.675, 501.65**2 * 92.075, 0],
        [250.825, 250.825, -159.675, -140.625, math.pi * 125.4125**2 * 19.05, 4],
        [496, 496, -140.625, 208, 496**2 * 348.625, 0],
        [18, 274, -137, 137, 18 * 274**2, 0],
    ]
    output = dict(mark="S001", diffuser_solids_mm=rows)
    native.check_diffuser(node, output)
    for i, col, wrong in ((0, 0, 500), (1, 5, 0), (1, 0, 254), (1, 4, 1), (3, 2, -142)):
        before = rows[i][col]
        rows[i][col] = wrong
        with pytest.raises(ValueError, match="Reopened"):
            native.check_diffuser(node, output)
        rows[i][col] = before


@pytest.mark.parametrize("services", [False, True])
def test_reopened_sheet_binds_the_specific_room(tmp_path, services):
    f = tmp_path / "export.dxf"
    doc = ezdxf.new()
    model = doc.modelspace()
    loc = [(400, 520), (400, 342)] if services else [(524, 362), (573, 362)]
    fields = [
        model.add_text(name).set_placement(xy)
        for name, xy in zip(["S001 TMS20", "S002 TMRA"], loc)
    ]
    items = dict(S001=dict(selection="TMS20"), S002=dict(selection="TMRA"))
    level = dict(rooms=[dict(key="Z001"), dict(key="Z002")])
    layout = dict(window=[0, 0], scale=1)
    doc.saveas(f)
    sheet.verify_diffusers(f, layout, level, items, services)
    fields[0].dxf.text = "S001 TMRA"
    doc.saveas(f)
    with pytest.raises(ValueError, match="S001"):
        sheet.verify_diffusers(f, layout, level, items, services)
