"""Physical checks for wall voids without fills on the HVAC survey path."""

import ifcopenshell as ifc
import ifcopenshell.geom
import numpy as np
import pytest
import shapely as sh
import trimesh

from bsa.field import spaces
from bsa.plant import bank_space
from bsa.split_system import geometry, ifc_survey, ifc_voids


def cube(dx=1, dy=0.2, dz=2, centre=(0, 0, 1)):
    return trimesh.creation.box(extents=[dx, dy, dz]).apply_translation(centre)


def test_body_intersects_host_and_reference_reuses_existing_cut():
    hole = cube(dy=0.4)
    wall = cube(4)
    split = trimesh.util.concatenate(
        [cube(1.5, centre=(x, 0, 1)) for x in (-1.25, 1.25)]
    )
    evidence = ifc_voids.witness(hole, wall, "Body")
    assert evidence["overlap_m2"] == pytest.approx(0.2)
    assert evidence["plane_m"] == 1
    result = ifc_voids.witness(hole, split, "Reference")
    assert result["jamb_gaps_m"] == pytest.approx([0, 0])
    assert result["overlap_m2"] == 0
    with pytest.raises(ValueError, match="material"):
        ifc_voids.witness(hole, split, "Body")
    with pytest.raises(ValueError, match="conflicts"):
        ifc_voids.witness(hole, wall, "Reference")
    with pytest.raises(ValueError, match="jambs"):
        ifc_voids.witness(cube(0.9), split, "Reference")
    with pytest.raises(ValueError, match="representation"):
        ifc_voids.witness(hole, wall, "Axis")


def test_hollow_wall_offset_head_and_section_away_from_step():
    hole = cube()
    hole.vertices[hole.vertices[:, 2] > 1, 0] += 1
    bounds = ifc_voids.envelope(hole, 90)
    assert sh.from_wkt(bounds["wkt"]).bounds == pytest.approx((-0.1, -0.5, 0.1, 1.5))
    step = trimesh.util.concatenate(
        [cube(2, dz=0.3, centre=(0, 0, z)) for z in (0.15, 1.85)]
    )
    at = ifc_voids.witness(hole, step, "Body")["plane_m"]
    assert 0 < at < 0.3 or 1.7 < at < 2
    for x, z, defect in [(4, 1, "plan"), (0, 4, "height")]:
        with pytest.raises(ValueError, match=defect):
            ifc_voids.witness(cube(centre=(x, 0, z)), step, "Body")
    with pytest.raises(ValueError, match="one closed"):
        ifc_voids.envelope(step, 0)
    hole.update_faces(np.arange(len(hole.faces)) != 0)
    with pytest.raises(ValueError, match="one closed"):
        ifc_voids.envelope(hole, 0)


def test_opening_may_be_split_at_the_host_plane():
    def paired(gap):
        return trimesh.util.concatenate(
            [cube(dy=0.3, centre=(0, sign * (0.15 + gap / 2), 1)) for sign in (-1, 1)]
        )

    bounds = ifc_voids.envelope(paired(0), 0)
    assert sh.from_wkt(bounds["wkt"]).area == pytest.approx(0.6)
    assert ifc_voids.witness(paired(0), cube(4), "Body")["overlap_m2"] == pytest.approx(
        0.2
    )
    for gap in (-0.02, 0.02):
        with pytest.raises(ValueError, match="contiguous"):
            ifc_voids.envelope(paired(gap), 0)


def fixture(schema="IFC4", x=0):
    f = ifc.file(schema=schema)
    new = f.create_entity
    guid = ifc.guid.new

    def at(x):
        return new(
            "IfcAxis2Placement3D", new("IfcCartesianPoint", (float(x), 0.0, 0.0))
        )

    ctx = new("IfcGeometricRepresentationContext", None, "Model", 3, 1e-6, at(0))

    def body(x, width, depth):
        profile = new(
            "IfcRectangleProfileDef",
            ProfileType="AREA",
            Position=new("IfcAxis2Placement2D", new("IfcCartesianPoint", (0.0, 0.0))),
            XDim=width,
            YDim=depth,
        )
        solid = new(
            "IfcExtrudedAreaSolid",
            profile,
            at(x),
            new("IfcDirection", (0.0, 0.0, 1.0)),
            2.0,
        )
        rep = new("IfcShapeRepresentation", ctx, "Body", "SweptSolid", [solid])
        return new("IfcProductDefinitionShape", Representations=[rep])

    wall = new("IfcWall", GlobalId=guid(), Representation=body(0, 4.0, 0.2))
    hole = new("IfcOpeningElement", GlobalId=guid(), Representation=body(x, 1.0, 0.4))
    link = new(
        "IfcRelVoidsElement",
        GlobalId=guid(),
        RelatingBuildingElement=wall,
        RelatedOpeningElement=hole,
    )
    return f, wall, hole, link


