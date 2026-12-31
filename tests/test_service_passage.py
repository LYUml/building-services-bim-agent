"""Passage search, physical clearance and independent room/section checks."""

import math
from pathlib import Path
from copy import deepcopy

import pytest
import shapely as sh
from shapely.affinity import rotate
from bsa import drawing_document
from bsa.plant import (
    service_passage as sp,
    routed_sleeves,
    routed_sections,
    routed_sheets,
    room_plant,
)
from test_room_plant import case, crossing
from test_room_layout import compile_rooms


def route(angle=0):
    line, room, wall, policy = crossing(angle)
    wall.update(category="wall", floor="L")
    room.update(floor="L")

    def turn(g):
        return rotate(g, angle, origin=(0, 0))

    wall2 = dict(wall, id="s11", guid="q", p=turn(sh.box(4, 0, 4.15, 5)))
    face = dict(wall="q", mark="s11", role="partition", opposite="INTERNAL")
    start = dict(
        room, key="S", p=turn(sh.box(4.15, 0, 7, 5)), exposure=dict(faces=[dict(face)])
    )
    room["exposure"]["faces"].append(face)
    line.update(start=[*turn(sh.Point(6, 2)).coords[0], 2.45], a="U")
    ref = dict(
        room="S",
        wall_guid="abc",
        via=[dict(room="Q", wall_guid="q")],
        source="Proposed.",
    )
    return line, {"S": start, "Q": room}, [wall, wall2], ref, policy


@pytest.mark.parametrize("angle", [0, 45, 90, 128.4, -31, 180, 263.35])
def test_find_passage_and_measure_openings_at_separate_levels(angle):
    line, rooms, walls, ref, policy = route(angle)
    sp.validate(ref)
    sp.permitted(dict(rooms=["Q"], source="Proposed."), "S", rooms)
    node = dict(xyz=line["start"], angle=math.radians(angle))
    (option,) = sp.shortlist(
        rooms["S"], node, walls, rooms, dict(rooms=["Q"], source="Proposed.")
    )
    face, wall = option
    assert face == (0, -1) and wall["via"] == ref["via"] and wall["guid"] == "abc"
    assert sp.can_receive(rooms["Q"], rooms["S"], walls)
    group = routed_sleeves.permissions(
        {"U": {"drain": dict(passage=ref, C=dict(mark="C"))}}, rooms
    )
    pair = routed_sleeves.review(
        dict(nodes={}, ducts={}), {}, {"C": line}, walls, policy, group
    )
    assert [r["probe"] for r in pair] == ["C@s11", "C@s4"]
    assert [r["room"] for r in pair] == ["S", "Q"]
    assert pair[0]["next_room"] == "Q" and "next_room" not in pair[-1]
    assert [r["centre_m"][2] for r in pair] == pytest.approx(
        [2.45 - 1.925 * 0.0125, 2.45 - 6.1 * 0.0125]
    )
    assert [r["opening_m"] for r in pair] == pytest.approx([0.12, 0.121])
    line["service"] = "G"
    line["end"][2] = line["start"][2]
    line["insulation_mm"] = 17
    assert all(
        c["opening_m"] == pytest.approx(0.136)
        for c in sp.review("G", line, group["C"], walls, policy)
    )


@pytest.mark.parametrize(
    "fault",
    [
        "absent",
        "soffit",
        "gap",
        "opposite",
        "internal",
        "ceiling",
        "floor",
        "oblique",
        "rise",
        "grade",
        "short",
        "head",
        "clearance",
        "jamb",
        "repeat",
        "miss",
        "order",
    ],
)
def test_crossings_must_be_continuous_and_clear(fault):
    line, rooms, walls, ref, policy = route()
    via = rooms["Q"]
    if fault == "absent":
        rooms.pop("Q")
    if fault == "soffit":
        via["soffit_edge"] = {"tag": "Hold"}
    if fault == "gap":
        via["p"] = sh.box(0.025, 0, 4, 5)
    if fault == "opposite":
        via["exposure"]["faces"][1]["opposite"] = "UNKNOWN"
    if fault == "internal":
        via["exposure"]["faces"][0]["role"] = "partition"
    if fault == "ceiling":
        via["ceiling_reserve"] = {"depth_m": 0.1}
    if fault == "floor":
        via["floor"] = "L2"
    if fault == "oblique":
        line["end"][1] = 1.93
    if fault == "rise":
        line["end"][2] = 2.48
    if fault == "grade":
        line["service"] = "L"
    if fault == "short":
        line["end"][0] = -0.1
    if fault == "head":
        via["z"] = 0.33
    if fault == "clearance":
        via["p"] = sh.box(0, 1.97, 4, 5)
    if fault == "jamb":
        walls[-1]["p"] = sh.box(4, 1.94, 4.15, 5)
    if fault == "repeat":
        walls.append(dict(walls[1]))
    if fault == "miss":
        walls.pop()
    if fault == "order":
        ref["via"][0]["wall_guid"], ref["wall_guid"] = "abc", "q"
    with pytest.raises(ValueError):
        sp.review("C", line, sp.path(ref, rooms), walls, policy)


