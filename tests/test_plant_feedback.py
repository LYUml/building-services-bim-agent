"""Exercise the ordinary issuer. The private test hook introduces defects only."""

import json
import os
from pathlib import Path

import pytest

from bsa.plant import design, native
from bsa.source_refs import file_hash


@pytest.fixture
def issue_graph():
    # Two independent straight branches, arbitrary owner names, with a
    # supply duty split of 20 + 30 L/s. This is a test, not a system design.
    plan = dict(nodes={}, ducts={})
    capture = dict(elements=[], link_instances=[], frame="shared", air_tables=[])
    items = {}

    def add(mark, role):
        e = dict(
            mark=mark,
            unique_id="uid " + mark,
            id=len(items) + 1,
            connectors=[],
            role=role,
            pinned=False,
            grouped=False,
        )
        items[mark] = e
        capture["elements"].append(e)
        return e

    for i, (room, flow) in enumerate([("West", 72.0), ("East", 108.0)]):
        unit = "Fan " + room
        run = "B" + room
        a = [0.0, float(i), 1.0]
        b = [1.0, float(i), 1.0]
        plan["nodes"][room] = dict(kind="terminal")
        plan["nodes"][unit] = dict(kind="AHU")
        plan["ducts"][run] = dict(
            a=unit, b=room, system="S", mm=125, start=a, end=b, q=flow
        )
        source = add(unit, "MechanicalEquipment")
        duct = add(run, "DuctCurves")
        target = add(room, "DuctTerminal")
        duct.update(length_m=1.0, flow_m3h=flow)
        for x in (duct, target):
            x["displayed_flow"] = dict(text=f"{flow / 3.6:.1f} L/s", m3h=flow)
        for n, (left, right, pt) in enumerate([(source, duct, a), (duct, target, b)]):
            for owner, peer, direction, j, k in [
                (left, right, "Out", n, 0),
                (right, left, "In", 0, n),
            ]:
                reference = dict(
                    owner_unique_id=peer["unique_id"],
                    connector_id=k,
                    reciprocal_reference=True,
                    api_connected_to=True,
                    origin_m=pt,
                    connector_type="End",
                    domain="DomainHvac",
                    separation_m=0,
                )
                owner["connectors"].append(
                    dict(
                        id=j,
                        origin_m=pt,
                        connector_type="End",
                        domain="DomainHvac",
                        direction=direction,
                        assigned_direction=direction,
                        physically_connected=True,
                        shape="Round",
                        diameter_mm=125.0,
                        normal=[1 if direction == "Out" else -1, 0, 0],
                        system="System " + room,
                        system_id=100 + i,
                        system_type_id=4,
                        system_type="Supply",
                        classification="SupplyAir",
                        flow_configuration="Preset"
                        if owner == target
                        else "Calculated",
                        flow_m3h=flow,
                        assigned_flow_m3h=flow,
                        references=[reference],
                    )
                )
    for role in ["DuctTerminal", "DuctCurves"]:
        capture["air_tables"].append(
            dict(
                role=role,
                rows=[
                    dict(mark=k, flow=x["displayed_flow"]["text"])
                    for k, x in items.items()
                    if x["role"] == role
                ],
            )
        )
    from bsa.plant import continuity

    graph = continuity.inspect(capture["elements"])
    return plan, capture, items, graph


