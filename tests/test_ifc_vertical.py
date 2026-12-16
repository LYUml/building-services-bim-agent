"""Check face coverage, obstructions and missing evidence for unlabelled IFC cells."""

from pathlib import Path

import pytest
import shapely as sh
from shapely import affinity
import trimesh

from bsa.split_system import ifc_vertical as vertical


def solid(bounds, z, height, tag, role="IfcSlab", rotation=0):
    x, y, X, Y = bounds
    mesh = trimesh.creation.box(extents=[X - x, Y - y, height])
    mesh.apply_translation([(x + X) / 2, (y + Y) / 2, z + height / 2])
    return list(vertical.surfaces(mesh, tag, role, rotation))


@pytest.fixture
def slabs():
    return [
        *solid((0, 0, 12, 6), -0.2, 0.2, "S"),
        *solid((0, 0, 5, 6), 2.6, 0.2, "A"),
        *solid((5, 0, 12, 6), 2.6, 0.2, "B"),
    ]


def section(rows):
    return vertical.interval(sh.box(1, 1, 10, 5), 0, 1.2, 2.8, rows)


def test_room_straddling_two_soffits(slabs):
    row = section(slabs)
    assert row["status"] == "bounded" and row["height_m"] == pytest.approx(2.6)
    assert row["soffit"]["sources"] == [
        dict(guid="A", kind="IfcSlab", area_m2=16),
        dict(guid="B", kind="IfcSlab", area_m2=20),
    ]
    assert row["floor"]["complete"] and not row["reasons"]


def test_shaft_hole_and_lower_slab_cannot_complete_floor(slabs):
    for r in slabs:
        if r["guid"] == "S":
            r["p"] = r["p"].difference(sh.box(3, 3, 3.2, 3.5))
    row = section(slabs + solid((0, 0, 12, 6), -3, 0.3, "Lower"))
    assert row["floor"]["uncovered_m2"] == pytest.approx(0.1)
    assert row["reasons"] == ["partial floor face"]
    assert "height_m" not in row


def test_partial_lower_ceiling_stays_unresolved(slabs):
    row = section(slabs + solid((4, 0, 10, 5), 2.4, 0.1, "C", "CEILING"))
    assert row["soffit"]["uncovered_m2"] == pytest.approx(12)
    assert row["reasons"] == ["partial soffit face"]
    assert "height_m" not in row


def test_ceiling_and_finish_faces_limit_height(slabs):
    row = section(
        slabs
        + solid((0, 0, 12, 6), 2.4, 0.1, "C", "CEILING")
        + solid((0, 0, 12, 6), 0, 0.04, "F", "FLOORING")
    )
    assert row["height_m"] == pytest.approx(2.36)
    assert row["floor"]["sources"][0]["guid"] == "F"
    assert row["soffit"]["sources"][0]["guid"] == "C"


def test_no_datum_no_overshooting_to_other_floor(slabs):
    for base in (None, 1.3, float("nan")):
        assert (
            vertical.interval(sh.box(1, 1, 2, 2), base, 1.2, 2.8, slabs)["status"]
            == "review"
        )
    assert vertical.interval(sh.box(1, 1, 2, 2), 0, 1.2, 2.5, slabs)["reasons"] == [
        "no soffit face"
    ]
    assert section([])["reasons"] == ["no floor face", "no soffit face"]


def test_oblique_faces_and_intruding_beam():
    room = affinity.rotate(sh.box(1, 1, 10, 5), 32, origin=(0, 0))
    rows = solid((0, 0, 12, 6), -0.2, 0.2, "S", rotation=32) + solid(
        (0, 0, 12, 6), 2.6, 0.2, "A", rotation=32
    )
    assert vertical.interval(room, 0, 1.2, 2.8, rows)["height_m"] == pytest.approx(2.6)
    rows.extend(solid((6, 0, 6.3, 6), 2.32, 0.28, "B", "IfcBeam", rotation=32))
    row = vertical.interval(room, 0, 1.2, 2.8, rows)
    assert "height_m" not in row and row["possible_intrusions"][0]["guid"] == "B"
    assert row["possible_intrusions"][0]["area_m2"] == pytest.approx(1.2, abs=1e-5)


def test_mixed_contact_area_and_edge_do_not_break_overlay(slabs):
    a = next(r for r in slabs if r.get("guid") == "A" and r["role"] == "soffit")
    a["p"] = sh.union_all([a["p"], sh.box(7, 5, 8, 6)])
    assert section(slabs)["status"] == "bounded"