@pytest.mark.parametrize("fault", ["bay", "hood", "extra", "room"])
def test_other_room_and_service_reservations_still_apply(fault):
    line, rooms, walls, ref, policy = route()
    plan = dict(nodes={}, ducts={})
    box = sh.box(2.5, 1.75, 2.85, 2.25)
    access = []
    if fault == "bay":
        access.append(("inspection", box, 2.38, 2.53))
    if fault == "hood":
        plan["nodes"]["V"] = dict(xyz=[2.6, 2, 2.4], size=[0.14, 0.14, 0.14], angle=0.0)
    if fault == "extra":
        walls.append(dict(walls[-1], guid="other", p=box))
    if fault == "room":
        walls.append(dict(rooms["Q"], category="area", p=box, id="extra"))
    with pytest.raises(ValueError, match="access|clash|Obstruction|external"):
        routed_sleeves.review(
            plan,
            {},
            {"C": line},
            walls,
            policy,
            {"C": sp.path(ref, rooms)},
            access=access,
        )


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        {},
        dict(rooms=[], source="Check"),
        dict(rooms=["Q", "Q"], source="Check"),
        dict(rooms=["Q"], source=" "),
        dict(rooms=["Z"], source="Check"),
        dict(rooms=["S"], source="Check"),
    ],
)
def test_no_room_permission_by_default(invalid):
    with pytest.raises(ValueError):
        sp.permitted(invalid, "S", {"S", "Q"})


@pytest.mark.parametrize(
    "invalid",
    [
        dict(source=None),
        dict(via=None),
        dict(room=[]),
        dict(wall_guid={}),
        dict(via=[]),
        dict(via=[dict(room="S", wall_guid="q")]),
        dict(via=[dict(room="Q", wall_guid="abc")]),
    ],
)
def test_no_repeated_or_incomplete_hosts(invalid):
    *_, ref, _ = route()
    with pytest.raises(ValueError):
        sp.validate(dict(ref, **invalid))


def test_invalid_transit_rejected_at_brief_intake():
    _, spec = case()
    spec["plant"]["101"]["transit"] = dict(rooms=["Missing"], source="Check")
    with pytest.raises(ValueError, match="transit rooms"):
        room_plant.validate(spec)


@pytest.mark.parametrize("local_block", [True, False])
def test_neighbour_movement_requires_a_possible_path_and_a_full_recheck(
    monkeypatch, local_block
):
    from bsa.plant import room_candidate

    _, rooms, walls, _, _ = route()
    spec = {"plant": {"S": {"transit": {"rooms": ["Q"]}}}}
    source = dict(nodes={}, circuits={}, services={})
    initial = dict(unit="N", pairs=2)
    prior = dict(rooms={"Q": dict(initial=initial)})
    calls = []

    def local(spec, room, index, scene, rec, protected, *, context, move):
        # No devices in Q. Only its prior layout entry distinguishes the
        # complete case from the probe. The original IFC hosts must remain.
        assert scene == walls and context[0] is rooms
        calls.append(tuple(context[2]))
        if context[2] or local_block:
            rec["plant_holds"] = {
                "Drain crosses return" if not context[2] else "Blocked": 1
            }
            raise ValueError(next(iter(rec["plant_holds"])))
        return {"nodes": {"unverified": {}}}

    monkeypatch.setattr(room_candidate, "local", local)
    monkeypatch.setattr(
        "bsa.plant.service_topology.members", lambda *args: (set(), set(), set())
    )
    reason = "Drain crosses return" if local_block else "No clear passage"
    with pytest.raises(ValueError, match=reason):
        sp.initial(spec, "S", rooms, {"L": walls}, source, prior)
    assert calls == [("Q",), ()]
    assert not source["nodes"] and "initial" not in prior["rooms"]["S"]
    entry = prior["passage_trials"][0]
    assert ("origin_holds" in entry) == local_block and not entry["attempts"]
    assert prior["rooms"]["Q"]["initial"] == initial


def independent(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )


