from copy import deepcopy
from hashlib import sha256
import pytest
import shapely as sh
from shapely import affinity
from bsa.split_system import ifc_enclosures, ifc_survey


def partitions():
    def wall(name, a, b, c, d):
        return dict(kind="WALL", floor="L", guid=name, p=sh.box(a, b, c, d))

    rows = [
        wall("N", 0, 5, 12, 5.3),
        wall("S", 0, -0.3, 12, 0),
        wall("W", -0.3, -0.3, 0, 5.3),
        wall("E", 12, -0.3, 12.3, 5.3),
    ]
    rows.append(
        dict(
            kind="WALL",
            guid="M",
            floor="L",
            p=sh.MultiPolygon([sh.box(5.9, 0, 6.1, 2), sh.box(5.9, 3, 6.1, 5)]),
        )
    )
    rows.append(
        dict(
            kind="DOOR",
            guid="D",
            section="void",
            host="M",
            geometry_guid="opening",
            floor="L",
            p=sh.box(5.9, 2, 6.1, 3),
        )
    )
    return rows


def run(rows):
    return ifc_enclosures.enclosures(rows, [], level="L", cut=1.2)


def test_cut_recovers_contacts_without_inventing_an_occupied_room(tmp_path):
    rows = partitions()
    original = deepcopy(rows)
    basic = run(rows[:-1])
    assert len(basic["cells"]) == 1
    solved = run(rows)
    assert rows == original
    assert solved["door_linked"] == 2 and not solved["pending"]
    assert solved["openings"][0]["adjacent"] == ["L-C001", "L-C002"]
    assert solved["openings"][0]["host"] == "M"
    assert all(c["area_m2"] == pytest.approx(29.5) for c in solved["cells"])
    source = dict(
        ifc_sha256="a" * 64, rooms={}, pending=[{}], enclosure_review={"L": solved}
    )
    output = tmp_path / "survey"
    summary = ifc_survey.store(output, source, None, None)
    assert summary["section_cells"] == summary["cells_with_door"] == 2
    assert (
        summary["status"] == "review"
        and summary["model"] is None
        and not summary["construction_approved"]
    )
    assert not (output / "building.json").exists()
    if summary["section_pages"]:
        assert summary["section_pages"] == 1
        assert (
            summary["section_pdf_sha256"]
            == sha256((output / "Enclosures.pdf").read_bytes()).hexdigest()
        )


def test_window_does_not_establish_door_access():
    rows = partitions()
    rows[-1]["kind"] = "WINDOW"
    result = run(rows)
    assert result["door_linked"] == 0 and len(result["cells"]) == 2
    assert all(c["windows"] == ["D"] for c in result["cells"])


@pytest.mark.parametrize(
    "issue", ["wrong wall", "wrong storey", "duplicate", "envelope", "gap", "axis"]
)
def test_never_close_from_a_nearby_product(issue):
    rows = partitions()
    door = rows[-1]
    if issue == "wrong wall":
        door["host"] = "W"
    if issue == "wrong storey":
        door["floor"] = "F"
    if issue == "duplicate":
        rows.append(dict(door, guid="another"))
    if issue == "envelope":
        door["section"] = "body envelope"
    if issue == "gap":
        door["p"] = affinity.translate(door["p"], yoff=0.0001)
    if issue == "axis":
        door["p"] = sh.box(5.9, 2, 6.1, 2.2)
    result = run(rows)
    assert result["pending"]
    assert len(result["cells"]) == 1 and not result["openings"]
    assert result["door_linked"] == 0


def test_rotated_void_and_permuted_rows():
    rows = partitions()
    for row in rows:
        row["p"] = affinity.rotate(row["p"], 32.5, origin=(0, 0))
    result = run(rows)
    assert result == run(rows[::-1])
    assert result["door_linked"] == 2


@pytest.mark.parametrize("angle", [0, 19.134, -51.3, 123.67])
def test_north_transform_follows_wall_and_soffit_overlay(monkeypatch, angle):
    from bsa.split_system import ifc_vertical

    source = run(partitions())
    monkeypatch.setattr(
        ifc_enclosures, "diagnostic", lambda *_: {"L": deepcopy(source)}
    )

    def check_frame(model, sections, levels, rotation):
        assert rotation == 0 and sections["L"] == source
        rows = [
            dict(role="floor", z=0, guid="slab", kind="IfcSlab", p=sh.box(0, 0, 12, 5)),
            # Preserve a real opening, even when the missing strip is narrow.
            dict(
                role="soffit",
                z=2.4,
                guid="roof",
                kind="IfcSlab",
                p=sh.box(0, 0, 11.9999, 5),
            ),
        ]
        for cell in sections["L"]["cells"]:
            cell["vertical"] = ifc_vertical.interval(
                sh.from_wkt(cell["wkt"]), 0, 1.2, 2.7, rows
            )
        return {"bounded": 1}

    monkeypatch.setattr(ifc_vertical, "review", check_frame)
    result, counts = ifc_enclosures.survey(None, None, [], {}, {}, angle)
    assert counts["bounded"] == 1
    a, b = result["L"]["cells"]
    assert a["vertical"]["status"] == "bounded"
    assert b["vertical"]["reasons"] == ["partial soffit face"]
    assert b["vertical"]["soffit"]["uncovered_m2"] == pytest.approx(0.0005)
    assert result["L"]["openings"][0]["adjacent"] == [a["id"], b["id"]]
    assert a["id"] == ("L-P001" if angle else "L-C001")
    for kind in ("cells", "walls", "openings"):
        for old, new in zip(source[kind], result["L"][kind], strict=True):
            before = sh.from_wkt(old["wkt"])
            back = affinity.rotate(sh.from_wkt(new["wkt"]), -angle, origin=(0, 0))
            assert before.symmetric_difference(back).area < 1e-10
            if kind == "cells":
                assert old["walls"] == new["walls"] and old["doors"] == new["doors"]


@pytest.mark.parametrize("angle", [0, -0.0, -16.383333333, 90])
def test_exposure_has_an_explicit_frame_even_when_aligned(angle):
    from bsa.split_system import ifc_exposure

    section = run(partitions())
    before = deepcopy(section)
    ifc_enclosures.orient({"L": section}, angle)
    assert section["output_rotation_deg"] == angle
    assert section["section_frame"] == "IFC world metres before rotation"
    if angle == 0:
        assert section == dict(
            before,
            section_frame="IFC world metres before rotation",
            output_rotation_deg=angle,
        )
    else:
        assert section["openings"][0]["adjacent"] == ["L-P001", "L-P002"]
        for original, moved in zip(before["cells"], section["cells"], strict=True):
            p = affinity.rotate(sh.from_wkt(moved["wkt"]), -angle, origin=(0, 0))
            assert p.hausdorff_distance(sh.from_wkt(original["wkt"])) < 1e-9

    # With no vertical evidence we still owe the user a per-cell review.
    for cell in section["cells"]:
        cell["vertical"] = {}
    ifc_exposure.annotate(None, None, {"L": section}, [], {}, set())
    assert not section["construction_approved"]
    assert all(c["exposure"]["status"] == "review" for c in section["cells"])
    assert all("soffit" in c["exposure"]["reason"] for c in section["cells"])


@pytest.mark.parametrize("angle", [None, False, "0", float("nan"), float("inf")])
def test_absent_or_invalid_orientation_never_means_true_north(angle):
    section = run(partitions())
    before = deepcopy(section)
    with pytest.raises(ValueError, match="rotation"):
        ifc_enclosures.orient({"L": section}, angle)
    assert section == before
