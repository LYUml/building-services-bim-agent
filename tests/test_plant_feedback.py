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
    revit_services.write(audit / "services.json", dict(elements=[]))
    meta = dict(
        sha256=file_hash(model),
        capture_sha256=file_hash(audit / "services.json"),
        physical_pairs=9 if target == "sweep" else 10,
        ports=20,
        traced_to_equipment=2,
        condensate_routes=0,
        revit_exit_code=0,
        skipped_runs=0,
        straight_overlaps=0,
        straight_runs_checked=5,
    )
    graph = dict(
        reciprocal_pairs=10, paths=[{}, {}], faults=[], pending=[],
        condensate=dict(
            faults=[], pending=[], routes=[], warning_leads=[],
            ambiguous_ports=0, untraced_ports=0,
        ),
    )
    for key, name, values in (
        ("paths", "physical-paths.json", graph),
        ("interference", "service-intersections.json", dict(overlaps=[], skipped=[], checked=5)),
        ("warning", "warnings.json", dict(warnings=[])),
    ):
        p = audit / name
        revit_services.write(p, dict(capture_sha256=meta["capture_sha256"], **values))
        meta[key + "_file"] = name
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
        for stale in (
            {},
            dict(native_review=dict(record, attempts=1)),
            dict(native_review=dict(record, condensate_routes=False)),
        ):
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


@pytest.fixture
def recorded_issue(issue_graph, tmp_path, monkeypatch):
    """Replace only the external process. Use the ordinary writer for every report."""
    from bsa import revit_batch, revit_services
    from bsa.plant import issue_audit

    plan, capture, items, _ = issue_graph
    capture.update(
        revit_build="fixture", schema="reopened-services/1",
        warnings=[dict(ids=[], message="test warning")],
    )
    for index, table in enumerate(capture["air_tables"], 100):
        table.update(id=index, columns={"flow": 1})
    for mark, item in items.items():
        if mark in plan["ducts"]:
            run = plan["ducts"][mark]
            item.update(native_class="Duct", diameter_mm=run["mm"], axis_m=[run["start"], run["end"]])
        else:
            item.update(native_class="FamilyInstance")

    def wait(path, proc, *, timeout):
        revit_services.write(path, capture)
        return capture

    monkeypatch.setattr(revit_batch, "start", lambda *args: object())
    monkeypatch.setattr(revit_batch, "wait", wait)
    monkeypatch.setattr(revit_batch, "wait_for_exit", lambda proc, timeout: 0)
    model = tmp_path / "Air.rvt"
    model.write_bytes(b"synthetic model")
    source = tmp_path / "plan.json"
    revit_services.write(source, plan)
    feedback = dict(status="unchanged", changes=[], attempts=0, checked_joints=4)
    revit_services.write(tmp_path / "reopened.json", dict(placement=dict(feedback=feedback)))
    audit = tmp_path / "NativeReview"
    issue_audit.run(plan, model, audit, None, Path(__file__), source=file_hash(source))
    return audit


@pytest.mark.parametrize(
    "fault",
    [
        "none", "exit", "false exit", "overlaps", "skipped", "pairs", "ports",
        "routes", "drains", "cells", "foreign paths", "foreign warning",
        "foreign interference", "foreign airflow_cells", "missing warning",
        "alias", "unresolved graph", "unfinished drain", "bool counter",
    ],
)
def test_rehashed_native_reports_must_still_agree(recorded_issue, fault):
    from bsa.plant.review_evidence import certificate

    audit = recorded_issue
    path = audit / "check.json"
    receipt = json.loads(path.read_bytes())
    meta = receipt["native"]
    if fault == "none":
        files = {}
        record = certificate(audit.parent, files=files)
        assert len(files) == 9
        assert record["checked_ports"] == 8 and record["terminal_routes"] == 2
        return
    if fault in ("exit", "false exit"):
        meta["revit_exit_code"] = 1 if fault == "exit" else False
    elif fault == "alias":
        meta["paths_file"] = "different.json"
    elif fault == "missing warning":
        del meta["warning_file"], meta["warning_sha256"]
    elif fault == "ports":
        meta["ports"] += 2
    elif fault == "routes":
        receipt["terminal_routes"] -= 1
    elif fault == "drains":
        receipt["condensate_routes"] += 1
    elif fault == "cells":
        receipt["flow_cells"]["DuctTerminal"] += 1
    elif fault == "bool counter":
        receipt["condensate_routes"] = False
    else:
        role = "interference" if fault in ("overlaps", "skipped") else "paths"
        if fault.startswith("foreign "):
            role = fault.split()[1]
        report = audit / meta[role + "_file"]
        data = json.loads(report.read_bytes())
        if fault.startswith("foreign "):
            data["capture_sha256"] = "0" * 64
        elif fault in ("overlaps", "skipped"):
            data[fault].append({"id": 123})
        elif fault == "pairs":
            data["reciprocal_pairs"] -= 1
        elif fault == "unresolved graph":
            data["pending"].append({"id": 123})
        elif fault == "unfinished drain":
            data["condensate"]["untraced_ports"] += 1
        else:
            pytest.fail(fault)
        report.write_text(json.dumps(data), encoding="utf8")
        meta[role + "_sha256"] = file_hash(report)
    path.write_text(json.dumps(receipt), encoding="utf8")
    with pytest.raises(ValueError):
        certificate(audit.parent)


@pytest.mark.parametrize("text", ['{"x": 1, "x": 2}', '{"q": NaN}', '{"q": 1e999}', '[]'])
def test_native_inventory_must_be_a_strict_object(tmp_path, text):
    from bsa.plant import service_capture

    path = tmp_path / "services.json"
    path.write_text(text, encoding="utf8")
    with pytest.raises(ValueError):
        service_capture.read(path, file_hash(path))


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
