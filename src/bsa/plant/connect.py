"""Isolated, source-bound edits to designed duct and pipe connections."""

import os
import shutil
from pathlib import Path
from bsa import revit_batch, revit_services, workspace
from bsa.module_contract import read_json
from bsa.source_refs import file_hash

from . import joints, joint_check
from . import service_capture


def _apply(candidate, work, entries, revit, runner):
    scripts = [
        Path(__file__).with_name(n)
        for n in ("_physical.py", "_junctions.py", "_bend.py", "_join_job.py")
    ]
    receipt = work / "edit.json"
    job = dict(model=str(candidate), output=str(receipt), joints=entries)
    if any("sweep" in j for j in entries):
        templates = (
            Path(os.environ["ProgramData"])
            / "Autodesk"
            / ("RVT " + Path(revit).parent.name.split()[-1])
        )
        family = templates / "Family Templates/English/Metric Mechanical Equipment.rft"
        if not family.is_file():
            raise ValueError("Missing metric fitting template " + str(family))
        job["family"] = str(family)
    body = "\n\n".join(p.read_text(encoding="utf8") for p in scripts)
    proc = revit_batch.start(work / "host", revit, runner, job, body)
    try:
        edits = revit_batch.wait(receipt, proc, timeout=1200)
    finally:
        code = revit_batch.wait_for_exit(proc, timeout=120)
    return edits, dict(
        revit_exit_code=code,
        receipt_sha256=file_hash(receipt),
        writer_sha256={p.name: file_hash(p) for p in scripts},
        families=edits["families"],
        transactions=len(edits["trials"]),
        rolled_back=sum(not trial["committed"] for trial in edits["trials"]),
        committed=len(edits["joined"]),
        secondary=len(edits["secondary"]),
    )


def run(model, intent, out, *, revit, runner):
    model, intent, out = (Path(p).resolve() for p in (model, intent, out))
    if not workspace.intake_output(out) or out.exists():
        raise ValueError("Use a fresh project directory")
    for p, suffix in [(model, ".rvt"), (intent, ".json")]:
        if not workspace.allowed(p) or not p.is_file() or p.suffix.lower() != suffix:
            raise ValueError("Use an existing project RVT and JSON joint design")
    source, inputs = file_hash(model), file_hash(intent)
    requests = joints.validate(read_json(intent), source)
    out.mkdir(parents=True)
    saved = out / "Intent.json"
    shutil.copyfile(intent, saved)
    record = dict(
        schema="bsa.connect-hvac/1",
        status="review",
        source_sha256=source,
        intent_sha256=inputs,
        requested=len(requests),
        design_accepted=False,
        verified=0,
        scope="Only the requested physical joints. Verify system duties, fit, clearance, losses, product approval, warnings and documentation separately.",
    )
    try:
        before, first = service_capture.observe(
            revit_services.observe, model, out / "before", revit, runner
        )
        record["before"] = before
        plan = joints.compile_plan(first, requests)
        path = out / "plan.json"
        revit_services.write(path, plan)
        record.update(
            plan_sha256=file_hash(path),
            preflight_holds=len(plan["holds"]),
            kinds=plan["kinds"],
        )
        if not plan["joints"]:
            raise ValueError("No eligible joints. Inspect plan.json.")
        work = out / "work"
        work.mkdir()
        candidate = work / "Working.rvt"
        shutil.copyfile(model, candidate)
        if (
            before["sha256"] != source
            or file_hash(candidate) != source
            or file_hash(model) != source
            or file_hash(intent) != inputs
            or file_hash(saved) != inputs
        ):
            raise ValueError("Model or input changed before fitting installation")
        edits, record["writer"] = _apply(candidate, work, plan["joints"], revit, runner)
        record["native_holds"] = len(edits["holds"])
        after, last = service_capture.observe(
            revit_services.observe, candidate, out / "after", revit, runner
        )
        record["after"] = after
        review = joint_check.compare(first, last, plan, edits)
        moved = {mark for r in plan["joints"] if "offset" in r for mark in r["members"]}
        record["offset_pairs"] = sum("offset" in r for r in plan["joints"]) // 2
        if moved:
            path_after = out / "after" / after["interference_file"]
            if file_hash(path_after) != after["interference_sha256"]:
                raise ValueError("Changed interference evidence")
            hits = read_json(path_after)
            applied = {
                k for r in review["verified"] for k in r["members"] if k in moved
            }
            for hit in hits["overlaps"]:
                if applied.intersection(hit["marks"]):
                    review["faults"].append(
                        dict(reason="Revised run intersects a service", hit=hit)
                    )
            for row in hits["skipped"]:
                if row["mark"] in applied:
                    review["faults"].append(
                        dict(reason="Revised run was not checked", run=row)
                    )
        audit = out / "connections.json"
        revit_services.write(audit, review)
        record.update(
            audit_sha256=file_hash(audit),
            verified=len(review["verified"]),
            faults=len(review["faults"]),
            changed_display_flows=review["changed_display_flows"],
        )
        if (
            file_hash(model) != source
            or file_hash(intent) != inputs
            or file_hash(saved) != inputs
            or file_hash(path) != record["plan_sha256"]
            or file_hash(candidate) != after["sha256"]
            or file_hash(work / "edit.json") != record["writer"]["receipt_sha256"]
            or any(
                file_hash(out / k / "services.json") != record[k]["capture_sha256"]
                for k in ("before", "after")
            )
        ):
            raise ValueError(
                "Source, evidence or candidate changed during native review"
            )
        if not review["faults"] and record["verified"]:
            record["reviewed_sha256"] = after["sha256"]
        if review["faults"] or record["verified"] != len(requests):
            raise ValueError(
                "Incomplete or changed connections. Inspect plan.json, work/edit.json and connections.json."
            )
        candidate.rename(out / "Connected.rvt")
        record.update(
            status="connected", model="Connected.rvt", model_sha256=after["sha256"]
        )
    except ValueError as error:
        record["reason"] = str(error)
    revit_services.write(out / "connect.json", record)
    return record
