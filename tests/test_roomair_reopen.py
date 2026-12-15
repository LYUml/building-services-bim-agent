"""Regression controls for native orientation, thermal caps and architectural leaders."""

from copy import deepcopy
import math
import ezdxf
import pytest
import shapely as sh
from bsa.roomair import annual, energy, frame
from bsa.split_system import labels


def office():
    ring = [[0, 0], [5, 0.01], [5, 3], [0, 3], [0, 0]]
    level = dict(
        z=3.2,
        boundaries=[dict(seed=[1, 1], ring=ring)],
        objects={"WALL": [dict(rings=[ring])]},
    )
    return dict(
        levels=[level],
        nodes={"U": dict(xyz=[1, 1, 5], label=[2, 1, 5], angle=0.3)},
        families={"N": [1, 2, 3]},
        ducts={"S": dict(start=[0, 1, 5], end=[1, 1, 5])},
        pipes={"C": dict(start=[1, 1, 5], end=[1, 3, 4.96])},
    )


def fixture(job):
    native = frame.internal(job)
    t = native["project_angle"]
    basis = [frame.turn(v, -t) for v in ([0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1])]
    ring = job["levels"][0]["boundaries"][0]["ring"]
    edges = []
    for i, (a, b) in enumerate(zip(ring, ring[1:])):
        shared = [b + [3.2], a + [3.2]]
        edges.append(
            dict(
                uid=str(i),
                internal_m=[frame.turn(p, t) for p in shared],
                shared_m=shared,
            )
        )
    return t, dict(basis_m=basis, edges=edges[::-1])


def test_rotation_is_rigid_and_does_not_change_survey_or_local_connectors(tmp_path):
    job = office()
    keep = deepcopy(job)
    other = frame.internal(job)
    assert job == keep and other["families"] == job["families"]
    assert all(
        abs(math.remainder(a, 45)) >= 0.25 - 1e-10
        for a in frame.headings(other["levels"])
    )
    t, actual = fixture(job)
    for key, n in other["nodes"].items():
        for field in ("xyz", "label"):
            assert frame.turn(n[field], -t) == pytest.approx(job["nodes"][key][field])
        assert n["angle"] - t == pytest.approx(job["nodes"][key]["angle"])
    for group in ("ducts", "pipes"):
        for key, line in other[group].items():
            for field in ("start", "end"):
                assert frame.turn(line[field], -t) == pytest.approx(
                    job[group][key][field]
                )
    rec = frame.verify(job["levels"], t, actual)
    assert rec["edges"] == 4 and rec["max_error_m"] < 1e-12
    p = tmp_path / "export.dxf"
    doc = ezdxf.new()
    doc.modelspace().add_text(frame.note(rec))
    doc.saveas(p)
    frame.check_note(p, rec)
    doc.modelspace().add_text(frame.note(rec))
    doc.saveas(p)
    with pytest.raises(ValueError, match="orientation"):
        frame.check_note(p, rec)
    job["levels"][0]["boundaries"][0]["ring"][1][1] = 0
    assert frame.internal(job) is job
    assert frame.internal({"storeys": 1}) == {"storeys": 1}


@pytest.mark.parametrize(
    "defect", ["basis", "missing", "duplicated", "internal", "shifted"]
)
def test_frame_fails_if_either_reading_is_wrong(defect):
    job = office()
    angle, rec = fixture(job)
    edge = rec["edges"][0]
    if defect == "basis":
        rec["basis_m"][1][0] += 0.001
    elif defect == "missing":
        rec["edges"].pop()
    elif defect == "duplicated":
        rec["edges"].append(edge)
    elif defect == "internal":
        edge["internal_m"][0][2] += 0.001
    else:
        edge["shared_m"][0][1] += 0.001
        edge["internal_m"][0] = frame.turn(edge["shared_m"][0], angle)
    with pytest.raises(ValueError, match="basis|separation|shared"):
        frame.verify(job["levels"], angle, rec)