def inspect(f, wall):
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    settings.set("disable-opening-subtractions", True)
    rows = [
        dict(
            id="s1",
            guid=wall.GlobalId,
            kind="WALL",
            category="separator",
            floor="F1",
            z=0,
            h=2,
            wkt=sh.box(-0.1, -2, 0.1, 2).wkt,
        )
    ]
    errors = []
    obs = ifc_voids.reserve(
        f,
        settings,
        rows,
        {wall.GlobalId},
        90,
        lambda x, e: errors.append((x.GlobalId, e)),
    )
    return obs, rows, errors


@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4"])
def test_ifc_relation_rotation_and_collision(schema):
    f, wall, hole, link = fixture(schema)
    obs, rows, errors = inspect(f, wall)
    assert not errors
    v = obs[hole.GlobalId]
    assert v["relationship"] == link.GlobalId and v["host"] == wall.GlobalId
    assert v["status"] == "exclude" and v["representation"] == "Body"
    assert not v["construction_approved"]
    obstacle = spaces.parse({"elements": rows})["F1"][1]
    assert obstacle["kind"] in spaces.KEEP_OUT
    assert obstacle["category"] == "separator"
    assert obstacle["p"].bounds == pytest.approx((-0.2, -0.5, 0.2, 0.5))
    assert geometry.geo([obstacle])["openings"].intersects(sh.Point(0, 0))
    net = dict(
        nodes={},
        ducts={
            "d": dict(start=(-1.0, 0.0, 1.0), end=(1.0, 0.0, 1.0), mm=100, role="main")
        },
    )
    air = dict(clearance_m=0.02, opening_margin_m=0.04, free_m=0.5)
    with pytest.raises(ValueError, match="obstruction d / " + obstacle["id"]):
        bank_space.penetrations(net, [dict(id="A", z=0, h=2)], [obstacle], air)
    # A fill has its own survey path. It cannot be counted again as a void.
    door = f.create_entity("IfcDoor", GlobalId=ifc.guid.new())
    f.create_entity(
        "IfcRelFillsElement",
        GlobalId=ifc.guid.new(),
        RelatingOpeningElement=hole,
        RelatedBuildingElement=door,
    )
    assert not inspect(f, wall)[0]


def test_optional_box_is_never_used_as_a_second_opening():
    f, wall, hole, _ = fixture()
    body = hole.Representation.Representations[0]
    corner = f.create_entity("IfcCartesianPoint", (10.0, 20.0, 30.0))
    box = f.create_entity("IfcBoundingBox", corner, 1.0, 1.0, 2.0)
    aux = f.create_entity(
        "IfcShapeRepresentation", body.ContextOfItems, "Box", "BoundingBox", [box]
    )
    hole.Representation.Representations = [aux, body]
    obs, _, errors = inspect(f, wall)
    assert not errors and obs[hole.GlobalId]["representation_step"] == body.id()
    for reps in ([aux], [body, body]):
        hole.Representation.Representations = reps
        assert "single Body or Reference" in inspect(f, wall)[2][0][1]


def test_missing_host_contact_is_preserved_without_a_fake_obstacle():
    f, wall, hole, link = fixture(x=8)
    obs, rows, errors = inspect(f, wall)
    assert len(rows) == 1 and len(errors) == 1
    rec = obs[hole.GlobalId]
    assert rec["status"] == "hold" and rec["host"] == wall.GlobalId
    assert errors[0] == (hole.GlobalId, rec["reason"])
    assert "plan overlap" in rec["reason"] and "wkt" in rec
    assert rec["host_review"]["gap_m"] == 0
    assert not rec["host_review"]["section_contacts"]