def test_inverted_mesh_only_supplies_conservative_obstacle():
    mesh = trimesh.creation.box()
    mesh.invert()
    rows = vertical.surfaces(mesh, "inv", "IfcSlab", 0)
    assert next(rows)["role"] == "body"
    with pytest.raises(ValueError, match="inverted"):
        next(rows)


def mesh_sheet(z=2.25):
    return trimesh.Trimesh(
        vertices=[(0, 0, z), (12, 0, z), (12, 6, z), (0, 6, z)],
        faces=[(0, 1, 2), (2, 3, 0)],
        process=False,
    )


@pytest.mark.parametrize("angle", [0, 23])
def test_ceiling_surface_requires_both_slab_faces_and_protects_clearance(angle):
    room = affinity.rotate(sh.box(1, 1, 10, 5), angle, origin=(0, 0))
    base = solid((0, 0, 12, 6), -0.2, 0.2, "floor", rotation=angle)
    top = solid((0, 0, 12, 6), 2.6, 0.2, "soffit", rotation=angle)
    plane = vertical.ceiling_plane(mesh_sheet(), "T", angle)
    beam = solid((2, 0, 3, 6), 2.4, 0.2, "beam", "IfcBeam", angle)
    trial = vertical.interval(room, 0, 1.2, 2.8, base + top + beam + [plane])
    assert trial["status"] == "limited" and trial["height_m"] == pytest.approx(2.6)
    assert trial["below_ceiling_m"] == pytest.approx(2.25)
    assert trial["overhead_bodies"][0]["guid"] == "beam"
    assert trial["ceiling_limit"]["sources"][0]["guid"] == "T"
    low = solid((2, 0, 3, 6), 2.24, 0.2, "B", "IfcBeam", angle)
    for rows in [base, top, base + top + low]:
        assert (
            vertical.interval(room, 0, 1.2, 2.8, rows + [plane])["status"] == "review"
        )


@pytest.mark.parametrize("fault", ["seam", "overlap", "hole", "lower", "datum", "cut"])
def test_bad_or_partial_surface_keeps_hold(slabs, fault):
    one = vertical.ceiling_plane(mesh_sheet(), "A1", 0)
    rows = [one]
    if fault == "seam":
        one["p"] = sh.box(0, 0, 5, 6)
        rows.append(dict(one, guid="A2", p=sh.box(5.0001, 0, 12, 6)))
    if fault == "overlap":
        rows.append(dict(one, guid="A2", p=sh.box(5, 0, 12, 6)))
    if fault == "hole":
        one["p"] = one["p"].difference(sh.box(3, 3, 3.01, 3.02))
    if fault == "lower":
        rows.append(dict(one, guid="A2", z=2, p=sh.box(5, 0, 12, 6)))
    if fault == "datum":
        one["z"] = 2.599
    if fault == "cut":
        one["z"] = 1.2
    assert section(slabs + rows)["status"] == "review"


def test_ceiling_surface_shape_must_be_flat_and_unique():
    t = mesh_sheet()
    with pytest.raises(ValueError, match="overlapping"):
        vertical.ceiling_plane(trimesh.util.concatenate([t, t]), "T", 0)
    t.vertices[2, 2] += 0.001
    with pytest.raises(ValueError, match="horizontal"):
        vertical.ceiling_plane(t, "T", 0)
    t = mesh_sheet()
    t.invert()
    assert vertical.ceiling_plane(t, "T", 0)["z"] == 2.25


def test_read_only_ceiling_replay_recovers_slab_and_cover_from_native_loops(
    monkeypatch,
):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    from check_ceiling_surfaces import inspect_room

    shape = sh.box(1, 1, 10, 5)
    ring = list(affinity.rotate(shape, 37, origin=(0, 0)).exterior.coords)
    entry = dict(level_m=0, loops=[[[a, b] for a, b in zip(ring, ring[1:])]])
    upper = {2.6: [shape]}
    floor = {0: [shape]}
    ceiling = [(2.3, "T", shape)]
    raw = inspect_room(entry, ceiling, floor, upper, 37)
    assert raw["depth_m"] == pytest.approx(0.3)
    assert raw["surfaces"] == ["T"]
    assert inspect_room(entry, [(3.4, "Other", shape)], floor, upper, 37) is None
    for broken in [[], [sh.box(1, 1, 6, 5)]]:
        with pytest.raises(ValueError, match="soffit"):
            inspect_room(entry, ceiling, floor, {2.6: broken}, 37)
        with pytest.raises(ValueError, match="floor"):
            inspect_room(entry, ceiling, {0: broken}, upper, 37)
    with pytest.raises(ValueError, match="ceiling"):
        inspect_room(
            entry, ceiling + [(2.2, "Lower", sh.box(2, 2, 3, 3))], floor, upper, 37
        )
