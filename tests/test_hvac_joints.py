"""Synthetic, metric port graphs. Real-host results are documented separately."""

from copy import deepcopy
from math import dist
import pytest
from bsa import revit_services as capture
from bsa.plant import connect, joint_check, joints


def pin(number, xyz, normal):
    return dict(
        id=number,
        origin_m=xyz,
        normal=normal,
        connector_type="End",
        physically_connected=False,
        references=[],
        classification="SupplyAir",
        system="SA 1",
        system_type="Supply",
        system_type_id=4,
        shape="Round",
        diameter_mm=200,
        domain="DomainHvac",
        assigned_flow_m3h=120,
    )


def run(number, mark, a, b):
    length = dist(a, b)
    u = [(v - w) / length for v, w in zip(a, b)]
    return dict(
        id=number,
        unique_id=mark,
        mark=mark,
        axis_m=[a, b],
        length_m=length,
        connectors=[pin(0, a, u), pin(1, b, [-x for x in u])],
        diameter_mm=200,
        pinned=False,
        grouped=False,
        native_class="Duct",
        role="DuctCurves",
    )


def request(key, members, point):
    return dict(
        id=key,
        classification="SupplyAir",
        system_type="Supply",
        point_m=point,
        members=members,
    )


def inventory(*elements):
    return dict(elements=list(elements), frame="shared", link_instances=[], views=[])


def spec(**kw):
    return dict(
        basis="Synthetic fitting",
        radius_mm=120,
        tail_mm=5,
        minimum_straight_mm=10,
        **kw,
    )


def design(rows, sha="digest"):
    return dict(
        schema="bsa.hvac-joints/1", model_sha256=sha, basis="Synthetic", joints=rows
    )


def rectangular(data, rows, width=400, height=150):
    for e in data["elements"]:
        e.update(width_mm=width, height_mm=height)
        e.pop("diameter_mm")
        for p in e["connectors"]:
            x, y, _ = p["normal"]
            p.update(
                shape="Rectangular",
                width_mm=width,
                height_mm=height,
                width_axis=[-y, x, 0],
            )
            p.pop("diameter_mm")
    for r in rows:
        r["rectangular_elbow"] = dict(
            basis="Synthetic geometry",
            radius_mm=240,
            tail_mm=10,
            minimum_straight_mm=15,
        )
    return data, rows


def u_turn(length=0.64):
    a, b = [0, 0, 0], [0, length, 0]
    data = inventory(
        run(1, "A", [-0.21, 0, 0], a),
        run(2, "B", a, b),
        run(3, "C", b, [-0.325, length, 0]),
    )
    rows = [request("E1", ["A", "B"], a), request("E2", ["B", "C"], b)]
    return rectangular(data, rows)


@pytest.mark.parametrize(
    "fault",
    [
        "mixed",
        "pipe",
        "zero",
        "round",
        "angles",
        "wrong size",
        "twist",
        "unknown axis",
        "radius",
        "wrong type",
        "no error",
        "vertical",
    ],
)
def test_bound_rectangular_sweep(fault):
    data, rows = u_turn()
    row = rows[-1]
    b, c = data["elements"][1:]
    spec = row["rectangular_elbow"]
    if fault == "mixed":
        row["round_elbow"] = spec
    if fault == "pipe":
        row["classification"] = "OtherPipe"
    if fault == "zero":
        spec["max_translation_mm"] = 0
    if fault == "round":
        row["round_elbow"] = row.pop("rectangular_elbow")
    if fault == "angles":
        spec.update(offset_angles_deg=[45], max_pullback_mm=100)
    if fault in ("mixed", "pipe", "zero", "angles"):
        with pytest.raises(ValueError):
            joints.validate(design(rows), "digest")
        return
    if fault == "wrong size":
        c["connectors"][0]["width_mm"] += 1
    if fault == "twist":
        c["connectors"][0]["width_axis"] = [0, 0, 1]
    if fault == "unknown axis":
        c["connectors"][0]["width_axis"] = None
    if fault == "radius":
        spec["radius_mm"] = 200
    if fault == "wrong type":
        c["connectors"][0]["system_type_id"] = 9
    if fault == "vertical":
        for e in data["elements"]:
            for p in e["connectors"]:
                p["width_axis"] = [0, 0, 1]
        spec["radius_mm"] = 120
    plan = joints.compile_plan(data, joints.validate(design([row]), "digest"))
    if fault in ("vertical", "no error"):
        assert plan["joints"][0]["sweep"]["width_in_plane"] == (fault == "no error")
    else:
        assert not plan["joints"] and plan["holds"]


