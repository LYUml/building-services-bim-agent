"""Independent physical checks and host boundary tests without writing Autodesk files."""

import json
import math
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace

import pytest
from bsa import revit_services as capture
from bsa.plant import continuity
from bsa.split_system.audit import check_flow_direction

check = runpy.run_path(
    str(
        Path(__file__).resolve().parents[1]
        / "benchmarks"
        / "independent-hvac"
        / "ports.py"
    )
)
examine = check["examine"]


@pytest.fixture
def model(request):
    items = {}

    def part(k, role="MechanicalEquipment", kind="FamilyInstance", **options):
        items[k] = dict(
            id=len(items) + 1,
            unique_id=k,
            mark=k,
            role=role,
            native_class=kind,
            connectors=[],
            grouped=False,
            pinned=False,
            **options,
        )

    def join(a, b, system, xyz, domain="DomainHvac", classification=None):
        air = domain == "DomainHvac"
        indices = {k: len(items[k]["connectors"]) for k in [a, b]}
        for owner, peer, flow in [(a, b, "Out"), (b, a, "In")]:
            ref = dict(
                owner_unique_id=peer,
                connector_id=indices[peer],
                domain=domain,
                origin_m=xyz[:],
                connector_type="End",
                api_connected_to=True,
                reciprocal_reference=True,
                separation_m=0,
            )
            direction = flow if air or "Condensate" in system else "Out"
            items[owner]["connectors"].append(
                dict(
                    id=indices[owner],
                    domain=domain,
                    origin_m=xyz[:],
                    connector_type="End",
                    physically_connected=True,
                    classification=classification or system,
                    system=system,
                    shape="Round",
                    diameter_mm=200 if air else 20,
                    direction=direction,
                    assigned_direction=direction
                    if air or "Condensate" in system
                    else "Bidirectional",
                    flow_m3h=180 if air else None,
                    references=[ref],
                )
            )

    part("AH")
    part("S", "DuctTerminal")
    part("R", "DuctTerminal")
    for mark, a, b, service, x in [
        ("D1", "AH", "S", "SupplyAir", 0),
        ("D2", "R", "AH", "ReturnAir", 2),
    ]:
        y = 1 if not x else -1
        axis = [[x, 0, 3], [x + y, 0, 3]]
        part(
            mark,
            "DuctCurves",
            "Duct",
            axis_m=axis,
            diameter_mm=200,
            flow_m3h=180,
            length_m=1,
        )
        join(a, mark, service, axis[0])
        join(mark, b, service, axis[1])
    part("OU")
    part("Drain")
    for idx, (key, system, target) in enumerate(
        [("G", "Gas", "OU"), ("L", "Liquid", "OU"), ("C", "Condensate", "Drain")]
    ):
        start, end = [0, idx, 3], [1, idx, 2.98 if key == "C" else 3]
        part(
            key,
            "PipeCurves",
            "Pipe",
            diameter_mm=20,
            length_m=1.0002 if key == "C" else 1,
            axis_m=[start, end],
        )
        if key == getattr(request, "param", None):
            middle = [0.35, idx, 2.99]
            second = [0.40, idx + 0.05, 2.988]
            items[key].update(axis_m=[start, middle], length_m=math.dist(start, middle))
            part("Bend", "PipeFitting")
            part(
                "Tail",
                "PipeCurves",
                "Pipe",
                axis_m=[second, end],
                length_m=math.dist(second, end),
                diameter_mm=20,
            )
            for a, b, p in [
                ("AH", key, start),
                (key, "Bend", middle),
                ("Bend", "Tail", second),
                ("Tail", target, end),
            ]:
                join(a, b, system, p, "DomainPiping", "OtherPipe")
            continue
        join("AH", key, system, start, "DomainPiping", "OtherPipe")
        join(key, target, system, end, "DomainPiping", "OtherPipe")
    return items


def run(model):
    return examine(
        dict(
            schema="reopened-services/1",
            frame="shared",
            units="metres",
            elements=list(model.values()),
        )
    )


