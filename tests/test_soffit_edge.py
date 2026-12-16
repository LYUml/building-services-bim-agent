"""Unverified soffits never count as closed rooms or disappear in air coordination."""

from copy import deepcopy

import pytest
import shapely as sh
from shapely import affinity

from test_ifc_vertical import solid
from bsa.split_system import ifc_vertical, ifc_soffit
from bsa.plant import soffit_edge


def job(angle=0, additional=()):
    area = sh.box(0, 0, 4, 3)
    rows = solid((0, 0, 4, 3), -0.2, 0.2, "Floor") + solid(
        (0, 0, 4, 2.999), 2.6, 0.2, "Upper"
    )
    result = ifc_vertical.interval(area, 0, 1, 2.8, rows + list(additional))
    return (
        dict(vertical_review=dict(pending=[])),
        result,
        dict(output_rotation_deg=angle),
        affinity.rotate(area, angle, origin=(0, 0)),
    )


@pytest.mark.parametrize("angle", [0, 27.5, -94])
def test_area_remains_under_review_and_strip_is_extra(angle):
    args = job(angle)
    info = args[1]
    assert not info["soffit"]["complete"] and "height_m" not in info
    before = deepcopy(info)
    row = ifc_soffit.reserve(*args, 0.02)
    assert info == before and info["status"] == row["status"] == "review"
    assert row["width_m"] == pytest.approx(0.001)
    assert row["gap_m2"] == pytest.approx(0.004)
    assert sh.from_wkt(row["wkt"]).area == pytest.approx(0.021 * 4)
    assert args[-1].area == pytest.approx(12)


@pytest.mark.parametrize("obstacle", ["beam", "upper_step", "two_faces", "sheet"])
def test_unidentified_overhead_is_not_reservable(obstacle):
    extra = {
        "beam": solid((1, 1, 1.5, 1.5), 2.5, 0.4, "B", "IfcBeam"),
        "upper_step": solid((0, 2.999, 4, 3), 2.7, 0.1, "Raised"),
        "two_faces": solid((3, 2, 4, 3), 2.6, 0.1, "Duplicate"),
        "sheet": [
            dict(role="limit", kind="CEILING", guid="C", z=2.5, p=sh.box(0, 0, 4, 3))
        ],
    }[obstacle]
    data, row, section, p = job(additional=extra)
    assert "soffit_edge" not in row
    with pytest.raises(ValueError):
        ifc_soffit.reserve(data, row, section, p, 0.02)


@pytest.mark.parametrize(
    "fault", ["hole", "trapezoid", "multiple", "short_contact", "point"]
)
def test_holes_and_complex_edges_are_not_a_strip(fault):
    room = sh.box(0, 0, 8, 4)
    missing = {
        "hole": sh.box(3, 3.99, 4, 3.995),
        "trapezoid": sh.Polygon([(0, 4), (8, 4), (8, 3.99), (0, 3.98)]),
        "multiple": sh.union_all([sh.box(1, 3.99, 3, 4), sh.box(6, 3.99, 7, 4)]),
        "short_contact": sh.box(0, 1, 0.2, 1.005),
        "point": sh.Polygon([(0, 4), (1, 3.999), (1, 3.998)]),
    }[fault]
    assert ifc_soffit.trace(room, [(dict(p=room - missing, z=3), None)], 3) is None


@pytest.mark.parametrize(
    "fault", ["too_wide", "no_floor", "pending", "wrong_area", "other_issue"]
)
def test_reservation_requires_independent_floor_and_clearance(fault):
    data, row, section, p = job()
    gap = 0.02
    if fault == "too_wide":
        gap = 0.0005
    if fault == "no_floor":
        row["floor"]["complete"] = False
    if fault == "pending":
        data["vertical_review"]["pending"].append({"kind": "IfcSlab"})
    if fault == "wrong_area":
        row["soffit"]["uncovered_m2"] += 0.01
    if fault == "other_issue":
        row["reasons"].append("check")
    with pytest.raises(ValueError):
        ifc_soffit.reserve(data, row, section, p, gap)


@pytest.mark.parametrize(
    "fault",
    ["none", "low", "high", "duct", "family", "access", "size", "missing", "repeat"],
)
def test_native_solid_and_clearance(fault):
    edge = ifc_soffit.reserve(*job(), 0.02)
    edge["mark"] = "AT Floor 1 SE-Q"
    poly = sh.from_wkt(edge["wkt"])
    plan = dict(soffit_edges={"Q": edge})

    def loop(p, z):
        return [[x, y, z] for x, y in list(p.exterior.coords)[:-1]]

    block = dict(
        mark=edge["mark"],
        name=edge["mark"],
        id=123,
        volume_m3=poly.area * 2.6,
        lower=loop(poly, 0),
        upper=loop(poly, 2.6),
    )
    obs = dict(soffit_edges=[block], access_zones=[])
    items = {
        "D": dict(
            native_class="Duct", diameter_mm=200, axis_m=[[1, 1, 2.3], [1.7, 1, 2.3]]
        )
    }
    if fault == "none":
        assert soffit_edge.verify(plan, obs, items)["Q"]["distance_m"] == pytest.approx(
            1.899
        )
        return
    if fault == "low":
        block["lower"][0][2] = 0.01
    if fault == "high":
        block["upper"][1][0] += 0.001
    if fault == "size":
        block["volume_m3"] += 0.0001
    if fault == "missing":
        obs["soffit_edges"].clear()
    if fault == "repeat":
        obs["soffit_edges"].append(block)
    if fault == "access":
        obs["access_zones"].append(dict(block, mark="Access"))
    if fault == "duct":
        items["D"]["axis_m"] = [[1, 2.88, 2.3], [2, 2.88, 2.3]]
    if fault == "family":
        items["T"] = dict(
            native_class="FamilyInstance",
            service_body=dict(vertices_m=block["lower"] + block["upper"]),
        )
    with pytest.raises(ValueError):
        soffit_edge.verify(plan, obs, items)