def test_enclosures_compare_shape_beyond_reported_area_and_number():
    level = office()["levels"][0]
    first = level["boundaries"][0]
    first["key"] = "W"
    pts = [p + [level["z"]] for p in first["ring"]]
    segments = [[a, b] for a, b in zip(pts, pts[1:])]
    room = dict(
        uid="u1",
        id=88,
        kind="Room",
        number="W",
        level_m=3.2,
        origin_m=[1, 1, 4.4],
        loops=[segments],
        area_m2=sh.Polygon(first["ring"]).area,
    )
    assert frame.enclosures([level], [room])["W"]["segments"] == 4
    for mistake in ("same_area", "hole", "floor", "missing", "open", "seed"):
        altered = deepcopy(room)
        if mistake == "same_area":
            for pair in altered["loops"][0]:
                for index, p in enumerate(pair):
                    pair[index] = [p[0] + 0.01, *p[1:]]
        elif mistake == "hole":
            altered["loops"].append(segments)
        elif mistake == "floor":
            altered["level_m"] = 6.4
        elif mistake == "missing":
            altered["unavailable"] = "No boundary"
        elif mistake == "open":
            altered["loops"][0].pop()
        else:
            altered["origin_m"] = [-1, 0, 3.2]
        with pytest.raises(ValueError, match="room"):
            frame.enclosures([level], [altered])
    with pytest.raises(ValueError, match="inventory"):
        frame.enclosures([level], [room, room])


@pytest.mark.parametrize("layer", ["A-WALL", "A-GLAZ", "A-DOOR"])
def test_text_can_be_clear_while_the_leader_crosses_an_opening(tmp_path, layer):
    doc = ezdxf.new()
    ms = doc.modelspace()
    ms.add_lwpolyline(
        [(30, 100), (30, 200), (35, 200), (35, 100)],
        close=True,
        dxfattribs={"layer": layer},
    )
    ms.add_text("Z001", height=3, dxfattribs={"insert": (40, 150), "layer": "H-NOTE"})
    line = ms.add_line((20, 150), (38, 150), dxfattribs={"layer": "H-NOTE"})
    sheet = dict(scale=1, window=[0, 0, 836, 588], number="M-001")
    file = tmp_path / "wall.dxf"
    doc.saveas(file)
    assert not labels.conflicts(ms, sheet)
    with pytest.raises(ValueError, match="Leaders cross"):
        labels.verify_export(file, sheet, ["Z001"])
    line.dxf.start = (36, 150)
    doc.saveas(file)
    assert labels.verify_export(file, sheet, ["Z001"]) == 1


def sides(ring):
    return [dict(a=p, b=q) for p, q in zip(ring, ring[1:] + ring[:1])]


def test_reentrant_room_keeps_exposure_splits_in_both_horizontal_caps():
    outline = [(0, 0), (2, 0), (4, 0), (4, 2), (1, 2), (1, 4), (0, 4)]
    caps = energy.horizontal_faces(sides(outline))
    assert len(caps) == 5
    assert sh.union_all([sh.Polygon(x) for x in caps]).equals(sh.Polygon(outline))
    edges = [(a, b) for p in caps for a, b in zip(p, p[1:] + p[:1])]
    assert all(edges.count((e["a"], e["b"])) == 1 for e in sides(outline))
    assert (
        len(energy.horizontal_faces(sides([(0, 0), (1, 0), (4, 0), (4, 2), (0, 2)])))
        == 1
    )
    invalid = sides(outline)
    invalid[1]["a"] = (2.04, 0)
    with pytest.raises(ValueError, match="perimeter"):
        energy.horizontal_faces(invalid)


def test_annual_completion_cannot_hide_the_zone_volume_fallback(tmp_path):
    log = tmp_path / "eplusout.err"
    keep = "** Warning ** Check coil rating"
    log.write_text(keep)
    assert annual.reviewed_warnings(log) == [keep]
    log.write_text(
        keep + "\n** Warning ** CalculateZoneVolume: 1 zone is not fully enclosed."
    )
    with pytest.raises(ValueError, match="not fully enclosed"):
        annual.reviewed_warnings(log)