def test_tree_and_reversible_pipe(model):
    r = run(model)
    assert (r["status"], r["connections"], r["ports"]) == ("pass", 10, 20)
    assert r["paths"] == {"S": ["S", "D1", "AH"], "R": ["R", "D2", "AH"]}
    assert r["flow_m3h"] == {"SupplyAir": 180, "ReturnAir": 180}
    assert r["lines"][0]["fall"] == pytest.approx(0.02)
    assert r["lines"][1]["instantaneous"] == ["Out", "Out"]
    assert r["lines"][1]["assigned"] == ["Bidirectional"] * 2


@pytest.mark.parametrize(
    "owner, index, field, value, reason",
    [
        ("S", 0, "references", [], "unconnected or ambiguous port"),
        ("D1", 1, "diameter_mm", 160, "section differs from curve"),
        ("D1", 0, "direction", "Out", "unbalanced air"),
        ("D2", 1, "flow_m3h", 140, "flow differs from duct"),
        ("S", 0, "origin_m", [1.1, 0, 3], "separated or inconsistent endpoints"),
        (
            "Drain",
            0,
            "assigned_direction",
            "Bidirectional",
            "condensate must leave indoor unit and enter receiver",
        ),
        (
            "Drain",
            0,
            "direction",
            "Out",
            "condensate must leave indoor unit and enter receiver",
        ),
        ("OU", 1, "assigned_direction", "Out", "reversible line has fixed direction"),
    ],
)
def test_port_faults(model, owner, index, field, value, reason):
    model[owner]["connectors"][index][field] = value
    result = run(model)
    assert result["status"] == "fail"
    assert reason in {e["reason"] for e in result["errors"]}


def test_missing_and_extra_families(model):
    del model["S"]
    model["Drain"]["mark"] = None
    model["R"]["connectors"][0]["references"][0]["api_connected_to"] = False
    result = run(model)
    assert result["status"] == "fail"
    assert {
        "missing reciprocal physical endpoint",
        "missing or ambiguous mark",
        "API relation not confirmed",
        "no complete terminal routes",
    } <= {e["reason"] for e in result["errors"]}


def test_unknown_assignments_cannot_pass(model):
    model["OU"]["connectors"][0]["assigned_direction"] = None
    r = run(model)
    assert (
        r["status"] == "pending"
        and r["pending"][0]["reason"] == "missing assigned pipe direction"
    )


def test_gravity_fall_from_both_physical_endpoints(model):
    c = model["Drain"]["connectors"][0]
    p = model["C"]["connectors"][1]
    for x in (c, p, c["references"][0], p["references"][0]):
        x["origin_m"][2] = 3.02
    model["C"]["axis_m"][1][2] = 3.02
    assert "insufficient gravity fall" in {e["reason"] for e in run(model)["errors"]}


@pytest.mark.parametrize(
    "service,which,required",
    [
        ("C", "a", "Out"),
        ("C", "b", "In"),
        ("G", "a", "Bidirectional"),
        ("L", "b", "Bidirectional"),
    ],
)
def test_production_direction(service, which, required):
    s = {"a": "U", "b": "T", "service": service}
    values = {
        "assigned_direction": required,
        "direction": required if service == "C" else "Out",
    }
    check_flow_direction(s, s[which], "line", values)
    for other in [None, "Out", "In", "Bidirectional"]:
        if other != required:
            with pytest.raises(ValueError, match="direction"):
                check_flow_direction(
                    s, s[which], "line", dict(values, assigned_direction=other)
                )
    if service == "C":
        with pytest.raises(ValueError, match="direction"):
            check_flow_direction(
                s, s[which], "line", dict(values, direction="Bidirectional")
            )