@pytest.mark.parametrize(
    "fault", ["no", "short", "too narrow", "obstacle", "bounded", "reverse"]
)
def test_bounded_translation_requires_clearance_and_both_permissions(fault):
    data, rows = u_turn(0.48 if fault == "too narrow" else 0.64)
    rows[0]["rectangular_elbow"]["max_translation_mm"] = 70
    if fault != "no":
        rows[1]["rectangular_elbow"]["max_translation_mm"] = (
            54 if fault == "short" else 55
        )
    if fault == "reverse":
        rows.reverse()
        rows[0]["members"].reverse()
    if fault == "obstacle":
        data["elements"].append(run(4, "X", [0.055, 0.32, -1], [0.055, 0.32, 1]))
    original = deepcopy(data)
    plan = joints.compile_plan(data, joints.validate(design(rows), "digest"))
    assert data == original
    offsets = [r["offset"] for r in plan["joints"] if "offset" in r]
    if fault not in ("bounded", "reverse"):
        assert not offsets and plan["holds"]
        return
    assert len(offsets) == 2 and not plan["holds"]
    assert [r["extension_mm"] for r in offsets] == pytest.approx([55, 55])
    assert offsets[0]["vertex_m"] == pytest.approx([0.055, 0, 0])
    assert offsets[1]["vertex_m"] == pytest.approx([0.055, 0.64, 0])
    assert offsets[0]["faces"]["A"]["point"] == pytest.approx([-0.195, 0, 0])
    assert offsets[0]["faces"]["B"]["point"] == pytest.approx([0.055, 0.25, 0])
    assert offsets[1]["faces"]["B"]["point"] == pytest.approx([0.055, 0.39, 0])
    assert offsets[1]["faces"]["C"]["point"] == pytest.approx([-0.195, 0.64, 0])


@pytest.mark.parametrize(
    "length,can_fit", [(0.32, True), (0.319, False), (0.24, False)]
)
def test_s_turn_borrow_only_available_straight(length, can_fit):
    data, rows = u_turn()
    data["elements"][-1] = run(3, "C", [0, 0.64, 0], [length, 0.64, 0])
    rectangular(inventory(data["elements"][-1]), [])
    for row in rows:
        row["rectangular_elbow"]["max_translation_mm"] = 80
    plan = joints.compile_plan(data, joints.validate(design(rows), "digest"))
    if not can_fit:
        assert plan["holds"] and all("offset" not in r for r in plan["joints"])
        return
    a, b = [r["offset"] for r in plan["joints"]]
    assert a["extension_mm"] == pytest.approx(b["pullback_mm"])
    assert b["vertex_m"] == pytest.approx([0.055, 0.64, 0])
    assert b["faces"]["C"]["point"] == pytest.approx([0.305, 0.64, 0])


def offset(coplanar=False):
    a, b = [0, 0, 0], [0, 0.16, 0]
    data = inventory(
        run(1, "A", [-1, 0, 0], a),
        run(2, "B", a, b),
        run(3, "C", b, [1, 0.16, 0] if coplanar else [0, 0.16, -0.2]),
    )
    rows = [request("E1", ["A", "B"], a), request("E2", ["B", "C"], b)]
    for r in rows:
        r["round_elbow"] = spec()
    return data, rows


