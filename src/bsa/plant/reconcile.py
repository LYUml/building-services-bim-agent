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


def _write(model, work, targets, revit, runner, *, comments, drains=None):
    files = ["_preset.py"]
    if drains:
        files.extend(["_drain_fields.py", "_drain_write.py"])
    scripts = [Path(__file__).with_name(name) for name in files + ["_reconcile.py"]]
    body = "\n\n".join(path.read_text(encoding="utf8") for path in scripts)
    receipt = work / "edits.json"
    job = dict(
        model=str(model),
        output=str(receipt),
        targets=targets,
        comments=comments,
        drains=drains,
        duty_tolerance_m3h=continuity.DUTY_TOLERANCE,
    )
    proc = revit_batch.start(work / "host", revit, runner, job, body)
    try:
        changes = revit_batch.wait(receipt, proc)
    finally:
        exit_code = revit_batch.wait_for_exit(proc, timeout=120)
    if changes["instances"] != len(targets) or changes["comments"] != len(comments):
        raise ValueError("Terminal edit count does not match schedule")
    if drains and changes["drains"]["instances"] != len(drains):
        raise ValueError("Drain edit count differs from approved sizing flows")
    return dict(
        revit_exit_code=exit_code,
        drains=changes.get("drains"),
        receipt_sha256=file_hash(receipt),
        writer_sha256={p.name: file_hash(p) for p in scripts},
        families=len(changes["families"]),
        comments=changes["comments"],
        reloaded=sum(f["reloaded"] for f in changes["families"]),
    )


def run(model, duties, out, *, revit, runner, autocad=None):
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
    if "condensate" in data:
        from . import drain_duties

        drain_duties.validate(data["condensate"], rows)
    if "pressure" in data:
        from . import air_pressure

        air_pressure.validate(data["pressure"])
    if (
        ("pressure" in data or "condensate" in data)
        and autocad
        and (
            Path(autocad).name.lower() != "accoreconsole.exe"
            or not Path(autocad).is_file()
        )
    ):
        raise ValueError("Mechanical registers need AutoCAD Core Console")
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
        drain_options = {}
        if "condensate" in data:
            proposed = drain_duties.plan(
                first, data["condensate"], rows, observed=False
            )
            plan_file = out / "drain-plan.json"
            revit_services.write(plan_file, proposed)
            record["drain_plan_sha256"] = file_hash(plan_file)
            if not proposed["sufficient"]:
                raise ValueError(
                    "Insufficient drain capacity. Inspect drain-plan.json before editing."
                )
            drain_options["drains"] = [
                dict(uid=r["uid"], sizing_lph=r["sizing_lph"])
                for r in proposed["branches"]
            ]
        scheduled = None
        if "pressure" in data:
            basis = data["pressure"]
            scheduled = air_pressure.evaluate(first, plan, rows, basis, observed=False)
            path = out / "pressure-plan.json"
            revit_services.write(path, scheduled)
            record["pressure_plan_sha256"] = file_hash(path)
            if not scheduled["supported"]:
                raise ValueError(
                    "Fan or duct limit. Inspect pressure-plan.json before changing the design."
                )
            try:
                initial = air_pressure.evaluate(first, plan, rows, basis, observed=True)
            except ValueError as error:
                initial = dict(unavailable=str(error))
        comments, pending = air_tables.comment_changes(
            first, plan, data.get("design_comments", []), pressure=scheduled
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
            candidate,
            work,
            plan["instances"],
            revit,
            runner,
            comments=comments,
            **drain_options,
        )
        after, second = _observe(candidate, out / "after", revit, runner)
        record["after"] = after
        allowed = None
        if drain_options:
            final = drain_duties.plan(
                second,
                data["condensate"],
                rows,
                observed=True,
                warnings=revit_services.warning_locations(second)["warnings"],
            )
            allowed = drain_duties.verified_changes(
                first, second, proposed, final, record["edits"]["drains"]["schedule_id"]
            )
            receipt = out / "drainage.json"
            revit_services.write(
                receipt,
                dict(
                    design_sha256=inputs,
                    model_sha256=after["sha256"],
                    capture_sha256=after["capture_sha256"],
                    **final,
                ),
            )
            record.update(
                drainage_sha256=file_hash(receipt),
                drain_sources=len(final["branches"]),
                drain_ports=len(allowed["ports"]),
                pending_drain_loads=len(final["missing_loads"]),
                unavailable_drain_totals=len(final["unavailable_totals"]),
            )
        proof = air_duties.audit(first, second, rows, edits=comments, drains=allowed)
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
        if scheduled:
            measured_plan = air_duties.plan(second, rows)
            live = air_pressure.evaluate(
                second, measured_plan, rows, basis, observed=True
            )
            path = out / "pressure.json"
            revit_services.write(
                path,
                dict(
                    before=initial,
                    after=live,
                    design_sha256=inputs,
                    model_sha256=after["sha256"],
                    capture_sha256=after["capture_sha256"],
                ),
            )
            record["pressure_sha256"] = file_hash(path)
            air_pressure.compare(scheduled, live)
            for edit in comments:
                mark = edit["mark"]
                if mark in live["equipment"] and air_tables.PRESSURE.search(
                    edit["after"]
                ):
                    if (
                        air_tables.pressure_text(edit["after"], live["equipment"][mark])
                        != edit["after"]
                    ):
                        raise ValueError(
                            mark
                            + " / pressure annotation differs from reopened calculation"
                        )
            record["ventilation_units_checked"] = len(live["equipment"])
        if scheduled or drain_options:
            from . import air_report

            packet = (
                read_json(path)
                if scheduled
                else dict(before={}, after=dict(equipment={}))
            )
            drainage = read_json(receipt) if drain_options else None
            report = out / "Performance.pdf"
            record["report_pages"] = air_report.publish(
                report, packet, record, drainage=drainage
            )
            record["report_sha256"] = file_hash(report)
            record["register"] = "AutoCAD unavailable"
            if autocad:
                from . import air_register

                record["register"] = air_register.publish_drawings(
                    out, packet, autocad, drainage=drainage
                )
            if (
                scheduled
                and (
                    record["pressure_sha256"] != file_hash(path)
                    or record["pressure_plan_sha256"]
                    != file_hash(out / "pressure-plan.json")
                )
                or record["report_sha256"] != file_hash(report)
            ):
                raise ValueError(
                    "Mechanical evidence changed while issuing the register"
                )
            record["scope"] = (
                "Reopened design flows and declared sizing checks only. Review unreachable totals, missing loads, product ratings, installation, plots and measured operation separately."
            )
        if (
            file_hash(model) != original
            or drain_options
            and (
                file_hash(receipt) != record["drainage_sha256"]
                or file_hash(plan_file) != record["drain_plan_sha256"]
            )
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