def test_reopened_document_retains_warning_ids(monkeypatch, tmp_path):
    model = str(tmp_path / "private.rvt")
    receipt = tmp_path / "services.json"
    closed = []

    # GetWarnings returns FailureMessage, even outside a transaction.
    def warning(text, *ids):
        return SimpleNamespace(
            GetDescriptionText=lambda: text,
            GetFailingElements=lambda: [SimpleNamespace(Value=i) for i in ids],
            GetAdditionalElements=lambda: [SimpleNamespace(Value=91)] if ids else [],
        )

    doc = SimpleNamespace(
        PathName=model,
        IsFamilyDocument=False,
        IsWorkshared=False,
        IsModelInCloud=False,
        GetWarnings=lambda: [warning("overlap", 42, 2**33), warning("document")],
        Close=closed.append,
    )
    app = SimpleNamespace(
        VersionNumber="2027", VersionBuild="test", OpenDocumentFile=lambda _: doc
    )
    info = SimpleNamespace(IsWorkshared=False, Format="2027", Dispose=lambda: None)
    db = SimpleNamespace(
        BuiltInParameter=None,
        BuiltInCategory=None,
        Domain=SimpleNamespace(DomainHvac=1, DomainPiping=2),
        ConnectorType=SimpleNamespace(End=1, Curve=2, Physical=3),
        BasicFileInfo=SimpleNamespace(Extract=lambda _: info),
        FilteredElementCollector=lambda _: SimpleNamespace(
            WhereElementIsNotElementType=lambda: []
        ),
    )
    monkeypatch.setitem(sys.modules, "Autodesk.Revit", SimpleNamespace(DB=db))
    runpy.run_path(
        str(Path(capture.__file__).with_name("_read_services.py")),
        init_globals={
            "__revit__": SimpleNamespace(Application=app),
            "JOB": dict(model=model, output=str(receipt)),
        },
    )
    assert closed == [False]
    data = json.loads(receipt.read_text(encoding="utf8"))
    assert "error" not in data
    assert data["warnings"] == [
        {"message": "overlap", "ids": [42, 2**33], "reference_ids": [91]},
        {"message": "document", "ids": [], "reference_ids": []},
    ]


def test_warning_location_never_promotes_system_membership_to_failure():
    data = dict(
        elements=[
            dict(id=9, mark="GR1", connectors=[dict(system="Drain")] * 2),
            dict(id=7, mark="GR2", connectors=[dict(system="Drain")]),
            dict(id=6, mark="GR3", connectors=[dict(system="Drain: West")]),
        ],
        warnings=[
            dict(message="Drain: check", ids=[9], reference_ids=[30]),
            dict(message="Drain: check", ids=[]),
            dict(message="Drain：检查", ids=[]),
            dict(message="Drain: West: ambiguous", ids=[]),
            dict(message="Drainage: check", ids=[]),
        ],
    )
    result = capture.warning_locations(data)
    a, b, c, d, e = result["warnings"]
    assert a["failing"] == [dict(id=9, mark="GR1")]
    assert a["references"] == [dict(id=30, mark=None)]
    assert a["system_name_hint"] is None
    assert b["system_name_hint"] == c["system_name_hint"] == "Drain"
    assert not b["failing"] and not c["failing"]
    assert d["system_name_hint"] is e["system_name_hint"] is None
    assert result["system_members"] == {
        "Drain": [dict(id=7, mark="GR2"), dict(id=9, mark="GR1")]
    }


def test_job_closes_after_read_error(monkeypatch, tmp_path):
    model = tmp_path / "draft.rvt"
    model.write_bytes(b"test")
    folder = tmp_path / "review"
    folder.mkdir()
    closed = []

    def start(d, exe, runner, job, reader):
        assert Path(job["model"]).parent == folder and Path(job["model"]) != model
        assert not any(
            token in reader for token in (".SaveAs(", ".Save(", "DB.Transaction(")
        )
        return 17

    def failure(*args, **kwargs):
        raise ValueError("native fault")

    monkeypatch.setattr(capture.revit_batch, "start", start)
    monkeypatch.setattr(capture.revit_batch, "wait", failure)
    monkeypatch.setattr(
        capture.revit_batch, "wait_for_exit", lambda proc, timeout: closed.append(proc)
    )
    with pytest.raises(ValueError, match="native fault"):
        capture.observe(model, folder, "revit", "runner")
    assert (
        closed == [17]
        and model.read_bytes() == b"test"
        and not (folder / "reopen.json").exists()
    )