@pytest.mark.parametrize(
    "bad",
    [
        "hash",
        "duplicate",
        "bool",
        "units",
        "basis",
        "negative",
        "missing",
        "nan",
        "callback",
        "pipe",
    ],
)
def test_refuse_unbound_design(bad):
    _, rows = offset()
    d = design(rows)
    s = rows[0]["round_elbow"]
    if bad == "hash":
        d["model_sha256"] = "wrong"
    if bad == "duplicate":
        rows[0]["id"] = "E2"
    if bad == "bool":
        s["radius_mm"] = True
    if bad == "units":
        s["radius_m"] = 0.2
    if bad == "basis":
        s["basis"] = " "
    if bad == "negative":
        s.update(max_pullback_mm=-1, offset_angles_deg=[45])
    if bad == "missing":
        s.pop("minimum_straight_mm")
    if bad == "nan":
        rows[1]["point_m"][0] = float("nan")
    if bad == "callback":
        rows[0]["script"] = "x"
    if bad == "pipe":
        rows[0]["classification"] = "Sanitary"
        s.update(max_pullback_mm=200, offset_angles_deg=[45])
    with pytest.raises(ValueError):
        joints.validate(d, "digest")


@pytest.mark.parametrize(
    "bad",
    [
        "classification",
        "system",
        "service id",
        "pinned",
        "used",
        "unknown",
        "ambiguous",
        "angle",
        "point",
        "radius",
        "diameter",
        "domain",
    ],
)
def test_preflight_never_guesses_owner_or_fitting(bad):
    data, rows = offset()
    e = data["elements"][0]
    p = e["connectors"][1]
    if bad == "classification":
        p["classification"] = "ReturnAir"
    if bad == "system":
        p["system_type"] = "Outdoor air"
    if bad == "service id":
        p["system_type_id"] = 12
    if bad == "pinned":
        e["pinned"] = True
    if bad == "used":
        p["physically_connected"] = True
    if bad == "unknown":
        e["mark"] = "D"
    if bad == "ambiguous":
        e["connectors"].append(deepcopy(p))
    if bad == "angle":
        p["normal"] = [0, 1, 0]
    if bad == "point":
        rows[0]["point_m"] = [0.1, 0, 0]
    if bad == "radius":
        rows[0]["round_elbow"]["radius_mm"] = 100
    if bad == "diameter":
        p["diameter_mm"] = 150
    if bad == "domain":
        p["domain"] = "DomainPiping"
    plan = joints.compile_plan(data, rows[:1])
    assert len(plan["holds"]) == 1 and not plan["joints"]


def test_tee_reorders_branch_and_prohibits_port_reuse():
    data, rows = offset()
    data["elements"].append(run(4, "D", [0, 0, 0], [1, 0, 0]))
    row = request("T", ["B", "A", "D"], [0, 0, 0])
    (t,) = joints.compile_plan(data, [row])["joints"]
    assert [p["mark"] for p in t["ports"]] == ["A", "D", "B"] and t["kind"] == "tee"
    with pytest.raises(ValueError, match="Duplicate design port"):
        joints.compile_plan(data, [row, rows[0]])


@pytest.mark.parametrize("coplanar", [True, False])
def test_shift_requires_both_ends_and_a_bounded_feasible_route(coplanar):
    data, rows = offset(coplanar)
    before = deepcopy(data)

    def plan():
        return joints.compile_plan(data, joints.validate(design(rows), "digest"))

    (hold,) = plan()["holds"]
    assert (
        hold["mark"] == "B"
        and hold["required_mm"] == 260
        and hold["available_mm"] == 160
    )
    rows[0]["round_elbow"].update(max_pullback_mm=200, offset_angles_deg=[45])
    assert plan()["holds"]
    for row in rows:
        row["round_elbow"].update(max_pullback_mm=50, offset_angles_deg=[45])
    assert plan()["holds"]
    for row in rows:
        row["round_elbow"].update(max_pullback_mm=200, offset_angles_deg=[45])
    p = plan()
    assert not p["holds"] and before == data
    ends = [r["offset"] for r in p["joints"]]
    assert [e["angle_deg"] for e in ends] == ([45, 45] if coplanar else [45, 90])
    assert ends[0]["mate"] == "E2" and ends[1]["mate"] == "E1"
    assert ends[0]["takeout_mm"] == pytest.approx(54.705627)
    assert dist(*(e["faces"]["B"]["point"] for e in ends)) > 0.01
    # Crossing at the middle of the proposed straight.
    x, y, _ = [sum(v) / 2 for v in zip(*(e["faces"]["B"]["point"] for e in ends))]
    data["elements"].append(run(4, "Obstacle", [x, y, -1], [x, y, 1]))
    assert plan()["holds"] and all("offset" not in r for r in plan()["joints"])


