"""IFC heat transfer evidence must not grant physical connections."""

from types import SimpleNamespace as Item

import numpy as np
import pytest
import shapely as sh

from bsa.split_system import ifc_connections as connections, ifc_apertures as openings
from bsa.roomair import survey


def element(name, **fields):
    return Item(is_a=lambda kind: kind == name, **fields)


def test_world_transform_and_units():
    wire = element(
        "IfcPolyline", Points=[Item(Coordinates=p) for p in ((100, 0), (1100, 0))]
    )
    direction = Item(DirectionRatios=(0.0, 0.0, -2.0))
    face = element(
        "IfcSurfaceOfLinearExtrusion",
        SweptCurve=element("IfcArbitraryOpenProfileDef", Curve=wire),
        ExtrudedDirection=direction,
        Depth=3000,
        Position=None,
        id=lambda: 1,
    )
    c = Item(
        GlobalId="r",
        RelatedBuildingElement=None,
        InternalOrExternalBoundary="INTERNAL",
        PhysicalOrVirtualBoundary="VIRTUAL",
        ConnectionGeometry=Item(SurfaceOnRelatingElement=face),
    )
    matrix = np.eye(4)
    matrix[:3, 3] = [1000, 2000, 6000]
    v = connections.surface(c, matrix, 0.001, 90)
    assert v["low_m"] == 3 and v["high_m"] == 6
    np.testing.assert_allclose(
        sh.get_coordinates(sh.from_wkt(v["wkt"])), [[-2, 1.1], [-2, 2.1]]
    )
    direction.DirectionRatios = (0.1, 0.0, 1.0)
    with pytest.raises(ValueError, match="vertical"):
        connections.surface(c, matrix, 0.001, 90)
    c.InternalOrExternalBoundary = "EXTERNAL"
    with pytest.raises(ValueError, match="Unsupported"):
        connections.surface(c, matrix, 0.001, 0)


def perimeter():
    room = dict(p=sh.box(0, 0, 5, 4), id="test", z=1, h=2.6)
    boxes = {
        "L": (-0.1, 0, 0, 4),
        "F": (0, -0.2, 4.9, 0),
        "R": (5, 0, 5.1, 4),
        "J": (4.9, -0.2, 5, 0),
    }
    walls = {k: dict(p=sh.box(*v), z=1, h=2.6, kind="WALL") for k, v in boxes.items()}
    links = []
    lines = []
    for tag, span in [
        ("L", [(0, 0), (0, 4)]),
        ("F", [(0, 0), (5, 0)]),
        ("R", [(5, 0), (5, 4)]),
        (None, [(0, 4), (5, 4)]),
    ]:
        row = dict(
            wall=tag,
            boundary="EXTERNAL" if tag == "F" else "INTERNAL",
            kind="PHYSICAL" if tag else "VIRTUAL",
            relationship="S-" + str(tag),
        )
        if tag:
            links.append(row)
        lines.append(dict(row, wkt=sh.LineString(span).wkt, low_m=1, high_m=3.6))
    return room, walls, links, lines


def test_full_height_junction_and_unbacked_virtual_contact():
    room, walls, links, lines = perimeter()
    parts, proof = connections.verify(room, walls, links, lines)
    assert proof["wall_returns"] == ["J"] and proof["virtual_internal_m"] == 5
    assert survey.envelope(room, None, [], physical=parts)["facade_m"] == 5
    data = dict(rooms={"a": {"connection_review": dict(proof, status="covered")}})
    with pytest.raises(ValueError, match="adiabatic_virtual"):
        connections.adopt(data, {"a": "OFFICE"}, {})
    selected = connections.adopt(
        data,
        ["a"],
        dict(adiabatic_virtual={"a": "Open side to a common conditioned lobby"}),
    )
    assert selected["a"]["adiabatic_assumption"]
    assert "adiabatic_assumption" not in data["rooms"]["a"]["connection_review"]


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "open",
        "duplicate",
        "height",
        "shift",
        "moved",
        "swapped",
        "exterior",
        "short",
    ],
)
def test_connection_evidence_failures(change):
    room, walls, links, lines = perimeter()
    if change == "missing":
        del walls["J"]
    if change == "open":
        lines.pop()
    if change == "duplicate":
        lines.append(lines[-1])
    if change == "height":
        lines[0]["high_m"] = 3.2
    if change == "shift":
        lines[-1]["wkt"] = "LINESTRING (0 3.8,5 3.8)"
    if change == "moved":
        walls["F"]["p"] = sh.box(6, -0.2, 9, 0)
    if change == "swapped":
        lines[0]["wall"], lines[2]["wall"] = "R", "L"
    if change == "exterior":
        lines[3]["boundary"] = "EXTERNAL"
    if change == "short":
        walls["R"]["h"] = 1.8
    with pytest.raises(ValueError):
        connections.verify(room, walls, links, lines)