def test_sources_checked_before_launch(tmp_path, monkeypatch):
    monkeypatch.setattr(capture.workspace, "intake_output", lambda d: True)
    monkeypatch.setattr(capture.workspace, "allowed", lambda p: True)
    monkeypatch.setattr(capture, "observe", lambda *a: pytest.fail("early launch"))
    bad = tmp_path / "notes.txt"
    bad.write_text("invalid")
    target = tmp_path / "out"
    for kw in [
        {},
        {"drawings": [bad, bad]},
        {"drawings": [bad]},
        {"drawings": [bad] * 33},
    ]:
        with pytest.raises(ValueError):
            capture.run(bad, target, revit="x", runner="x", **kw)
    assert not target.exists()
    target.mkdir()
    with pytest.raises(ValueError, match="new project"):
        capture.run(bad, target, revit="x", runner="x")


def test_observation_hash_orders_only_unordered_api_collections(model):
    from copy import deepcopy

    data = dict(
        elements=list(model.values()),
        views=[dict(id=4), dict(id=2)],
        link_instances=[25, 21],
        warnings=[dict(ids=[7, 6]), dict(ids=[8])],
    )
    snapshot = deepcopy(data)
    modified = deepcopy(data)
    for rows in modified.values():
        rows.reverse()
    for item in modified["elements"]:
        item["connectors"].reverse()
    modified["warnings"][1]["ids"].reverse()
    key = check["observations"]
    assert key(data) == key(modified)
    assert data == snapshot
    model["C"]["axis_m"].reverse()
    assert key(data) != key(snapshot)
    model["C"]["axis_m"].reverse()
    model["AH"]["connectors"][0]["flow_m3h"] += 0.01
    assert key(data) != key(snapshot)


def observed(model):
    return continuity.inspect(list(model.values()))


def test_trace_recovers_both_directions_and_excludes_piping(model):
    r = observed(model)
    assert r["terminal_ports"] == 2 and r["reciprocal_pairs"] == 10
    assert not r["faults"] and not r["pending"]
    assert [[v["mark"] for v in p["steps"]] for p in r["paths"]] == [
        ["R", "D2", "D2", "AH"],
        ["S", "D1", "D1", "AH"],
    ]
    assert [(x["terminal_m3h"], x["residual_m3h"]) for x in r["totals"]] == [
        (180, 0),
        (180, 0),
    ]
    model["C"]["connectors"][0]["references"].clear()
    assert observed(model)["reciprocal_pairs"] == 9


@pytest.mark.parametrize(
    "change",
    [
        "other id",
        "not reciprocal",
        "no connection",
        "gap",
        "wrong domain",
        "open",
        "external",
        "same owner",
    ],
)
def test_trace_rejects_unproven_physical_links(model, change):
    p = model["S"]["connectors"][0]
    ref = p["references"][0]
    if change == "other id":
        ref["connector_id"] = 0
    elif change == "not reciprocal":
        model["D1"]["connectors"][1]["references"][0]["reciprocal_reference"] = False
    elif change == "no connection":
        p["physically_connected"] = False
    elif change == "gap":
        p["origin_m"][0] += 0.003
    elif change == "wrong domain":
        ref["domain"] = "DomainPiping"
    elif change == "open":
        p["references"].clear()
    elif change == "external":
        ref["owner_unique_id"] = "Unseen"
    else:
        ref.update(owner_unique_id="S", connector_id=0)
    r = observed(model)
    assert [x["terminal"]["mark"] for x in r["paths"]] == ["R"]
    assert any(
        x["mark"] == "S" and x["reason"] == "no unique equipment port"
        for x in r["pending"]
    )
    assert r["faults"] and r["reciprocal_pairs"] < 10