def chain(points, mm=100, radius=75, tail=5, minimum=10, pull=160, angles=(45, 15, 10)):
    elements = []
    rows = []
    for i, (start, end) in enumerate(zip(points, points[1:])):
        e = run(i + 1, "D" + str(i), start, end)
        e.update(diameter_mm=mm)
        for p in e["connectors"]:
            p.update(diameter_mm=mm)
        if elements:
            row = request("E" + str(i), [elements[-1]["mark"], e["mark"]], start)
            row["round_elbow"] = dict(
                basis="Synthetic route",
                radius_mm=radius,
                tail_mm=tail,
                minimum_straight_mm=minimum,
                max_pullback_mm=pull,
                offset_angles_deg=list(angles),
            )
            rows.append(row)
        elements.append(e)
    return inventory(*elements), rows


def four_turns(arm):
    return chain(
        [
            [-1, 0, 0],
            [0, 0, 0],
            [0, 0.01, 0],
            [arm, 0.01, 0],
            [arm, 0.01, 0.121],
            [arm + 1, 0.01, 0.121],
        ]
    )


@pytest.mark.parametrize("arm,retry", [(0.195, False), (0.125, True)])
def test_continuous_route_accounts_for_both_ends_of_common_run(arm, retry):
    data, rows = four_turns(arm)
    before = deepcopy(data)
    p = joints.compile_plan(data, joints.validate(design(rows), "digest"))
    assert data == before
    (log,) = p["offset_search"]
    assert not p["holds"] and log["selected"] and (log["tried"] > 1) == retry
    if retry:
        assert log["first_rejection"] == dict(
            reason="insufficient shared straight", marks=["D2"]
        )
    groups = [r["offset"]["batch"] for r in p["joints"]]
    assert groups == [["E1", "E2", "E3", "E4"]] * 4
    a, b = [r["offset"]["faces"]["D2"]["point"] for r in p["joints"][1:3]]
    assert b[0] - a[0] >= 0.01 - 1e-9
    reverse = joints.compile_plan(data, rows[::-1])
    assert reverse["joints"] == p["joints"]


def test_retry_after_obstruction_preserves_failure_and_source():
    data, rows = chain(
        [[-1, 0, 0], [0, 0, 0], [0, 0.16, 0], [1, 0.16, 0]], 60, 120, 5, 10, 170, (45,)
    )
    pipe = run(4, "Coil", [0, 0.08, -1], [0, 0.08, 1])
    pipe.update(diameter_mm=8, native_class="Pipe", role="PipeCurves")
    data["elements"].append(pipe)
    before = deepcopy(data)
    plan = joints.compile_plan(data, joints.validate(design(rows), "digest"))
    (log,) = plan["offset_search"]
    assert data == before and not plan["holds"]
    assert log["selected"] and log["tried"] == 2
    assert log["rejected"] == {"straight overlap": 1}
    assert sorted(log["first_rejection"]["marks"]) == ["Coil", "D1"]
    assert plan["joints"][0]["offset"]["pullback_mm"] == pytest.approx(160)
    assert plan["joints"][1]["offset"]["pullback_mm"] == 0


def test_no_silent_relaxation_when_route_search_is_exhausted():
    from bsa.plant import joint_offsets

    data, rows = four_turns(0.125)
    items = {e["mark"]: e for e in data["elements"]}
    work = [joints.match(r, items) for r in rows]
    (log,) = joint_offsets.redesign(work, items, data["elements"], limit=1)
    assert not log["selected"] and log["tried"] == 1
    assert log["hold"] == "Search limit reached"
    assert not any("offset" in r for r in work)