@pytest.mark.parametrize(
    "fault",
    [
        "healthy",
        "extra",
        "moved",
        "different owner",
        "zero",
        "same total",
        "size",
        "direction",
        "wrong system",
        "open",
        "one way",
        "path",
        "missing",
        "cell",
        "controlled",
        "slope",
        "length",
        "unknown duty",
        "repeated",
        "duplicate face",
        "duplicate mark",
    ],
)
def test_full_inventory_matches_design_without_borrowing_corrections(
    issue_graph, fault
):
    from copy import deepcopy
    from bsa.plant import issue_audit

    plan, capture, items, graph = issue_graph
    element = items["West"]
    end = element["connectors"][0]
    duct = items["BWest"]
    if fault == "extra":
        capture["elements"].append(dict(element, mark="new", id=50, unique_id="extra"))
    if fault == "moved":
        duct["connectors"][0]["origin_m"] = [1.5, 0, 1]
    if fault == "different owner":
        plan["ducts"]["BWest"]["a"] = "Fan East"
    if fault == "zero":
        end["flow_m3h"] = 0
    if fault == "same total":
        for k, delta in [("West", 5), ("East", -5)]:
            p = items[k]["connectors"][0]
            p["assigned_flow_m3h"] += delta
        assert (
            sum(
                items[k]["connectors"][0]["assigned_flow_m3h"] for k in ("West", "East")
            )
            == 180
        )
    if fault == "size":
        end["diameter_mm"] = 150
    if fault == "direction":
        end["direction"] = "Out"
    if fault == "wrong system":
        end["system_id"] += 100
    if fault == "open":
        end["physically_connected"] = False
    if fault == "one way":
        end["references"][0]["api_connected_to"] = False
    if fault == "path":
        graph["paths"][0]["equipment"]["mark"] = "unknown"
    if fault == "missing":
        graph["paths"].pop()
    if fault == "cell":
        capture["air_tables"][0]["rows"][0]["flow"] = "60.0 L/s"
    if fault == "controlled":
        end["flow_configuration"] = "Calculated"
    if fault == "slope":
        graph["condensate"]["faults"].append(dict(reason="uphill"))
    if fault == "length":
        duct["length_m"] += 0.02
    if fault == "unknown duty":
        end["assigned_flow_m3h"] = None
    if fault == "repeated":
        graph["paths"].append(deepcopy(graph["paths"][0]))
    if fault == "duplicate face":
        element["connectors"].append(dict(end, id=44))
    if fault == "duplicate mark":
        items["Fan West"]["mark"] = "East"
    initial = deepcopy((plan, capture, graph))
    if fault == "healthy":
        proof = issue_audit.verify(plan, capture, graph)
        assert proof["checked_ports"] == 8 and proof["terminal_routes"] == 2
        assert proof["flow_cells"] == {"DuctCurves": 2, "DuctTerminal": 2}
    else:
        with pytest.raises(ValueError):
            issue_audit.verify(plan, capture, graph)
    assert initial == (plan, capture, graph)


@pytest.mark.parametrize(
    "target",
    [
        "plan.json",
        "Air.rvt",
        "reopened.json",
        "NativeReview/services.json",
        "NativeReview/physical-paths.json",
        "NativeReview/service-intersections.json",
        "NativeReview/warnings.json",
        "none",
        "hold",
        "sweep",
        "commit",
        "attempts",
        "status",
        "coverage",
    ],
)
def test_issue_certificate_rechecks_every_evidence_file(tmp_path, target):
    from bsa import revit_services
    from bsa.plant import issue_audit

    audit = tmp_path / "NativeReview"
    audit.mkdir()
    model = tmp_path / "Air.rvt"
    source = tmp_path / "plan.json"
    author = tmp_path / "reopened.json"
    model.write_bytes(b"stand-in for an isolated model")
    revit_services.write(source, dict(design=True))
    feedback = dict(
        status={"commit": "review", "status": "corrected"}.get(target, "unchanged"),
        changes=[],
        attempts=int(target == "attempts"),
        checked_joints=10,
    )
    revit_services.write(author, dict(placement=dict(feedback=feedback)))
    meta = dict(sha256=file_hash(model), physical_pairs=9 if target == "sweep" else 10)
    for key, name in (
        ("paths", "physical-paths"),
        ("capture", "services"),
        ("interference", "service-intersections"),
        ("warning", "warnings"),
    ):
        p = audit / (name + ".json")
        revit_services.write(p, dict(name=name))
        meta[key + "_sha256"] = file_hash(p)
    proof = dict(
        status="review" if target == "hold" else "verified",
        design_accepted=False,
        native=meta,
        author_sha256=file_hash(author),
        source_sha256=file_hash(source),
        checked_ports=18 if target == "coverage" else 20,
        terminal_routes=2,
        flow_cells=dict(DuctCurves=5, DuctTerminal=2),
        condensate_routes=0,
    )
    revit_services.write(audit / "check.json", proof)
    if target == "none":
        record = native.issue_audit.certificate(tmp_path)
        assert record["checked_ports"] == 20 and record["corrections"] == 0
        issue = dict(native_review=record)
        files = {}
        issue_audit.bind_previous(tmp_path, issue, files=files)
        assert len(files) == 8
        assert all(file_hash(p) == sha for p, sha in files.items())
        for stale in ({}, dict(native_review=dict(record, attempts=1))):
            with pytest.raises(ValueError, match="native review"):
                issue_audit.bind_previous(tmp_path, stale)
        with pytest.raises(ValueError, match="Conflicting"):
            issue_audit.bind_previous(tmp_path, issue, files={model: "another"})
        (audit / "check.json").write_text(
            json.dumps(dict(proof, unknown=True)), encoding="utf8"
        )
        with pytest.raises(ValueError, match="native review"):
            issue_audit.bind_previous(tmp_path, issue)
        return
    if target not in ("hold", "sweep", "commit", "coverage", "attempts", "status"):
        (tmp_path / target).write_bytes(b"changed after reopen")
    with pytest.raises(ValueError):
        native.issue_audit.certificate(tmp_path)