@pytest.mark.parametrize("fault", ["missing", "loop", "shift", "swap", "new_wall"])
def test_reopened_rooms_must_follow_native_axis(monkeypatch, fault):
    independent(monkeypatch)
    import check_air_openings as reader

    line, rooms, walls, ref, policy = route(43)
    axis = sh.LineString([line["start"][:2], line["end"][:2]])
    cuts = sp.review("C", line, sp.path(ref, rooms), walls, policy)
    found = [
        dict(c, wall=c["guid"], diameter_mm=c["envelope_mm"]) for c in reversed(cuts)
    ]
    native = dict(enclosures=[])
    numbers = dict(S="202", Q="203")
    for key, room in rooms.items():
        coords = list(room["p"].exterior.coords)
        native["enclosures"].append(
            dict(
                kind="Room", number=numbers[key], loops=[list(zip(coords, coords[1:]))]
            )
        )

    def check():
        reader.continuity("C", ref, found, axis, native, policy, numbers)

    check()
    if fault == "missing":
        native["enclosures"].pop()
    if fault == "loop":
        native["enclosures"][-1]["loops"].append([])
    if fault == "shift":
        found[0]["centre_m"][0] += 0.18
    if fault == "swap":
        found[0]["wall"], found[1]["wall"] = found[1]["wall"], found[0]["wall"]
    if fault == "new_wall":
        found.append(deepcopy(found[0]))
    with pytest.raises(ValueError):
        check()


def test_two_walls_one_drain_one_section_and_reopened_dimension(monkeypatch):
    independent(monkeypatch)
    import check_routed_sections

    src, plan, _ = compile_rooms(*case(28))
    lv = plan["levels"][0]
    end = next(c for c in lv["air_openings"] if c["pipe"] == "C")
    mark = end["duct"]
    pipe = plan["services"]["pipes"][mark]
    unit = pipe["a"]
    first = dict(
        end,
        wall="s19",
        probe=mark + "@s19",
        room="inner",
        next_room=end["room"],
        centre_m=[(x + y) / 2 for x, y in zip(pipe["start"], end["centre_m"])],
    )
    lv["air_openings"].append(first)
    receipt = dict(items=plan["nodes"], services=dict(items=plan["services"]["pipes"]))
    docs = dict(routed_sections.drawings(plan, receipt, routed_sheets.cover(plan)))
    assert list(docs) == ["M-301"]
    doc = docs["M-301"]
    drawing_document.validate(doc)
    cad, _ = drawing_document.author(doc)
    cuts = {c["probe"]: dict(c, plan="M-101") for c in [end, first]}
    axis = [pipe["start"], pipe["end"]]
    numbers = dict(plan["room_numbers"], inner="Inner")
    native = dict(
        elements=[
            dict(
                mark=mark, axis_m=axis, length_m=math.dist(*axis), od_mm=pipe["od_mm"]
            ),
            dict(mark=unit, origin_m=plan["nodes"][unit]["xyz"]),
        ],
        enclosures=[
            dict(kind="Room", level_m=lv["z"], number=key) for key in numbers.values()
        ],
    )

    def review():
        return check_routed_sections.verify({"M-301": cad}, src, native, cuts, numbers)

    assert review()[mark]["crossings"] == ["s19", end["wall"]]
    assert len(cad.modelspace().query("DIMENSION")) == 1
    parts = list(cad.modelspace().query('LWPOLYLINE[layer=="A-WALL"]'))
    assert len(parts) == 4
    min(parts, key=lambda w: w[0][0]).translate(2, 0, 0)
    with pytest.raises(ValueError, match="extent"):
        review()


def test_search_beyond_central_candidates_preserves_original_caption():
    from test_routed_captions import layout
    from bsa.plant import bank_annotation

    page, anchors, _, _, _, offsets, _, labels = layout()
    # There is room for the text beyond the blocked architectural band.
    # Arrow wings and service outlines still have to clear the full shaft.
    limit = (5, 20, 350, 220)
    nearby = [sh.box(5, 20, 242, 220)]
    start = len(page.doc["entities"])

    def solve(refine):
        return bank_annotation.leaders(
            page,
            anchors,
            limit,
            nearby,
            [],
            offsets=offsets,
            captions=labels,
            spread=True,
            refine=refine,
        )

    with pytest.raises(ValueError):
        solve(False)
    assert len(page.doc["entities"]) == start
    (box,) = solve(True)
    assert sh.box(*limit).covers(box)
    added = page.doc["entities"][start:]
    assert [r["text"] for r in added if r["kind"] == "text"] == labels["S22A"]
    assert [r["height"] for r in added if r["kind"] == "text"] == [150, 150]
    assert len([r for r in added if r["kind"] == "line"]) == 3