def test_shared_vertex_can_be_released_by_just_one_pair():
    data, rows = chain(
        [[-0.28, 0, 0], [0, 0, 0], [0, 0.24, 0], [0.25, 0.24, 0], [0.25, 0.24, -0.205]],
        254,
        139.7,
        4,
        4,
        250,
        (60, 45),
    )
    p = joints.compile_plan(data, joints.validate(design(rows), "digest"))
    (log,) = p["offset_search"]
    assert log["selected"] and not p["holds"]
    assert log["joints"] == ["E1", "E2", "E3"]
    assert log["applied"] == ["E1", "E2"]
    assert log["rejected"]["competing or untreated offsets"] >= 1
    assert "offset" not in p["joints"][2]
    centre = p["joints"][1]["offset"]
    assert centre["angle_deg"] == 60
    assert centre["faces"]["D2"]["point"][0] + 0.1437 + 0.004 <= 0.25


def test_batch_reopen_rejects_one_surviving_pair(sample):
    before, after, rows, log = sample
    plan = joints.compile_plan(before, rows)
    turn = plan["joints"][0]
    turn["offset"] = dict(mate="E1", batch=["E1", "absent"])
    with pytest.raises(ValueError, match="Partial paired offset"):
        joint_check.compare(before, after, plan, log)


def test_short_step_uses_permitted_shallow_turns_only():
    data, rows = offset(coplanar=True)
    for row in rows:
        row["round_elbow"].update(
            radius_mm=120, max_pullback_mm=150, offset_angles_deg=[45, 30, 10]
        )
    b = [0, 0.01, 0]
    rows[1]["point_m"] = b
    data["elements"][1:] = [run(2, "B", [0, 0, 0], b), run(3, "C", b, [1, 0.01, 0])]
    p = joints.compile_plan(data, rows)
    assert [r["offset"]["angle_deg"] for r in p["joints"]] == [10, 10]
    assert p["joints"][0]["offset"]["pullback_mm"] == pytest.approx(28.35641)
    rows[0]["round_elbow"]["offset_angles_deg"] = [30, 45]
    assert not joints.compile_plan(data, rows)["joints"]


def test_design_port_looks_up_exact_native_type():
    data, rows = offset()
    device = data["elements"][1]
    device.update(role="MechanicalEquipment", native_class="FamilyInstance")
    device["connectors"][0].update(
        normal=[-1, 0, 0], system=None, system_type=None, system_type_id=None
    )
    rows[0].pop("round_elbow")
    assert joints.compile_plan(data, rows[:1])["kinds"] == {"device": 1}
    device["connectors"][0].update(
        system_type_id=5, system_type="Supply", system="SA 9"
    )
    assert joints.compile_plan(data, rows[:1])["holds"]


@pytest.mark.parametrize("fault", ["width", "roll", "size", "transposed", "ok"])
def test_reopened_rectangular_face_must_retain_profile_and_roll(fault):
    a, b = [0, 0, 0], [0, 1, 0]
    data, _ = rectangular(inventory(run(1, "A", a, b), run(2, "B", b, [0, 2, 0])), [])
    x, y = data["elements"]
    pair(x, 1, y, 0)
    y["role"] = "DuctFitting"
    p = y["connectors"][0]
    if fault == "roll":
        p["width_axis"] = [0, 0, 1]
    if fault == "width":
        p.update(width_mm=150, height_mm=400)
    if fault == "size":
        p["height_mm"] += 0.02
    if fault == "transposed":
        p.update(width_mm=150, height_mm=400, width_axis=[0, 0, 1])
    _, ports = joint_check.index(data)
    call = dict(
        type_id=4,
        classification="SupplyAir",
        system_type="Supply",
        ports=[dict(domain="DomainHvac")],
    )
    if fault in ("ok", "transposed"):
        assert joint_check.face(("A", 1), ports, call) == ("B", 0)
    else:
        with pytest.raises(ValueError, match="sections differ"):
            joint_check.face(("A", 1), ports, call)


