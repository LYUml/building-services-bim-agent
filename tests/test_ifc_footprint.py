"""Survey explicit IFC plan curves independently of mid-height bodies."""

from types import SimpleNamespace as Obj

import numpy as np
import pytest
import shapely as sh

from bsa.split_system import ifc_footprint as fp


def square(x=0, y=0, side=5, z=2):
    # Deliberately not ring order.
    return np.array(
        [[x, y, z], [x + side, y + side, z], [x + side, y, z], [x, y + side, z]],
        dtype=float,
    )


LINKS = np.array([[1, 2], [0, 2], [1, 3], [3, 0]])


def test_footprint_edges_keep_the_shaft():
    p, z = fp.polygon_from_edges(
        np.vstack([square(), square(1, 2, 1)]), np.vstack([LINKS, LINKS + 4])
    )
    assert p.area == 24 and z == 2 and len(p.interiors) == 1
    assert fp.matching(
        p, dict(NetFloorArea=[{"m2": 24.5}], GrossFloorArea=[{"m2": 24}])
    ) == ["GrossFloorArea"]
    assert not fp.matching(p, dict(NetFloorArea=[{"m2": 24}] * 2))


@pytest.mark.parametrize(
    "defect",
    [
        "open",
        "repeat",
        "wrong_index",
        "negative",
        "fraction",
        "separate",
        "sloped",
        "nan",
        "bowtie",
    ],
)
def test_never_invent_a_closed_plan(defect):
    v = square()
    e = LINKS.copy()
    if defect == "open":
        e = e[1:]
    if defect == "repeat":
        e = np.vstack([e, e[0]])
    if defect == "wrong_index":
        e[0, 0] = 20
    if defect == "negative":
        e[0, 0] = -1
    if defect == "fraction":
        e = e.astype(float) + 0.01
    if defect == "separate":
        v = np.vstack([v, square(12, 12)])
        e = np.vstack([e, e + 4])
    if defect == "sloped":
        v[0, 2] = 4
    if defect == "nan":
        v[1, 0] = np.nan
    if defect == "bowtie":
        e = np.array([[0, 1], [1, 2], [2, 3], [3, 0]])
    with pytest.raises(ValueError):
        fp.polygon_from_edges(v, e)


def element(name, i):
    return Obj(is_a=lambda s: s == name, id=lambda: i)


def test_height_preserves_project_and_explicit_si_scale_and_ambiguity():
    space = element("IfcSpace", 1)
    source = element("IfcElementQuantity", 2)
    source.Name = "Qto_SpaceBaseQuantities"
    height = element("IfcQuantityLength", 3)
    height.Name = "Height"
    height.LengthValue = 3050
    height.Unit = None
    source.Quantities = [height]
    link = element("IfcRelDefinesByProperties", 4)
    link.RelatingPropertyDefinition = source
    space.IsDefinedBy = [link]
    row = dict(extent_m=1.2)
    fp.height_evidence(space, 0.001, row)
    assert row["height_difference_m"] == pytest.approx(-1.85)
    height.Unit = element("IfcSIUnit", 5)
    height.Unit.Name = "METRE"
    height.Unit.Prefix = "MILLI"
    explicit = dict(extent_m=1.2)
    fp.height_evidence(space, 1, explicit)
    assert explicit == row
    source.Quantities.append(height)
    ambiguous = dict(extent_m=1.2)
    fp.height_evidence(space, 1, ambiguous)
    assert "height_difference_m" not in ambiguous


def test_storey_requires_one_explicit_chain_through_the_space():
    space = element("IfcSpace", 6)
    floor = element("IfcBuildingStorey", 7)
    link = element("IfcRelAggregates", 8)
    link.GlobalId = "contains"
    link.RelatingObject = floor
    space.Decomposes = [link]
    part = Obj(ContainedInStructure=[Obj(GlobalId="here", RelatingStructure=space)])
    rel = Obj(get_container=lambda obj: space)
    assert fp.room_storey(part, rel) == (floor, ["here", "contains"])
    link.RelatingObject = space
    assert fp.room_storey(part, rel) == (None, None)
    link.RelatingObject = floor
    space.Decomposes.append(link)
    assert fp.room_storey(part, rel) == (None, None)
    part.ContainedInStructure = []
    assert fp.room_storey(part, rel) == (None, None)


def room():
    return Obj(
        id=lambda: 7,
        GlobalId="Room-1",
        LongName="Lobby",
        Representation=Obj(
            Representations=[Obj(RepresentationIdentifier="FootPrint", id=lambda: 2)]
        ),
    )


def test_plan_does_not_overwrite_an_observed_body(monkeypatch):
    src = room()
    readings = {}
    cut = sh.box(0, 0, 1, 0.5)
    monkeypatch.setattr(
        fp.ifc_section, "body", lambda *_: (cut, 2, 3, "body", src.GlobalId)
    )
    monkeypatch.setattr(fp, "space_outline_polygon", lambda *_: (sh.box(0, 0, 4, 5), 2))
    p, *_ = fp.space(src, None, None, {"GrossFloorArea": [{"m2": 20}]}, 90, readings)
    assert p == cut
    record = readings[src.GlobalId]
    assert record["plan_m2"] == 20 and record["symmetric_difference_m2"] == 19.5
    assert sh.from_wkt(record["wkt"]).bounds == (-5, 0, 0, 4)
    assert record["source"] == "body" and record["status"] == "review"
    assert fp.selected_holds({"area_review": readings}, ["A"]) == []
    assert fp.selected_holds({"area_review": readings}, [src.GlobalId]) == [
        src.GlobalId
    ]


def test_failed_cut_retains_only_a_sourced_plan_and_body_bounds(monkeypatch):
    def broken(*args):
        raise ValueError("broken body")

    monkeypatch.setattr(fp.ifc_section, "body", broken)
    monkeypatch.setattr(
        fp.ifc_section,
        "geometry",
        lambda *_: Obj(bounds=np.array([[0, 0, 3], [2, 3, 5]])),
    )
    monkeypatch.setattr(fp, "space_outline_polygon", lambda *_: (sh.box(0, 0, 4, 5), 3))
    src = room()
    reviews = {}
    p, z, h, mode, _ = fp.space(
        src, None, None, {"GrossFloorArea": [{"m2": 20}]}, 0, reviews
    )
    assert (p.area, z, h, mode) == (20, 3, 2, "footprint")
    assert not reviews[src.GlobalId]["confirmed_height"]
    assert reviews[src.GlobalId]["body_error"] == "broken body"
    monkeypatch.setattr(fp, "space_outline_polygon", lambda *_: (sh.box(0, 0, 4, 5), 7))
    with pytest.raises(ValueError, match="elevations"):
        fp.space(src, None, None, {}, 0, reviews)
    assert reviews[src.GlobalId]["plan_m2"] == 20
