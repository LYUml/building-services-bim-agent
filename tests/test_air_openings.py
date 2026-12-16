"""Rotated service wall openings use the original world placement."""

from copy import deepcopy
import math

import pytest
import shapely as sh
from shapely.affinity import rotate

from bsa.plant import (
    bank_space,
    routed_context as context,
    routed_penetrations as details,
    routed_sheets as sheets,
)
from bsa import drawing_document


def crossing(angle):
    def turn(x, y):
        a, b = rotate(sh.Point(x, y), angle, origin=(0, 0)).coords[0]
        return [a, b, 2.3]

    wall = dict(
        p=rotate(sh.box(4, 1, 4.2, 9), angle, origin=(0, 0)),
        id="s22",
        guid="xyz",
        z=0,
        h=3,
    )
    line = dict(start=turn(2, 6), end=turn(7, 6), mm=160)
    return wall, line, dict(opening_head_m=0.05, opening_margin_m=0.04)


@pytest.mark.parametrize("angle", [0, 90, 180, 270, -14.73, 34.19, 95, 112, 187, 317])
@pytest.mark.parametrize("reverse", [False, True])
def test_rotated_square_preserves_jamb_and_centre(angle, reverse):
    wall, line, policy = crossing(angle)
    if reverse:
        line["start"], line["end"] = line["end"], line["start"]
    before = deepcopy(line)
    cut = context.cut("A", line, wall, policy)
    assert line == before and cut["approval"] == "required"
    target = rotate(sh.box(4, 5.88, 4.2, 6.12), angle, origin=(0, 0))
    assert bank_space.cut_outline(cut).symmetric_difference(target).area < 1e-9
    assert bank_space.cut_outline(cut, 0.002).area == pytest.approx(0.236 * 0.2)
    assert cut["centre_m"] == pytest.approx([*target.centroid.coords[0], 2.3])
    assert cut["depth_m"] == pytest.approx(0.2)
    if angle % 90:
        assert "axis" not in cut and math.hypot(*cut["along"]) == pytest.approx(1)


@pytest.mark.parametrize(
    "fault", ["angle", "vertical", "slope", "inside", "jamb", "head", "sill", "notch"]
)
def test_only_full_depth_normal_crossings(fault):
    wall, line, policy = crossing(37)
    if fault == "angle":
        wall["p"] = rotate(wall["p"], 0.1)
    if fault == "slope":
        line["end"][2] += 0.001
    if fault == "vertical":
        line["end"] = [*line["start"][:2], 8]
    if fault == "inside":
        line["start"] = [*wall["p"].centroid.coords[0], 2.3]
    if fault == "jamb":
        wall["p"] = rotate(sh.box(4, 1, 4.2, 6.125), 37, origin=(0, 0))
    if fault == "notch":
        wall["p"] -= rotate(sh.box(3.99, 5.97, 4.10, 6.03), 37, origin=(0, 0))
    if fault == "head":
        wall["h"] = 2.46
    if fault == "sill":
        wall["z"] = 2.175
    with pytest.raises(ValueError):
        context.cut("branch", line, wall, policy)


def test_register_groups_repeated_sizes_and_preserves_all_probes():
    wall, line, policy = crossing(21.3)
    plan = dict(ifc_sha256="a" * 64, ducts={}, levels=[dict(air_openings=[])])
    for i, size in enumerate([125] * 29 + [160, 180, 200, 250]):
        tag = f"DX{i:03d}"
        plan["ducts"][tag] = dict(line, mm=size)
        cut = context.cut(tag, plan["ducts"][tag], wall, policy)
        plan["levels"][0]["air_openings"].append(dict(cut, probe=tag + "@s22"))
    pages = list(details.groups(plan))
    assert [len(g) for g in pages] == [1, 3, 2]
    assert [sum(len(v) for _, v in g) for g in pages] == [26, 5, 2]
    assert sorted(v["duct"] for g in pages for _, rows in g for _, v in rows) == sorted(
        plan["ducts"]
    )
    drawings = dict(details.drawings(plan, sheets.cover(plan)))
    assert list(drawings) == ["M-401", "M-402", "M-403"]
    for (_, doc), g in zip(drawings.items(), pages, strict=True):
        drawing_document.validate(doc)
        assert sum(e["kind"] == "dimension" for e in doc["entities"]) == 3 * len(g)