@pytest.mark.parametrize(
    "case,alignment",
    [
        ("same", "aligned"),
        ("flip", "aligned"),
        ("turned", "transposed"),
        ("missing", "unknown frame"),
        ("skew", "unknown frame"),
        ("twist", "incompatible roll"),
        ("lost", "unknown dimensions"),
        ("wrong", "dimensions differ across a quarter turn"),
        ("swapped", "dimensions differ on parallel axes"),
        ("back", "normals not opposed"),
        ("square", "transposed"),
    ],
)
def test_rectangular_passage_in_shared_frame(case, alignment):
    from bsa.plant import continuity

    a, b, c = [0, 0, 0], [1, 1, 0], [2, 2, 0]
    size = 400 if case == "square" else 150
    data, _ = rectangular(
        inventory(run(1, "A", a, b), run(2, "B", b, c)), [], height=size
    )
    x, y = data["elements"]
    x["role"] = "MechanicalEquipment"
    y["role"] = "DuctTerminal"
    # Keep just the corresponding two end faces, with opposed normals.
    x["connectors"] = x["connectors"][1:]
    y["connectors"] = y["connectors"][:1]
    pair(x, 0, y, 0)
    for e, direction in ((x, "Out"), (y, "In")):
        e["connectors"][0].update(flow_m3h=120, direction=direction)
    p = x["connectors"][0]
    q = y["connectors"][0]
    if case == "flip":
        q["width_axis"] = p["width_axis"]
    if case in ("square", "turned", "wrong"):
        q["width_axis"] = [0, 0, -1]
    if case in ("turned", "swapped"):
        q.update(width_mm=150, height_mm=400)
    if case == "missing":
        q["width_axis"] = None
    if case == "skew":
        q["width_axis"] = q["normal"]
    if case == "back":
        q["normal"] = p["normal"]
    if case == "lost":
        q.pop("height_mm")
    if case == "twist":
        q["width_axis"] = [0.5, -0.5, 2**-0.5]
    proof = continuity.inspect(data["elements"])
    assert proof["reciprocal_pairs"] == 1
    assert proof["rectangular_joints"]["counts"] == {alignment: 1}
    if alignment in ("transposed", "aligned"):
        assert not proof["faults"] and not proof["pending"]
        assert len(proof["paths"]) == 1
        assert len(proof["rectangular_joints"]["transposed"]) == int(
            alignment == "transposed"
        )
    else:
        assert not proof["paths"]
        issues = proof["pending" if alignment.startswith("unknown") else "faults"]
        assert any(
            row["reason"].endswith(alignment) and row["peer"]["mark"] == "B"
            for row in issues
        )


def test_device_face_order_uses_roll_before_authoring():
    data, _ = rectangular(
        inventory(run(1, "A", [0, 0, 0], [0, 0, 1]), run(2, "B", [0, 0, 1], [0, 0, 2])),
        [],
    )
    a, b = data["elements"]
    b["role"] = "DuctTerminal"
    p = a["connectors"][1]
    q = b["connectors"][0]
    p["width_axis"] = [1, 0, 0]
    q.update(width_axis=[0, 1, 0], width_mm=150, height_mm=400)
    row = request("JOIN", ["A", "B"], [0, 0, 1])
    assert joints.match(row, dict(A=a, B=b))["kind"] == "device"
    q["width_axis"] = [1, 0, 0]
    with pytest.raises(ValueError, match="Mismatched"):
        joints.match(row, dict(A=a, B=b))


def pair(a, i, b, j):
    for owner, idx, other, num in [(a, i, b, j), (b, j, a, i)]:
        p = owner["connectors"][idx]
        q = other["connectors"][num]
        r = dict(
            connector_id=q["id"],
            owner_unique_id=other["unique_id"],
            origin_m=q["origin_m"],
            reciprocal_reference=True,
            api_connected_to=True,
            connector_type="End",
            domain=q["domain"],
            separation_m=0,
        )
        p.update(references=[r], physically_connected=True)


@pytest.fixture
def sample():
    data, rows = offset()
    rows = rows[:1]
    before = deepcopy(data)
    x, y, z = data["elements"]
    x["axis_m"][1] = x["connectors"][1]["origin_m"] = [-0.125, 0, 0]
    y["axis_m"][0] = y["connectors"][0]["origin_m"] = [0, 0.125, 0]
    x["length_m"], y["length_m"] = 0.875, 0.035
    element = dict(
        id=4,
        unique_id="f",
        mark="E1",
        role="DuctFitting",
        connectors=[
            pin(1, [-0.125, 0, 0], [-1, 0, 0]),
            pin(2, [0, 0.125, 0], [0, 1, 0]),
        ],
    )
    data["elements"].append(element)
    pair(x, 1, element, 0)
    pair(y, 0, element, 1)
    log = dict(joined=[dict(id="E1", uid="f")], holds=[], secondary=[])
    return before, data, rows, log


