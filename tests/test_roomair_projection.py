"""Two-room fixture and optional read-only architectural regression on the public survey."""

import json
import math
import os
from dataclasses import replace
from pathlib import Path

import pytest
from bsa.model_plan import circuit_key, page
from bsa.readback.clearance import Scene
from bsa.readback.codec import load_json
from bsa.readback.footprints import polygon
from shapely import Point, box

from bsa import observed_air, workspace
from bsa.roomair.optimization import planning
from bsa.roomair.projection import audit, storeys
from bsa.roomair.projection.building import parts

FRAME = "residential-enu"


@pytest.fixture
def project():
    model = load_json(workspace.ROOT / "examples/optimization/dwelling.json")
    brief = load_json(workspace.ROOT / "benchmarks/roomair/brief.json")
    _, plan = planning.plan(model, brief, 0)
    (level,) = storeys(model, brief, plan, frame=FRAME)
    return level, brief


def _edit(model, uid, **args):
    return replace(model, elements=tuple(replace(e, **args) if e.uid == uid else e for e in model.elements))


def test_supplier_and_return_legs_have_separate_pressure_evidence(project):
    f, b = project
    m = f.model
    assert observed_air.review(m, f.duties)["status"] == "pass"
    r = audit.check(f, m, b)
    assert json.loads(json.dumps(r, allow_nan=False)) == r
    assert not r["failures"] and not r["design_accepted"]
    assert (r["members"], r["ports"], r["joints"]) == (10, 16, 8)
    assert (r["survey_sources"], r["architectural_parts"]) == (
        9,
        dict(wall=13, door_opening=2, window_opening=2),
    )
    c = r["circuits"][0]
    assert c["supply"]["source"] == c["return_air"]["end"] == "U001"
    assert c["supply"]["end"] == "S001" and c["return_air"]["source"] == "R001"
    assert c["supply"]["flow_l_s"] == c["return_air"]["flow_l_s"] == 133
    assert c["clearance"]["clear_m"] == pytest.approx(2.16)
    assert c["clearance"]["nearest_fabric"]["gap_m"] > 0.4
    assert c["pressure"]["spare_pa"] == pytest.approx(9.484833, abs=1e-5)
    assert c["pressure"]["duct_m"] == pytest.approx(0.30, abs=1e-6)
    assert c["pressure"]["velocity_ms"] == pytest.approx(0.133 / (math.pi * 0.127**2))
    assert c["coverage"] == 1


@pytest.mark.parametrize(
    "problem",
    [
        "connection",
        "role",
        "service",
        "direction",
        "normal",
        "size",
        "flow",
        "seat",
        "catalogue",
        "length",
        "source",
    ],
)
def test_damaged_or_incomplete_circuit_never_verified(project, problem):
    f, b = project
    m = f.model
    els = {a.uid: a for a in m.elements}
    ret = els["R001"]
    port = ret.ports[0]
    if problem == "seat":
        changed = _edit(m, ret.uid, origin_m=(1, 1, 2.38))
    elif problem == "catalogue":
        changed = _edit(m, "U001", box=replace(els["U001"].box, reference="different"))
    elif problem == "source":
        changed = replace(m, architecture=m.architecture[:-1])
    elif problem == "length":
        changed = _edit(m, "BR001", length_m=0.50)
    elif problem == "role":
        changed = _edit(m, "R001", mark="S002")
    else:
        args = {
            "size": dict(size_m=(0.20,)),
            "direction": dict(direction="in"),
            "flow": dict(flow_l_s=132),
            "service": dict(service="supply_air"),
            "normal": dict(normal=None),
            "connection": dict(peers=(), connected=False),
        }
        changed = _edit(m, "R001", ports=(replace(port, **args[problem]),))
    with pytest.raises(ValueError):
        audit.check(f, changed, b)


def test_wall_head_and_sill_do_not_block_door_and_window(project):
    f, _ = project

    def covered(x, y, z):
        return any(
            p.kind == "wall"
            and polygon(p)[0].covers(Point(x, y))
            and p.loops_m[0][0][2] <= z < p.loops_m[0][0][2] + p.height_m
            for p in f.model.architecture
        )

    assert not covered(4.1, 0.5, 1) and covered(4.1, 0.5, 2.3)
    assert covered(2, 4.1, 0.6) and not covered(2, 4.1, 1.2) and covered(2, 4.1, 2.3)
    assert covered(0.9, 4.1, 1.2)


def test_survey_reservations_and_elevation_are_screened_independently(project):
    f, b = project
    m = f.model
    x, y, z = next(e for e in m.elements if e.uid == "U002").origin_m
    post = dict(
        id="P1", kind="COLUMN", category="column", z=0, h=2.6, p=box(x - 0.1, y - 0.1, x + 0.1, y + 0.1)
    )
    (post,) = parts([post])
    changed = replace(m, architecture=(*m.architecture, post))
    r = audit.check(replace(f, model=changed), changed, b)
    assert r["failures"] == ["Z002 U002 overlaps column A-P1-01"]
    low = replace(changed, architecture=(*m.architecture, replace(post, height_m=2.15)))
    assert not audit.check(replace(f, model=low), low, b)["failures"]
    conflict = _edit(m, "R002", origin_m=(x, y, z))
    assert ("R002", "U002") in Scene(conflict, tolerance=1e-5).interferences()
    scene = Scene(m, tolerance=1e-5)
    assert "insufficient clear height" in scene.check(m.spaces[0], ["U001"], free_m=2.17)["failures"]
    assert "U002 outside room boundary" in scene.check(m.spaces[0], ["U002"], free_m=2.1)["failures"]


def test_crowded_plan_indexes_only_complete_in_room_circuits(project):
    f, _ = project
    m = f.model
    frame = replace(page.fit(m), scale=100)
    schedule = dict(interfaces=[])
    assert circuit_key.prepare(m, frame, schedule) != frame
    assert schedule["room_circuits"][0]["runs"] == ["BR001", "BS001"]
    for modified in (
        replace(m, elements=m.elements[1:]),
        _edit(m, "BR001", axis_m=((5, 1, 2.3), (6, 1, 2.3))),
        _edit(m, "R001", origin_m=(0.01, 0.1, 2.38)),
    ):
        assert circuit_key.prepare(modified, frame, dict(interfaces=[])) == frame
    assert circuit_key.prepare(m, frame, dict(interfaces=["unresolved"])) == frame


def test_separate_real_storeys_and_critical_clearance():
    data = os.getenv("BSA_TEST_ROOM_AIR_DATA")
    if not data:
        pytest.skip("Local public survey required")
    m = load_json(Path(data) / "building.json")
    b = load_json(workspace.ROOT / "benchmarks/roomair/brief.json")
    _, p = planning.plan(m, b, 0)
    levels = list(storeys(m, b, p, frame=FRAME))
    checks = [audit.check(f, f.model, b) for f in levels]
    assert [r["floor"] for r in checks] == ["39204", "39207"]
    assert [r["members"] for r in checks] == [30, 5] and not any(r["failures"] for r in checks)
    assert sum(len(f.model.architecture) for f in levels) == 315
    assert sum(r["survey_sources"] for r in checks) == 206
    gaps = [c["clearance"]["nearest_fabric"]["gap_m"] for r in checks for c in r["circuits"]]
    assert min(gaps) == pytest.approx(0.17643736, abs=1e-5)
    assert sum(r["joints"] for r in checks) == 28