def test_trace_missing_duty_is_pending_zero_is_a_fault(model):
    p = model["S"]["connectors"][0]
    p.pop("flow_m3h")
    r = observed(model)
    assert not r["faults"] and any(x["mark"] == "S" for x in r["pending"])
    assert r["totals"][0]["residual_m3h"] is None
    p["flow_m3h"] = 0.0
    assert any(x["mark"] == "S" and x["m3h"] == 0 for x in observed(model)["faults"])
    p["flow_m3h"] = 210
    r = observed(model)
    assert r["totals"][0]["residual_m3h"] == 30
    assert r["faults"][0]["reason"] == "different air duties at joint"
    model["D1"]["connectors"][1]["flow_m3h"] = 210
    assert observed(model)["faults"][0]["reason"] == "unbalanced internal air duty"


def test_trace_does_not_bridge_undocumented_passages(model):
    item = model["D1"]
    item["role"] = "DuctAccessory"
    assert len(observed(model)["paths"]) == 2
    item["role"] = None
    assert len(observed(model)["paths"]) == 1
    item["role"] = "DuctFitting"
    item["connectors"][0]["direction"] = "Bidirectional"
    assert len(observed(model)["paths"]) == 1
    item["connectors"][0].update(direction="In", system="Unrelated supply")
    assert len(observed(model)["paths"]) == 1
    model["S"]["connectors"] = []
    assert any(
        x["mark"] == "S" and x["port"] is None for x in observed(model)["pending"]
    )


def test_trace_branch_conserves_flow_and_rejects_ambiguous_owners(model):
    from copy import deepcopy

    item = model["D1"]
    item["role"] = "DuctFitting"
    second = deepcopy(model["S"])
    model["S2"] = second
    with pytest.raises(ValueError, match="element identity"):
        observed(model)
    second.update(id=66, unique_id="S2", mark="S2")
    second["connectors"][0]["references"][0].update(connector_id=2)
    extra = deepcopy(item["connectors"][1])
    item["connectors"].append(extra)
    with pytest.raises(ValueError, match="port identity"):
        observed(model)
    extra["id"] = 2
    extra["references"][0]["owner_unique_id"] = "S2"
    for x in (model["AH"], item):
        x["connectors"][0]["flow_m3h"] = 360
    r = observed(model)
    assert len(r["paths"]) == 3 and not r["faults"] and not r["pending"]
    assert r["totals"][0]["terminal_m3h"] == 360
    item["role"] = "DuctAccessory"
    assert len(observed(model)["paths"]) == 1


@pytest.mark.parametrize("model", ["C", "L", "G"], indirect=True)
def test_physical_bend_and_broken_tail(model):
    r = run(model)
    assert r["status"] == "pass" and len(r["lines"]) == 3
    service = next(line for line in r["lines"] if "segments" in line)
    assert [s["mark"] for s in service["segments"]] == [service["mark"], "Bend", "Tail"]
    model["Bend"]["connectors"][1]["references"].clear()
    assert run(model)["status"] == "fail"


@pytest.mark.parametrize("model", ["C"], indirect=True)
def test_local_uphill_bend_despite_two_percent_total_fall(model):
    for item in ("C", "Tail", "Bend"):
        for c in model[item]["connectors"]:
            c["direction"] = "Bidirectional"
    assert run(model)["status"] == "pass"
    a = model["Bend"]["connectors"][1]
    b = model["Tail"]["connectors"][0]
    for point in (a, b, a["references"][0], b["references"][0]):
        point["origin_m"][2] = 2.993
    tail = model["Tail"]
    tail["axis_m"][0][2] = 2.993
    tail["length_m"] = math.dist(*tail["axis_m"])
    out = run(model)
    assert out["status"] == "fail"
    assert [(e["mark"], e["reason"]) for e in out["errors"]] == [
        ("Bend", "insufficient gravity fall")
    ]