@pytest.mark.parametrize(
    "fault",
    [
        "ok",
        "omitted",
        "service",
        "reversed",
        "shift",
        "assignment",
        "new link",
        "false API",
        "gap",
        "size",
        "unknown",
        "open",
        "rename",
        "device",
        "id",
        "orphan",
        "wrong fit",
        "link",
        "missing id",
    ],
)
def test_reopen_checks_physical_identity_and_untouched_items(sample, fault):
    before, after, rows, log = sample
    plan = joints.compile_plan(before, rows)
    x, y, z, f = after["elements"]
    p = f["connectors"][1]
    x["flow_m3h"] = 120
    x["displayed_flow"] = {"m3h": 120}
    if fault == "omitted":
        p["references"] = []
    if fault == "service":
        p["system_type_id"] = 3
    if fault == "reversed":
        p["normal"] = [0, -1, 0]
    if fault == "shift":
        z["connectors"][0]["origin_m"] = [0.1, 0, 0]
    if fault == "assignment":
        x["connectors"][0]["assigned_flow_m3h"] = 0
    if fault == "new link":
        pair(z, 0, y, 1)
    if fault == "false API":
        p["references"][0]["api_connected_to"] = False
    if fault == "gap":
        p["origin_m"] = [0, 0.1255, 0]
    if fault == "size":
        p["diameter_mm"] = 100
    if fault == "unknown":
        p["classification"] = "OtherAir"
    if fault == "open":
        p["physically_connected"] = False
    if fault == "rename":
        x["mark"] = "different"
    if fault == "device":
        x["role"] = "MechanicalEquipment"
    if fault == "id":
        x["id"] += 11
    if fault == "orphan":
        after["elements"].pop()
    if fault == "wrong fit":
        f["role"] = "DuctAccessory"
    if fault == "link":
        after["link_instances"].append(1)
    if fault == "missing id":
        log["joined"].clear()
    if fault in ("orphan", "link", "missing id"):
        with pytest.raises(ValueError):
            joint_check.compare(before, after, plan, log)
    else:
        r = joint_check.compare(before, after, plan, log)
        assert bool(r["faults"]) == (fault != "ok")
        assert r["changed_display_flows"] == 1
        if fault == "ok":
            assert len(r["verified"]) == 1


@pytest.mark.parametrize("fault", ["held", "missing peer", "changed", "ok"])
def test_only_verified_connections_promote_a_fresh_copy(
    tmp_path, monkeypatch, sample, fault
):
    before, after, rows, log = sample
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    source = tmp_path / "source.rvt"
    source.write_bytes(b"source")
    intent = tmp_path / "design.json"
    capture.write(intent, design(rows, connect.file_hash(source)))
    out = tmp_path / "result"

    def observe(path, folder, *args):
        data = before if path == source or fault == "held" else after
        if fault == "missing peer":
            after["elements"][-1]["connectors"][0]["references"] = []
        capture.write(folder / "services.json", data)
        return dict(
            sha256=connect.file_hash(path),
            capture_sha256=connect.file_hash(folder / "services.json"),
        )

    def apply(path, work, entries, *args):
        assert (
            path != source
            and path.read_bytes() == b"source"
            and entries[0]["kind"] == "elbow"
        )
        if fault == "held":
            log.update(joined=[], holds=[dict(id="E1")])
        if fault == "changed":
            intent.write_bytes(b"changed")
        path.write_bytes(b"written")
        capture.write(work / "edit.json", log)
        return log, dict(receipt_sha256=connect.file_hash(work / "edit.json"))

    monkeypatch.setattr(capture, "observe", observe)
    monkeypatch.setattr(connect, "_apply", apply)
    report = connect.run(source, intent, out, revit="Revit", runner="runner")
    assert source.read_bytes() == b"source" and not report["design_accepted"]
    assert (out / "Connected.rvt").exists() == (fault == "ok")
    assert report["status"] == ("connected" if fault == "ok" else "review")
    with pytest.raises(ValueError, match="fresh"):
        connect.run(source, intent, out, revit="x", runner="y")
