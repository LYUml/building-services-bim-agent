"""Regenerate native terminal setpoints from a hash-bound project schedule."""

import shutil
from pathlib import Path

from bsa import revit_batch, revit_services, workspace
from bsa.module_contract import read_json
from bsa.source_refs import file_hash
from . import air_duties, air_tables, continuity


def _observe(model, directory, revit, runner):
    directory.mkdir()
    meta = revit_services.observe(model, directory, revit, runner)
    path = directory / "services.json"
    capture = read_json(path)
    if meta["capture_sha256"] != file_hash(path):
        raise ValueError("Native capture changed")
    return meta, capture


def _write(model, work, targets, revit, runner, *, comments):
    scripts = [
        Path(__file__).with_name(name) for name in ("_preset.py", "_reconcile.py")
    ]
    body = "\n\n".join(path.read_text(encoding="utf8") for path in scripts)
    receipt = work / "edits.json"
    job = dict(
        model=str(model),
        output=str(receipt),
        targets=targets,
        comments=comments,
        duty_tolerance_m3h=continuity.DUTY_TOLERANCE,
    )
    proc = revit_batch.start(work / "host", revit, runner, job, body)
    try:
        changes = revit_batch.wait(receipt, proc)
    finally:
        exit_code = revit_batch.wait_for_exit(proc, timeout=120)
    if changes["instances"] != len(targets) or changes["comments"] != len(comments):
        raise ValueError("Terminal edit count does not match schedule")
    return dict(
        revit_exit_code=exit_code,
        receipt_sha256=file_hash(receipt),
        writer_sha256={p.name: file_hash(p) for p in scripts},
        families=len(changes["families"]),
        comments=changes["comments"],
        reloaded=sum(f["reloaded"] for f in changes["families"]),
    )


def run(model, duties, out, *, revit, runner):
    model, duties, out = (Path(p).resolve() for p in (model, duties, out))
    if not workspace.intake_output(out) or out.exists():
        raise ValueError("Use a fresh project directory")
    for path, suffix in ((model, ".rvt"), (duties, ".json")):
        if (
            not workspace.allowed(path)
            or path.suffix.lower() != suffix
            or not path.is_file()
        ):
            raise ValueError("Use existing project RVT and JSON duties")
    original, inputs = file_hash(model), file_hash(duties)
    data = read_json(duties)
    rows = air_duties.schedule(data, original)
    out.mkdir(parents=True)
    schedule = out / "Duties.json"
    shutil.copyfile(duties, schedule)
    balances = air_duties.equipment_balances(rows)
    resolved = out / "resolved.json"
    revit_services.write(
        resolved,
        dict(duties_sha256=inputs, terminals=list(rows.values()), equipment=balances),
    )
    record = dict(
        schema="bsa.reconcile-airflow/1",
        status="review",
        source_sha256=original,
        duties_sha256=inputs,
        resolved_sha256=file_hash(resolved),
        calculated_duties=sum("sum_of" in row for row in rows.values()),
        incomplete_boundaries=sum(b["status"] == "unverified" for b in balances),
        terminals=len(rows),
        design_accepted=False,
        scope="Revit model airflow only. Review host warnings, controls, measured delivery, drawings, comments, equipment capacity and pressure separately.",
    )
    try:
        unbalanced = [b["mark"] for b in balances if b["status"] == "review"]
        if unbalanced:
            raise ValueError(
                "Scheduled inlet and outlet volumes disagree for "
                + ", ".join(unbalanced)
                + ". Check resolved.json and the design basis before editing."
            )
        before, first = _observe(model, out / "before", revit, runner)
        record["before"] = before
        if (
            before["sha256"] != original
            or file_hash(schedule) != inputs
            or file_hash(duties) != inputs
        ):
            raise ValueError("Design inputs changed before family edit")
        plan = air_duties.plan(first, rows)
        comments, pending = air_tables.comment_changes(
            first, plan, data.get("design_comments", [])
        )
        revit_services.write(
            out / "comments.json", dict(updates=comments, pending=pending)
        )
        record["comment_review"] = len(pending)
        work = out / "work"
        work.mkdir()
        candidate = work / "Candidate.rvt"
        shutil.copyfile(model, candidate)
        if file_hash(candidate) != original:
            raise ValueError("Working RVT is stale")
        record["edits"] = _write(
            candidate, work, plan["instances"], revit, runner, comments=comments
        )
        after, second = _observe(candidate, out / "after", revit, runner)
        record["after"] = after
        proof = air_duties.audit(first, second, rows, edits=comments)
        proof["schedules"] = air_tables.compare_tables(
            first, second, plan["targets"], comments
        )
        record["schedules"] = proof["schedules"]
        readings = out / "air-duties.json"
        revit_services.write(readings, proof)
        record.update(
            evidence_sha256=file_hash(readings),
            problems=len(proof["problems"]),
            other_findings=len(proof["other_findings"]),
            traced=len(proof["paths"]),
            systems=plan["systems"],
            checked_ports=len(proof["ports"]),
            max_error_lps=max(
                (
                    abs(x["delta_lps"])
                    for x in proof["ports"]
                    if x["delta_lps"] is not None
                ),
                default=None,
            ),
        )
        if proof["problems"]:
            raise ValueError(
                "Reopened air evidence disagrees with design. See air-duties.json"
            )
        if (
            file_hash(model) != original
            or file_hash(duties) != inputs
            or file_hash(schedule) != inputs
            or file_hash(resolved) != record["resolved_sha256"]
            or file_hash(candidate) != after["sha256"]
            or any(
                file_hash(out / k / "services.json") != record[k]["capture_sha256"]
                for k in ("before", "after")
            )
        ):
            raise ValueError(
                "Source, capture or candidate changed during reconciliation"
            )
        candidate.rename(out / "Air.rvt")
        record.update(
            status="reconciled", model="Air.rvt", model_sha256=after["sha256"]
        )
    except ValueError as error:
        record["reason"] = str(error)
    revit_services.write(out / "reconcile.json", record)
    return record
