"""Read-only reconstruction from original IFC, frozen brief and saved host evidence."""

import io
import json
import re

from pypdf import PdfReader
from . import (
    banks,
    bank_annual,
    bank_case,
    bank_feedback,
    bank_result,
    bank_physical,
    bank_basis,
    bank_changes,
    bank_report,
    bank_sheet,
    native_checks,
    review_evidence,
    system_choice,
)
from bsa.issue_files import digest
from bsa.project_inputs import load_json
from .bank_evidence import (
    same as same,
    check_json as check_json,
    inside as inside,
)


simulation = bank_annual.replay
single = bank_case.replay


def report_text(path):
    return [" ".join(p.extract_text().split()) for p in PdfReader(path).pages]


def sheet_set(live, *, simulated, measured):
    """Use the same ordered drawing register for issuing, replay and baseline checks."""
    from . import bank_drain, bank_dx_sheet, bank_schematic, bank_exhaust_sheet

    sheets = {"M-101": bank_sheet.floor, "M-501": bank_sheet.section}

    def extend(batch):
        overlap = sheets.keys() & batch.keys()
        if overlap:
            raise ValueError("Duplicate shared drawing numbers: " + ", ".join(sorted(overlap)))
        sheets.update(batch)

    extend(bank_drain.sheets(live))
    extend(bank_dx_sheet.sheets(live))
    if simulated:
        extend({"M-601": bank_sheet.controls})
    if measured:
        extend(bank_schematic.sheets(live))
    extend(bank_exhaust_sheet.sheets(live))
    return sheets


def previous(model, folder, destination, brief):
    basis, saved, root = bank_basis.bind_previous(
        model, folder, destination, brief, sheet_set=sheet_set
    )
    run(model, saved, root, evidence=basis["files"])
    bank_basis.verify_basis(basis)
    return basis