def test_misplaced_body_retains_its_host_and_only_positive_section_contacts():
    f, wall, hole, link = fixture()
    solid = hole.Representation.Representations[0].Items[0]
    solid.Position.Location.Coordinates = (0.0, 0.0, 3.0)
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    settings.set("disable-opening-subtractions", True)
    rows = []
    for z, offset in [(0, 0), (3, 0), (3, 0.3), (3, 4)]:
        obj = wall
        if z:
            location = f.create_entity("IfcCartesianPoint", (0.0, float(offset), 3.0))
            placement = f.create_entity("IfcAxis2Placement3D", location)
            obj = f.create_entity(
                "IfcWall",
                GlobalId=ifc.guid.new(),
                Representation=wall.Representation,
                ObjectPlacement=f.create_entity("IfcLocalPlacement", None, placement),
            )
        rows.append(
            dict(
                guid=obj.GlobalId,
                kind="WALL",
                floor="upper" if z else "lower",
                z=z,
                h=2,
                wkt=sh.box(-offset - 0.1, -2, -offset + 0.1, 2).wkt,
            )
        )
    errors = []
    records = ifc_voids.reserve(
        f,
        settings,
        rows,
        {r["guid"] for r in rows},
        90,
        lambda obj, e: errors.append((obj.id(), e)),
    )
    record = records[hole.GlobalId]
    assert len(rows) == 4 and errors == [(hole.id(), record["reason"])]
    assert record["status"] == "hold" and "id" not in record
    assert record["host"] == wall.GlobalId and record["relationship"] == link.GlobalId
    assert hole.VoidsElements[0].RelatingBuildingElement == wall
    info = record["host_review"]
    assert info["declared_range_m"] == [0, 2] and info["body_range_m"] == [3, 5]
    assert info["gap_m"] == 1
    (hit,) = info["section_contacts"]
    assert hit["floor"] == "upper" and hit["wall"] == rows[1]["guid"]
    assert hit["overlap_m2"] == pytest.approx(0.2) and hit["plane_m"] == 4
    (obstacle,) = ifc_voids.held_bodies(dict(void_review=records))
    assert obstacle["z"] == 3 and obstacle["h"] == 2
    assert obstacle["p"].bounds == pytest.approx((-0.2, -0.5, 0.2, 0.5))


@pytest.mark.parametrize("angle", [0, 37, 90, 156])
def test_limit_shared_wall_to_actual_room_frontage(angle):
    from shapely import affinity

    def turn(p):
        return affinity.rotate(p, angle, origin=(0, 0))

    wall = turn(sh.box(-4.0, -0.2, 4.0, 0.2))
    hole = turn(sh.box(-1.0, -0.1, 0.0, 0.1))
    for x, expected in [(-1.0, True), (0.0005, True), (0.3, False)]:
        room = turn(sh.box(x, 0.2, x + 1.0, 4.0))
        assert bool(ifc_voids.at_frontage(room, wall, hole)) is expected
    # No positive incidence evidence on the declared host remains a hold.
    assert ifc_voids.at_frontage(turn(sh.box(2.0, 1.0, 4.0, 3.0)), wall, hole)


def test_scope_stops_for_the_affected_room_only():
    f, wall, hole, _ = fixture()
    obs, rows, _ = inspect(f, wall)
    rooms = {}
    for key, z, x, links in [
        ("remote", 0, 5, []),
        ("touch", 0, 0.2, []),
        ("host", 0, 3, [{"wall": wall.GlobalId}]),
        ("above", 3, 0, []),
    ]:
        rooms[key] = dict(wall_boundaries=links)
        rows.append(
            dict(category="area", guid=key, z=z, h=2, wkt=sh.box(x, 0, x + 2, 2).wkt)
        )
    ifc_voids.flag_rooms(obs, rows, rooms)
    data = dict(pending=[], elements=rows, rooms=rooms, void_review=obs)
    assert set(ifc_voids.affected(data, rooms)) == {"host", "touch"}
    ifc_voids.check_rooms(data, {"remote", "above"})
    brief = {"ifc": {"rooms": {"host": "OFFICE"}}, "kinds": ["OFFICE"]}
    assert ifc_survey.schedule(data, brief) == (None, None)
    with pytest.raises(ValueError, match="unfilled wall void"):
        ifc_survey.architecture(data, brief, brief["ifc"]["rooms"])
