"""Reissue and verify a shared-air IFC proposal from the original design inputs."""

from .bank_space import context, openings as openings, additional_rooms as additional_rooms
from .bank_physical import audit as audit, physical_model as _physical_model
from . import system_choice, bank_drain, bank_dx, bank_exhaust


def physical_model(model, level, plan, brief):
    """Apply the issue's room context to the shared physical projection."""
    return _physical_model(model, level, plan, brief, build_context=context)


def run(
    model,
    brief,
    out,
    *,
    proposal,
    revit,
    runner,
    autocad,
    weather=None,
    revise_from=None,
):
    import json
    from pathlib import Path
    from bsa import drawing_document, workspace
    from . import bank_sheet, bank_report, banks, native, bank_revision, bank_response
    from bsa.issue_files import digest, save

    m, level, b, hashes, d = banks.inputs(model, brief, out)
    basis = None
    if revise_from is not None:
        if not weather or "simulation" not in b or proposal is not None:
            raise ValueError(
                "Revise directly from the shared issue with project weather and no overriding proposal"
            )
        basis = bank_revision.previous(model, revise_from, d, b)
    anchor = bank_revision.anchor(m, basis) if basis else None
    design = bank_response.initial_plan(m, b, hashes, anchor)
    simulated = "simulation" in b or weather is not None
    if simulated:
        from . import bank_feedback

        exe = bank_feedback.prepare(b, weather)
        study = d / "study"
        design, record = bank_feedback.compare(
            m,
            b,
            hashes,
            design,
            study,
            weather,
            exe,
            basis=anchor,
        )
        if design is None:
            if basis:
                bank_revision.verify_basis(basis)
            return bank_feedback.hold(study)
        if list(map(digest, (model, brief))) != hashes:
            raise ValueError("Design inputs changed before authoring")
    if proposal:
        if not workspace.allowed(proposal):
            raise ValueError("Select the original shared air proposal")
        old = json.loads(Path(proposal).read_text(encoding="utf-8-sig"))
        if old != json.loads(json.dumps(design, allow_nan=False)):
            raise ValueError("Shared air proposal or project inputs changed")
    a = physical_model(m, level, design, b)
    if basis:
        bank_revision.verify_basis(basis)
    if not simulated:
        d.mkdir(parents=True, exist_ok=False)
    (d / "inputs").mkdir()
    frozen_brief = d / "inputs/brief.json"
    with frozen_brief.open("xb") as target:
        target.write(Path(brief).read_bytes())
    if digest(frozen_brief) != hashes[1]:
        raise ValueError("Changed shared issue brief before native authoring")
    save(d / "plan.json", design)
    receipt, status = native.author(m, b, a, d, revit, runner)
    if status != 0:
        raise ValueError("Check Revit process exit")
    live = audit(m, b, a, design, receipt)
    details = {}
    if simulated:
        simulation = bank_feedback.replay(
            d / "annual", m["zones"], design, live, b, weather, exe, record
        )
        live["annual"] = simulation
        if "separate_exhaust" in live:
            bank_exhaust.reconcile(live)
        bank_drain.compare_annual(live, b)
        live["comparison"] = record
        from . import bank_weather

        live["weather_review"] = bank_weather.calculate(m, b, live, d / "annual")
        details = dict(
            weather_review=bank_weather.summary(live["weather_review"]),
            comparison=str(study / "comparison.json"),
            selected=record["selected"],
            annual_status=simulation["status"],
            hvac_kwh=simulation["hvac_kwh"],
            worst_unmet_h=simulation["worst_unmet_h"],
            min_comfort=simulation["min_comfort"],
            min_sensitivity=simulation["min_sensitivity"],
        )
    save(d / "performance.json", live)
    artifacts = dict(
        Model=hashes[0],
        Brief=hashes[1],
        Proposal=digest(d / "plan.json"),
        Revit=digest(d / "Air.rvt"),
        Readback=digest(d / "reopened.json"),
        Duties=digest(d / "performance.json"),
    )
    change = {}
    if basis:
        delta = bank_revision.compare(
            basis["digest"],
            bank_revision.details(m, basis["live"]),
            bank_revision.details(m, live),
        )
        if delta["review"]:
            raise ValueError(
                "Regression after native shared-air replay. Keep prior issue"
            )
        save(d / "revision.json", delta)
        artifacts["Revision"] = digest(d / "revision.json")
        change["revision"] = bank_revision.summary(delta)
        live["revision"] = delta
    from . import bank_field

    test_plan = bank_field.measurement_plan(m, live, receipt, artifacts)
    save(d / bank_field.FILE, test_plan)
    artifacts["AirTest"] = digest(d / bank_field.FILE)
    live["measurement_plan"] = test_plan
    from .bank_review import sheet_set

    sheets = []
    for label, generate in sheet_set(live, simulated=simulated, measured=True).items():
        document = generate(m, level, live)
        name = document["sheet"]["number"]
        if name != label:
            raise ValueError("Drawing number differs from the shared register: " + label)
        source = d / (name + ".json")
        save(source, document)
        result = drawing_document.run(source, d / name, autocad=Path(autocad))
        plot = result["plot"]
        if not (
            result["native_reopen_pass"]
            and plot["dwg_unchanged"]
            and plot["pdf_reference_pass"]
        ):
            raise ValueError("Check native shared air drawing " + name)
        cells = bank_sheet.verify(document, d / name / "reopened/source-export.dxf")
        artifacts[name] = result["dwg_sha256"]
        sheets.append(dict(sheet=name, reopened=True, text_count=cells, plot=plot))
    report = d / "Performance.pdf"
    pages = bank_report.publish(report, m, b, design, live, artifacts)
    if basis:
        bank_revision.verify_basis(basis)
        if digest(d / "revision.json") != artifacts["Revision"]:
            raise ValueError("Shared air change record changed during issue")
    if list(map(digest, (model, brief))) != hashes or digest(frozen_brief) != hashes[1]:
        raise ValueError("Shared air source changed during issue")
    result = dict(
        building=m["building"],
        **system_choice.summary(m),
        **change,
        native_review=native.issue_audit.certificate(d),
        sha256=artifacts,
        report_sha256=digest(report),
        pages=pages,
        revit_exit=status,
        traced=live["traced"],
        checked=live["checked"],
        openings=live["openings"],
        sheets=sheets,
        zones=len(m["zones"]),
        units=len(live["banks"]),
        **bank_dx.summary(live),
        **bank_exhaust.summary(live),
        host_warnings=[],
        visual_review="pending",
        construction_approved=False,
        measured_airflow=False,
        measurement_plan=bank_field.summary(test_plan),
        **({"weather_review": details["weather_review"]} if simulated else {}),
        **(
            dict(
                annual_proof=digest(d / "annual/proof.json"),
                comparison_sha256=digest(study / "comparison.json"),
                selected=record["selected"],
            )
            if simulated
            else {}
        ),
    )
    save(d / "issue.json", result)
    return dict(
        issue=str(d / "issue.json"),
        **system_choice.summary(m),
        **bank_exhaust.summary(live),
        **change,
        native_review=result["native_review"],
        **details,
        traced=live["traced"],
        checked=live["checked"],
        openings=live["openings"],
        dwg_reopened=len(sheets),
        measurement_plan=result["measurement_plan"],
        report_pages=pages,
        visual_review="pending",
        construction_approved=False,
    )
