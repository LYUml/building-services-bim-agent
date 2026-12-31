"""Read-only reconstruction from original IFC, frozen brief and saved host evidence."""

import io
import json
from pathlib import Path

from pypdf import PdfReader
from bsa import workspace
from bsa.roomair import energy
from . import (
    banks,
    bank_annual,
    bank_control,
    bank_feedback,
    bank_result,
    bank_issue,
    bank_report,
    bank_sheet,
    system_choice,
)
from bsa.issue_files import digest


def same(a, b, reason):
    if a != b:
        raise ValueError("Shared issue mismatch at " + reason)


def check_json(path, derived):
    saved = json.loads(path.read_text(encoding="utf-8-sig"))
    same(saved, json.loads(json.dumps(derived, allow_nan=False)), path.name)


def inside(root, *, evidence=None):
    root = Path(root).resolve()
    if not workspace.allowed(root) or not root.is_dir():
        raise ValueError("Use the unchanged shared project issue directory")

    def safe(path):
        if not path.resolve().is_relative_to(root) or not path.is_file():
            raise ValueError("Missing or external evidence " + path.name)
        if evidence is not None and path not in evidence:
            evidence[path] = digest(path)
        return path

    return root, safe


def simulation(d, rooms, units, b, safe):
    from . import bank_domains

    if bank_domains.enabled(b["simulation"]):
        return bank_domains.replay(d, rooms, units, b, safe)
    return single(d, rooms, units, b, safe)


def single(d, rooms, units, b, safe, *, hourly=None):
    bank_annual.validate(b)
    proof = json.loads(safe(d / "proof.json").read_text())
    done = json.loads(safe(d / "completion.json").read_text())
    same(proof["version"], energy.VERSION, "simulation version")
    same(done["engine_sha256"], proof["engine"], "engine")
    same(done["completion_verified"], True, "completion")
    same(proof["status"], done["status"], "completion status")
    for name in (
        "model.idf",
        "climate.epw",
        "balance.json",
        "completion.json",
        "eplusout.sql",
        "eplusout.err",
    ):
        same(digest(safe(d / name)), proof["sha256"][name], name)
    for name in ("engine.log", "eplusout.end", "eplusout.sql", "eplusout.err"):
        same(digest(safe(d / name)), done["artifacts"][name], "engine record " + name)
    site = energy.weather(d / "climate.epw", b)
    same(
        (d / "model.idf").read_text(encoding="ascii"),
        bank_control.model(rooms, units, b, site),
        "simulation input",
    )
    data = bank_annual.review(d, rooms, units, b, hourly=hourly)
    check_json(d / "balance.json", data)
    return data


def report_text(path):
    return [" ".join(p.extract_text().split()) for p in PdfReader(path).pages]


def run(model, brief, issued, *, revise_from=None, evidence=None):
    from . import bank_revision

    d, safe = inside(issued, evidence=evidence)
    issue = json.loads(safe(d / "issue.json").read_text())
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
        bank_revision.previous(model, revise_from, d, b)
        if revise_from is not None
        else None
    )
    from . import bank_response

    anchor = bank_revision.replay_basis(d, issue, m, prior, safe)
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
    a = bank_issue.physical_model(m, level, plan, b)
    if "native_review" in issue or (d / "NativeReview").is_dir():
        from . import issue_audit

        proof = issue_audit.certificate(d)
        same(proof, issue.get("native_review"), "independent native review")
        observed = issue_audit.verify(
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
        from .native import room_controls

        verify_issue(a, receipt)
        room_controls(a, receipt)
    live = bank_issue.audit(m, b, a, plan, receipt)
    for key in ("checked", "traced", "openings"):
        same(live[key], issue[key], key)
    sheets = {"M-101": bank_sheet.floor, "M-501": bank_sheet.section}
    if "condensate" in live:
        from . import bank_drain

        sheets.update(bank_drain.sheets(live))
    from . import bank_dx, bank_dx_sheet

    sheets.update(bank_dx_sheet.sheets(live))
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
        sheets["M-601"] = bank_sheet.controls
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
    from . import bank_field, bank_schematic

    if (
        "AirTest" in hashes
        or "measurement_plan" in issue
        or (d / bank_field.FILE).exists()
    ):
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
        sheets.update(bank_schematic.sheets(live))
    from . import bank_exhaust_sheet

    sheets.update(bank_exhaust_sheet.sheets(live))
    delta = bank_revision.check_previous(d, issue, m, live, prior)
    if delta:
        live["revision"] = delta
        details.update(
            revision=bank_revision.summary(delta), previous_replayed=bool(prior)
        )
    same([r["sheet"] for r in issue["sheets"]], list(sheets), "sheet set")
    count = 0
    for row in issue["sheets"]:
        name = row["sheet"]
        doc = sheets[name](m, level, live)
        check_json(safe(d / (name + ".json")), doc)
        path = d / name
        same(row["reopened"], True, name + " status")
        plot = row["plot"]
        same(plot["dwg_unchanged"], True, name + " plot")
        same(plot["pdf_reference_pass"], True, name + " scale check")
        same(plot["scale_denominator"], doc["sheet"]["scale"], name + " denominator")
        same(digest(safe(path / "Drawing.dwg")), hashes[name], name + " native drawing")
        same(
            digest(safe(path / "Drawing.pdf")), plot["pdf_sha256"], name + " plot file"
        )
        export = safe(path / "reopened/source-export.dxf")
        same(bank_sheet.verify(doc, export), row["text_count"], name + " text")
        count += row["text_count"]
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
        bank_revision.verify_basis(prior)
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