@pytest.mark.parametrize("model", ["C"], indirect=True)
def test_vertical_downstream_drop(model):
    a = model["Tail"]["connectors"][1]
    b = model["Drain"]["connectors"][0]
    for point in (a, b, a["references"][0], b["references"][0]):
        point["origin_m"][:2] = [0.40, 2.05]
    tail = model["Tail"]
    tail["axis_m"][1][:2] = [0.40, 2.05]
    tail["length_m"] = math.dist(*tail["axis_m"])
    assert run(model)["status"] == "pass"
    tail["connectors"][0]["direction"] = "Out"
    assert run(model)["status"] == "fail"


def test_condensate_trace_uses_ports_not_marks_or_pipe_creation_order(model):
    model["C"]["axis_m"].reverse()
    model["C"]["connectors"].reverse()
    model["Drain"].update(role="PlumbingFixtures", mark=None)
    for item in model.values():
        for p in item["connectors"]:
            if p["system"] == "Condensate":
                p["system"] = "冷凝水 9"
    for p in model["C"]["connectors"]:
        p["direction"] = "Bidirectional"
    trace = observed(model)["condensate"]
    assert trace["named_ports"] == 4
    assert not (trace["untraced_ports"] or trace["pending"] or trace["faults"])
    (route,) = trace["routes"]
    assert route["source"]["mark"] == "AH"
    assert route["receiver"]["element"] == model["Drain"]["id"]
    assert route["net_drop_m"] == pytest.approx(0.02)
    assert route["minimum_gradient"] == pytest.approx(0.02)
    assert route["segments"][0]["horizontal_m"] == 1


@pytest.mark.parametrize("model", ["C"], indirect=True)
def test_local_reverse_chord_despite_positive_net_drop(model):
    a = model["Bend"]["connectors"][1]
    b = model["Tail"]["connectors"][0]
    for port in (a, b, a["references"][0], b["references"][0]):
        port["origin_m"][2] = 2.993
    model["Tail"]["axis_m"][0][2] = 2.993
    trace = observed(model)["condensate"]
    (route,) = trace["routes"]
    assert route["net_drop_m"] == pytest.approx(0.02)
    assert route["minimum_gradient"] < 0
    (fault,) = trace["faults"]
    assert fault["mark"] == "Bend"
    assert fault["drop_m"] == pytest.approx(-0.003)
    assert fault["horizontal_m"] == pytest.approx(math.hypot(0.05, 0.05))


def test_vertical_condensate_and_rising_or_flat_outlet(model):
    a = model["C"]["connectors"][1]
    b = model["Drain"]["connectors"][0]
    for point in (a, b, a["references"][0], b["references"][0]):
        point["origin_m"][0] = 0
    model["C"]["axis_m"][1][0] = 0
    trace = observed(model)["condensate"]
    assert trace["routes"][0]["minimum_gradient"] is None
    assert not (trace["faults"] or trace["pending"])
    for z in (3.0, 3.04):
        for point in (a, b, a["references"][0], b["references"][0]):
            point["origin_m"][2] = z
        model["C"]["axis_m"][1][2] = z
        assert observed(model)["condensate"]["faults"][0]["drop_m"] <= 0


@pytest.mark.parametrize("model", ["C"], indirect=True)
@pytest.mark.parametrize("issue", ["system", "branch", "joint", "receiver", "source"])
def test_unsettled_pipe_route_is_never_inferred(model, issue):
    p = model["Bend"]["connectors"][1]
    if issue == "system":
        p["system"] = "Steam condensate return"
    elif issue == "branch":
        model["Bend"]["connectors"].append(dict(p, id=9, references=[]))
    elif issue == "joint":
        p["references"][0]["reciprocal_reference"] = False
    elif issue == "receiver":
        model["Drain"]["connectors"][0]["assigned_direction"] = "Bidirectional"
    else:
        model["AH"]["connectors"][-1]["assigned_direction"] = None
    trace = observed(model)["condensate"]
    assert not trace["routes"]
    assert trace["pending"] and trace["untraced_ports"] == trace["named_ports"]