@pytest.mark.skipif(
    not (os.environ.get("BSA_TEST_REVIT") and os.environ.get("BSA_TEST_PYREVIT")),
    reason="Requires a dedicated Revit host and pinned private batch runner",
)
def test_restore_before_issue_and_confirm_in_second_process(tmp_path, monkeypatch):
    model = dict(
        building="Flow check",
        source="Synthetic",
        attribution="Development",
        use="office",
        storeys=3,
        height_m=12.0,
        outline=[[-9, -6], [9, -6], [9, 6], [6, 6], [6, 5.5], [-9, 5.5], [-9, -6]],
    )
    root = Path(__file__).resolve().parents[1]
    brief = json.loads((root / "benchmarks/plant/brief.json").read_bytes())
    plan = design.plan(model, brief)
    (tmp_path / "plan.json").write_text(
        json.dumps(plan, allow_nan=False), encoding="utf8"
    )
    original = native.revit_batch.start
    calls = []

    def damaged(folder, exe, runner, job, body):
        calls.append(job["model"])
        if len(calls) == 1:
            # Corrupt only this generated document. The reader gets its ordinary
            # role and no copy of author IDs. Neither job receives repair code
            # from the test.
            hook = """        def introduce_faults():
            branches = sorted(k for k,r in JOB['ducts'].items() if r["system"]=="S" and JOB["nodes"][r["b"]]["kind"]=="terminal")
            broken=branches[0]
            zero=JOB["ducts"][branches[1]]["b"]
            c,p=service_faces(doc,ids,"ducts",broken,"b")
            c.DisconnectFrom(p)
            terminal_driver(doc,ids,zero).Set(0.0)
            doc.Regenerate()
        transaction(doc,"Test only, remove a joint and zero a different terminal",introduce_faults)
"""
            anchor = "        restore_job(doc, ids)"
            assert body.count(anchor) == 1
            body = body.replace(anchor, hook + anchor)
        return original(folder, exe, runner, job, body)

    monkeypatch.setattr(native.revit_batch, "start", damaged)
    result, status = native.author(
        model,
        brief,
        plan,
        tmp_path,
        Path(os.environ["BSA_TEST_REVIT"]),
        Path(os.environ["BSA_TEST_PYREVIT"]),
    )
    assert not status and len(calls) == 2 and calls[0] != calls[1]
    fixes = result["placement"]["feedback"]
    assert fixes["attempts"] == 1 and fixes["status"] == "corrected"
    assert sorted(x["action"] for x in fixes["changes"]) == ["bind", "join"]
    assert len({r["owner"] for r in fixes["changes"]}) == 2
    bind = next(r for r in fixes["changes"] if r["action"] == "bind")
    assert bind["before_m3h"] == 0 and bind["target_m3h"] > 0
    proof = json.loads(
        (tmp_path / "NativeReview/check.json").read_text(encoding="utf8")
    )
    assert proof["status"] == "verified" and not proof["design_accepted"]
    assert proof["terminal_routes"] == 24 and proof["checked_ports"] == 4 * len(
        plan["ducts"]
    )
    assert proof["native"]["sha256"] == file_hash(tmp_path / "Air.rvt")
    assert proof["native"]["open_ports"] == 0
    assert proof["native"]["assigned_but_zero_terminal_ports"] == 0
    assert not (tmp_path / "host/Unissued.rvt").exists()
    assert native.issue_audit.certificate(tmp_path)["corrections"] == 2