def test_shading_must_be_disjoint_from_all_selected_heights():
    row = dict(floor="U", parts={"part": dict(low_m=3.3, high_m=5.5)})
    data = dict(
        shading_assemblies={"shade": row},
        rooms={
            "ground": dict(floor="G", z=0, height_m=2.6),
            "upper": dict(floor="U", z=3.3, height_m=2.6),
            "tall": dict(floor="G", z=0, height_m=6.0),
        },
    )
    assert connections.adopt(data, ["ground"], {}) == {}
    for bad in ("upper", "tall"):
        with pytest.raises(ValueError, match="shading"):
            connections.adopt(data, ["ground", bad], {})
    assert connections.curtain(Item(Representation=object()), None, 0) is None
    assert (
        connections.curtain(Item(Representation=None, ProvidesBoundaries=[1]), None, 0)
        is None
    )


def glazing():
    def row(guid, kind, p, h=2):
        return dict(
            floor="F",
            kind=kind,
            guid=guid,
            id=guid,
            wkt=p.wkt,
            z=0,
            h=h,
            section="void",
        )

    rows = [
        row("west", "ROOM", sh.box(0, 0, 4, 3)),
        row("east", "ROOM", sh.box(4.2, 0, 9, 3)),
        row("window", "WINDOW", sh.box(2, -0.2, 3, 0)),
        row("exit", "DOOR", sh.box(5, -0.2, 8, 0)),
    ]
    rooms = {
        x: dict(floor="F", z=0, height_m=2.6, exterior_windows=["window"])
        for x in ("west", "east")
    }
    rooms["east"]["exterior_doors"] = ["exit"]
    data = dict(rooms=rooms, elements=rows)
    data["opening_contacts"] = openings.incidence(data)
    policy = dict(
        single_contact=True,
        basis="assumption",
        source="Study only",
        door_fractions={"exit": 0.8},
    )
    return data, dict(thermal_openings=policy)


def test_single_window_contact_and_partly_glazed_exterior_door():
    data, cfg = glazing()
    thermal = openings.allocation(data, ["west", "east"], cfg)
    assert thermal["window"]["owner"] == "west"
    assert thermal["exit"]["modelled_glass_m2"] == pytest.approx(4.8)
    model = dict(
        ifc_rooms={key: dict(guid=key) for key in data["rooms"]},
        thermal_openings=thermal,
    )
    windows = openings.apply(model, {"id": "east"}, [dict(id="window")])
    assert len(windows) == 1 and windows[0]["id"] == "exit"
    assert data["elements"][-1]["kind"] == "DOOR"
    assert data["rooms"]["east"]["exterior_windows"] == ["window"]
    opened = dict(a=(4.2, 0), b=(9, 0), length=4.8)
    openings.check_face(windows[0], opened, 5.2)
    with pytest.raises(ValueError, match="exterior face"):
        openings.check_face(windows[0], dict(opened, a=(9, 0), b=(4.2, 0)), 5.2)
    with pytest.raises(ValueError, match="exterior face"):
        openings.check_face(windows[0], opened, 4.7)


def test_contact_in_two_spaces_stays_undetermined():
    data, cfg = glazing()
    data["elements"][2]["wkt"] = sh.box(3, -0.2, 5, 0).wkt
    data["opening_contacts"] = openings.incidence(data)
    assert data["opening_contacts"]["window"]["status"] == "review"
    with pytest.raises(ValueError, match="Unresolved"):
        openings.allocation(data, ["west", "east"], cfg)


@pytest.mark.parametrize("fraction", [False, 0, -1, 1.2, float("nan"), "all"])
def test_glazed_fraction_has_physical_bounds(fraction):
    data, cfg = glazing()
    cfg["thermal_openings"]["door_fractions"]["exit"] = fraction
    with pytest.raises(ValueError, match="glazed share"):
        openings.allocation(data, ["east"], cfg)