def test_gravity_does_not_clear_direction_or_system_warnings(model):
    model["Drain"]["connectors"][0]["direction"] = "Out"
    model["C"]["connectors"][1]["direction"] = "In"
    data = dict(
        elements=list(model.values()),
        warnings=[
            dict(message="Condensate: review direction", ids=[]),
            dict(message="Direction", ids=[model["C"]["id"]]),
            dict(message="Unrelated", ids=[model["D2"]["id"]]),
        ],
    )
    warnings = capture.warning_locations(data)["warnings"]
    trace = continuity.inspect(data["elements"], warnings)["condensate"]
    assert trace["routes"][0]["minimum_gradient"] > 0.01
    assert {r["mark"] for r in trace["faults"]} == {"Drain", "C"}
    hint, failure = trace["warning_leads"]
    assert hint["name_hint"] and not hint["failing"]
    assert failure["failing"] == [model["C"]["id"]] and not failure["name_hint"]


@pytest.mark.parametrize("drop,failed", [(0.01, False), (0.0099, True)])
def test_condensate_grade_is_a_ratio_and_missing_axis_stays_open(model, drop, failed):
    a, b = model["C"]["connectors"][1], model["Drain"]["connectors"][0]
    for p in (a, b, a["references"][0], b["references"][0]):
        p["origin_m"][2] = 3 - drop
    model["C"].pop("axis_m")
    trace = observed(model)["condensate"]
    assert trace["routes"][0]["minimum_gradient"] == pytest.approx(drop)
    assert bool(trace["faults"]) == failed
    assert trace["pending"][0]["reason"] == "straight pipe axis unverified"


def rename_drain(model, name, classification="Sanitary"):
    for obj in model.values():
        for p in obj["connectors"]:
            if p["system"] == "Condensate":
                p.update(system=name, classification=classification)


@pytest.mark.parametrize(
    "name",
    [
        "Gravity Condensate 2",
        "CD Gravity condensate 1",
        "Condensate Drain",
        "重力冷凝水9",
    ],
)
def test_explicit_gravity_names_trace_mismatched_fall(model, name):
    rename_drain(model, name)
    a = model["C"]["connectors"][1]
    b = model["Drain"]["connectors"][0]
    for point in (a, b, a["references"][0], b["references"][0]):
        point["origin_m"][2] = 3.02
    model["C"]["axis_m"][1][2] = 3.02
    trace = observed(model)["condensate"]
    assert trace["named_ports"] == 4 and trace["ambiguous_ports"] == 0
    assert trace["routes"][0]["system"] == name
    assert trace["faults"][0]["gradient"] == pytest.approx(-0.02)


@pytest.mark.parametrize("classification", ["Sanitary", "OtherPipe", None])
def test_abbreviated_service_is_a_lead_even_with_connected_ports(model, classification):
    rename_drain(model, "CD 54", classification)
    data = dict(
        elements=list(model.values()),
        warnings=[dict(message="CD 54: review direction", ids=[])],
    )
    warnings = capture.warning_locations(data)["warnings"]
    trace = continuity.inspect(data["elements"], warnings)["condensate"]
    assert not trace["named_ports"] and not trace["routes"]
    assert trace["ambiguous_ports"] == 4 and trace["untraced_ports"] == 0
    (hold,) = trace["pending"]
    assert hold["system"] == "CD 54" and len(hold["candidates"]) == 4
    assert {p["classification"] for p in hold["candidates"]} == {classification}
    (warning,) = trace["warning_leads"]
    assert warning["name_hint"] and warning["ambiguous_service"]


@pytest.mark.parametrize(
    "name",
    [
        "Pumped condensate return",
        "CD Pumped Condensate",
        "Steam condensate",
        "CDW 4",
        "泵送冷凝水",
    ],
)
def test_unknown_utility_names_are_not_gravity_evidence(model, name):
    rename_drain(model, name)
    trace = observed(model)["condensate"]
    assert not trace["named_ports"] and not trace["routes"]
    assert not trace["ambiguous_ports"] and not trace["pending"]
