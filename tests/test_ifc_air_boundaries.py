"""Reconcile room envelope classification and prevent false external strips."""

from types import SimpleNamespace as Obj
import pytest
import shapely as sh
from bsa.roomair.survey import envelope
from bsa.split_system import ifc_faces, room_scope


def test_stair_returns_require_the_interior_wall():
    p = sh.box(0, 0, 5.8, 4.4)
    r = dict(id="area", p=p, h=2.7)
    neighbours = sh.union_all(
        [p, sh.box(-3, 0, -0.2, 4.4), sh.box(6, 0, 9, 4.4), sh.box(0.2, 4.7, 5.6, 6.7)]
    )
    legacy = envelope(r, neighbours, [])
    assert legacy["facade_m"] == pytest.approx(6.2)
    parts = [
        (sh.box(-0.2, 0, 0, 4.4), False, "left"),
        (sh.box(5.8, 0, 6, 4.4), False, "right"),
        (sh.box(0, 4.4, 5.8, 4.7), False, "corridor"),
        (sh.box(0, -0.3, 5.8, 0), True, "front"),
    ]
    revised = envelope(r, neighbours, [], physical=parts)
    assert revised["facade_m"] == pytest.approx(5.8)
    assert len(revised["edges"]) == 4
    assert revised["net_area_m2"] == legacy["net_area_m2"]
    assert sum(v["length"] for v in revised["edges"] if v["out"]) == pytest.approx(5.8)


def test_two_exposures_on_one_straight_side():
    def wall(left, right):
        return sh.box(left, -0.2, right, 0)

    runs = ifc_faces.edges(
        [4, 0], [0, 0], [(wall(0, 2), True, "a"), (wall(2, 4), False, "b")]
    )
    assert runs == [
        dict(a=[4, 0], b=[2, 0], out=False, glass=0),
        dict(a=[2, 0], b=[0, 0], out=True, glass=0),
    ]
    for division in (1.97, 2.03):
        with pytest.raises(ValueError, match="Gap or overlap"):
            ifc_faces.edges(
                [0, 0],
                [4, 0],
                [(wall(0, 2), True, "a"), (wall(division, 4), False, "b")],
            )
    with pytest.raises(ValueError, match="Incomplete"):
        ifc_faces.edges([0, 0], [4, 0], [(wall(0, 3), True, "a")])


def test_missing_conflicting_or_short_walls():
    room = dict(z=3, h=2.7, id="Z")
    entry = dict(kind="PHYSICAL", wall="w", boundary="INTERNAL")
    walls = dict(w=dict(z=3, h=2.7, kind="WALL", p=sh.box(0, 0, 4, 0.2)))
    assert len(ifc_faces.partitions(room, walls, [entry, entry])) == 1
    for links in (
        [],
        [dict(entry, kind="VIRTUAL")],
        [dict(entry, boundary="NOTDEFINED")],
        [dict(entry, wall="other")],
        [entry, dict(entry, boundary="EXTERNAL")],
    ):
        with pytest.raises(ValueError):
            ifc_faces.partitions(room, walls, links)
    walls["w"]["h"] = 2.6
    with pytest.raises(ValueError, match="height"):
        ifc_faces.partitions(room, walls, [entry])


def test_units_declared_areas_and_report_rows():
    metre = Obj(is_a=lambda t: t == "IfcSIUnit", Name="SQUARE_METRE", Prefix=None)
    milli = Obj(**{**vars(metre), "Prefix": "MILLI"})
    a = Obj(
        is_a=lambda t: t == "IfcQuantityArea",
        Name="NetFloorArea",
        Unit=None,
        AreaValue=24.7544,
        id=lambda: 7,
    )
    qto = Obj(
        is_a=lambda t: t == "IfcElementQuantity", Name="BaseQuantities", Quantities=[a]
    )
    rel = Obj(
        is_a=lambda t: t == "IfcRelDefinesByProperties", RelatingPropertyDefinition=qto
    )
    r = Obj(IsDefinedBy=[rel])
    assert not ifc_faces.quantities(r, None)
    assert not ifc_faces.quantities(r, milli)
    a.Unit = metre
    values = ifc_faces.quantities(r, milli)
    assert values == {"NetFloorArea": [dict(step=7, m2=24.7544)]}
    report = dict(
        counts=dict(selected=1, excluded=0, unresolved=0),
        rooms=dict(
            A=dict(
                status="selected",
                key="Z001",
                quantities=values,
                section_m2=25.52,
                facade_m=5.8,
                glass_m2=6,
                wall_boundaries=[1, 2, 3, 4],
            )
        ),
    )
    body = (
        room_scope.TITLE
        + " "
        + room_scope.inventory_line(report)
        + " Z001 25.5200 - 24.7544 5.800 6.000 4"
    )
    room_scope.verify_report(body, report)
    with pytest.raises(ValueError, match="area basis"):
        room_scope.verify_report(body.replace("24.7544", "25.5200"), report)
