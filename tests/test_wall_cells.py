"""Recover only evidence-supported wall and glazing links with no nearest-room guess."""

import math

import pytest
import shapely as sh
from shapely import affinity

from bsa.split_system import wall_cells as wc, ifc_faces, ifc_survey


def fixture():
    rows = []

    def add(label, kind, shape, z=0, h=3):
        rows.append(
            dict(
                id=label,
                guid=label,
                kind=kind,
                category="area"
                if kind == "space"
                else "opening"
                if kind == "WINDOW"
                else "separator",
                wkt=shape.wkt,
                z=z,
                h=h,
                floor="L",
                section="void" if kind == "WINDOW" else "body",
            )
        )

    for tag, x, y, u, v in [
        ("south", 0, -0.3, 10, 0.0),
        ("north", 0, 5, 10, 5.3),
        ("east", 10, -0.3, 10.3, 5.3),
        ("west", -0.3, -0.3, 0, 5.3),
        ("middle", 4.9, 0, 5.1, 5),
    ]:
        add(tag, "WALL", sh.box(x, y, u, v))
    add("a", "space", sh.box(0, 0, 4.9, 5))
    add("b", "space", sh.box(5.1, 0, 10, 5))
    add("glass", "WINDOW", sh.box(6, -0.35, 8, 0.05), 0.9, 1.5)
    rooms = {k: dict(has_boundaries=False) for k in ["a", "b"]}
    return rows, rooms


def evaluate(rows, rooms, *, host="south", external=None):
    active = {v["guid"] for v in rows if v["kind"] == "WALL"}
    return wc.resolve(
        rows,
        rooms,
        {"L": dict(name="Test", z=0)},
        {"glass": host},
        external or {},
        active,
    ).get("L")


@pytest.mark.parametrize("angle", [0, 90, 180])
def test_unambiguous_wall_and_window_assignment(angle):
    rows, rooms = fixture()
    for row in rows:
        row["wkt"] = affinity.rotate(sh.from_wkt(row["wkt"]), angle, origin=(0, 0)).wkt
    result = evaluate(rows, rooms)
    assert result["status"] == "inferred" and result["matched"] == 2
    assert not rooms["a"]["exterior_windows"]
    assert rooms["b"]["exterior_windows"] == ["glass"]
    for item in rooms.values():
        refs = item["wall_boundaries"]
        assert len(refs) == 4 and all(r["relationship"] is None for r in refs)
        assert {r["wall"] for r in refs if r["boundary"] == "INTERNAL"} == {"middle"}
        assert sum(r["contact_m"] for r in refs) == pytest.approx(19.8)
        parts = ifc_faces.partitions(
            dict(id="a", z=0, h=3),
            {v["id"]: dict(v, p=sh.from_wkt(v["wkt"])) for v in rows},
            refs,
        )
        assert len(parts) == 4


def test_partial_export_never_replaces_authoritative_links():
    rows, rooms = fixture()
    rooms["b"].update(
        has_boundaries=True, wall_boundaries=[dict(relationship="declared")]
    )
    status = evaluate(rows, rooms)
    assert status["status"] == "review" and status["unresolved"] == ["a"]
    assert rooms["b"]["wall_boundaries"] == [dict(relationship="declared")]
    assert "wall_boundaries" not in rooms["a"]


def test_privacy_shell_produces_candidates_only(tmp_path):
    rows, rooms = fixture()
    rows = [r for r in rows if r["category"] != "area"]
    result = evaluate(rows, {})
    assert result["status"] == "review" and result["reference_z_m"] == 1.2
    assert len(result["candidates"]) == 2
    assert all("guid" not in c for c in result["candidates"])
    assert sum(c["area_m2"] for c in result["candidates"]) == pytest.approx(49)
    summary = ifc_survey.store(
        tmp_path / "test",
        dict(ifc_sha256="a" * 64, rooms={}, pending=[{}], wall_sections={"L": result}),
        None,
        None,
    )
    assert summary["wall_candidates"] == 2 and summary["model"] is None


@pytest.mark.parametrize(
    "problem",
    [
        "gap",
        "shift",
        "low",
        "void",
        "unhosted",
        "ambiguous",
        "wrong_face",
        "exposure",
        "straddling",
        "tall",
        "overlap",
    ],
)
def test_reject_unproven_sources_without_partial_write(problem):
    rows, rooms = fixture()
    r = {e["id"]: e for e in rows}
    options = {}
    if problem == "gap":
        r["middle"]["wkt"] = sh.box(4.9, 0.001, 5.1, 5).wkt
    elif problem == "shift":
        r["a"]["wkt"] = sh.box(0.001, 0, 4.901, 5).wkt
    elif problem == "low":
        r["middle"]["h"] = 2.9
    elif problem == "void":
        r["glass"]["section"] = "body envelope"
    elif problem == "unhosted":
        options["host"] = None
    elif problem == "ambiguous":
        r["b"]["wkt"] = r["a"]["wkt"]
    elif problem == "wrong_face":
        options["host"] = "north"
    elif problem == "exposure":
        options["external"] = dict(middle=True)
    elif problem == "straddling":
        r["glass"]["wkt"] = sh.box(4, -0.35, 6, 0.05).wkt
    elif problem == "tall":
        r["glass"]["h"] = 2.2
    elif problem == "overlap":
        rows.append(dict(r["middle"], id="extra", guid="extra"))
    result = evaluate(rows, rooms, **options)
    assert result["status"] == "review" and result["reason"]
    assert all("wall_boundaries" not in room for room in rooms.values())


def test_mitred_return_must_be_the_whole_other_side():
    shape = sh.Polygon([(18.3, 15.7), (18.3, 13.7), (18, 14), (18, 16)])
    face = sh.LineString([(18.3, 15.7), (18.3, 13.7)])
    assert wc.opposite(shape, face, sh.box(16, 14, 18, 16), []) == "EXTERNAL"
    with pytest.raises(ValueError, match="Partial"):
        wc.opposite(shape, face, sh.box(16, 14.2, 18, 16), [])


def test_keep_columns_and_exclude_unbounded_exterior():
    rows, rooms = fixture()
    walls = [
        dict(p=sh.from_wkt(r["wkt"]), guid=r["guid"])
        for r in rows
        if r["kind"] == "WALL"
    ]
    walls.append(dict(p=sh.box(1, 1, 2, 2), guid="island"))
    outside, cells = wc.partition(walls)
    assert outside.contains(sh.Point(-1, -1))
    assert sorted(len(p.interiors) for p in cells) == [0, 1]
    assert math.isclose(sum(p.area for p in cells), 48)
    assert not any(p.contains(sh.Point(1.5, 1.5)) for p in cells)