def run(model, brief, issued, *, revise_from=None, evidence=None):
    d, safe = inside(issued, evidence=evidence)
    issue = load_json(safe(d / "issue.json"))
    hashes = issue["sha256"]
    if (d / "inputs").exists():
        same(digest(safe(d / "inputs/brief.json")), hashes["Brief"], "stored brief")
    same(issue["revit_exit"], 0, "Revit exit")
    same(issue["host_warnings"], [], "host warnings")
    same(issue["construction_approved"], False, "approval")
    same(issue["measured_airflow"], False, "airflow evidence")
    for key, name in (
        ("Revit", "Air.rvt"),
        ("Readback", "reopened.json"),
        ("Duties", "performance.json"),
        ("Proposal", "plan.json"),
    ):
        same(digest(safe(d / name)), hashes[key], name)
    same(digest(safe(d / "Performance.pdf")), issue["report_sha256"], "report")
    m, level, b, inputs = banks.load_source(model, brief)
    choice = system_choice.summary(m)
    same(issue.get("system_choice"), choice.get("system_choice"), "system choice")
    same(inputs, [hashes["Model"], hashes["Brief"]], "original source")
    prior = (
        previous(model, revise_from, d, b)
        if revise_from is not None
        else None
    )
    from . import bank_response

    anchor = bank_basis.replay_basis(d, issue, m, prior, safe)
    plan = bank_response.initial_plan(m, b, inputs, anchor)
    simulated = "simulation" in b
    if simulated:
        folder = d / "study"
        trials = {}

        def replay(path, candidate):
            check_json(safe(path), candidate)
            trials[path.stem] = simulation(
                path.with_suffix(""), m["zones"], candidate["banks"], b, safe
            )
            return trials[path.stem]

        prior_record = json.loads(
            safe(folder / "comparison.json").read_text(encoding="utf8")
        )
        policy = prior_record.get("revision_trials", {}).get("policy")
        plan, record = bank_feedback.compare(
            m,
            b,
            inputs,
            plan,
            folder,
            review=replay,
            legacy="search_policy" not in prior_record,
            protect_routes=policy in {"shared-revision/2", "shared-revision/3"},
            refine=policy == "shared-revision/3",
            review_margins="pressure_study" in prior_record,
            bounded_margins="search_pa" in prior_record.get("pressure_study", {}),
            review_contact="wet_hold_h" in prior_record,
            review_prestart="prestart_study" in prior_record,
            review_intake="intake_study" in prior_record,
            review_register="control_register"
            in prior_record.get("revision_trials", {}),
            basis=anchor,
        )
        same(
            digest(safe(folder / "comparison.json")),
            issue["comparison_sha256"],
            "trials",
        )
        check_json(folder / "comparison.json", record)
        same(record["selected"], issue["selected"], "selection")
        if plan is None:
            raise ValueError("Unqualified annual proposal")
    check_json(d / "plan.json", plan)
    receipt = json.loads((d / "reopened.json").read_text())
    a = bank_physical.physical_model(m, level, plan, b)
    if "native_review" in issue or (d / "NativeReview").is_dir():
        proof = review_evidence.certificate(d)
        same(proof, issue.get("native_review"), "independent native review")
        observed = native_checks.verify(
            a,
            json.loads(safe(d / "NativeReview/services.json").read_bytes()),
            json.loads(safe(d / "NativeReview/physical-paths.json").read_bytes()),
            legacy_remarks="room_remarks" not in proof,
        )
        note = json.loads(safe(d / "NativeReview/check.json").read_bytes())
        for field, value in observed.items():
            same(note[field], value, field)
    if "air_tables" in receipt:
        from .air_tables import verify_issue

        verify_issue(a, receipt)
        native_checks.room_controls(a, receipt)
    live = bank_physical.audit(m, b, a, plan, receipt)
    for key in ("checked", "traced", "openings"):
        same(live[key], issue[key], key)
    from . import bank_dx, bank_drain

    same(
        issue.get("heat_rejection"),
        bank_dx.summary(live).get("heat_rejection"),
        "outdoor service summary",
    )
    details = {}
    if simulated:
        same(
            digest(safe(d / "annual/proof.json")),
            issue["annual_proof"],
            "reopened annual run",
        )
        result = simulation(d / "annual", m["zones"], live["banks"], b, safe)
        bank_result.check_replay(result, plan, record)
        bank_result.check_rooms(trials[record["selected"]], result)
        live.update(annual=result, comparison=record)
        if "separate_exhaust" in live:
            from . import bank_exhaust

            bank_exhaust.reconcile(live)
        if "condensate" in live:
            bank_drain.compare_annual(live, b)
        details = dict(
            selected=record["selected"],
            simulations=1
            + sum(v["status"] != "infeasible" for v in record["attempts"].values()),
            annual=bank_result.decision(plan, result),
        )
        if "weather_review" in issue:
            from . import bank_weather

            live["weather_review"] = bank_weather.calculate(m, b, live, d / "annual")
            details["weather_review"] = bank_weather.summary(live["weather_review"])
            same(issue["weather_review"], details["weather_review"], "station exposure")
    from . import bank_exhaust

    same(
        issue.get("separate_exhaust"),
        bank_exhaust.summary(live).get("separate_exhaust"),
        "separate ventilation summary",
    )
    check_json(d / "performance.json", live)
    from . import bank_field

    measured = (
        "AirTest" in hashes
        or "measurement_plan" in issue
        or (d / bank_field.FILE).exists()
    )
    if measured:
        path = safe(d / bank_field.FILE)
        same(digest(path), hashes.get("AirTest"), "measurement plan hash")
        plan_data = bank_field.measurement_plan(m, live, receipt, hashes)
        check_json(path, plan_data)
        details["measurement_plan"] = bank_field.summary(plan_data)
        same(
            issue.get("measurement_plan"),
            details["measurement_plan"],
            "measurement stations",
        )
        live["measurement_plan"] = plan_data
    sheets = sheet_set(live, simulated=simulated, measured=measured)
    delta = bank_basis.check_previous(d, issue, m, live, prior)
    if delta:
        live["revision"] = delta
        details.update(
            revision=bank_changes.summary(delta), previous_replayed=bool(prior)
        )
    same([r["sheet"] for r in issue["sheets"]], list(sheets), "sheet set")
    same({s for s in hashes if re.fullmatch("M-[0-9]{3}", s)}, set(sheets), "drawing hashes")
    count = 0
    for row in issue["sheets"]:
        name = row["sheet"]
        doc = sheets[name](m, level, live)
        count += bank_sheet.replay(d, safe, doc, row, hashes[name])
    reconstructed = io.BytesIO()
    same(
        bank_report.publish(reconstructed, m, b, plan, live, hashes),
        issue["pages"],
        "report pages",
    )
    same(
        report_text(reconstructed),
        report_text(d / "Performance.pdf"),
        "performance report text",
    )
    if prior:
        bank_basis.verify_basis(prior)
    return dict(
        status="previous_required" if delta and not prior else "replayed",
        checked=live["checked"],
        traced=live["traced"],
        openings=live["openings"],
        sheets=list(sheets),
        drawing_texts=count,
        report_pages=issue["pages"],
        **choice,
        **details,
        new_host_run=False,
        visual_review=issue["visual_review"],
        construction_approved=False,
        measured_airflow=False,
    )
