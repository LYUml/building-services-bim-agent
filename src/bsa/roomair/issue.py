"""Reopen first, then use the read-back installation for performance and plotting."""

from pathlib import Path
import json
import runpy
from pypdf import PdfReader
from bsa import drawing_document, workspace
from bsa.plant import native as host
from bsa.issue_files import save, digest
from bsa.field.design import files
from . import design, energy, annual, survey, report, sheet, frame, operation
from bsa.split_system import integration


def run(
    model,
    brief,
    out,
    *,
    weather,
    proposal=None,
    siting_seed=None,
    refine_from=None,
    revise_from=None,
    revit,
    runner,
    autocad,
):
    from .refinement import prior, verify_replay

    if siting_seed is not None and any((proposal, refine_from, revise_from)):
        raise ValueError("A siting seed requires a fresh split design")

    if Path(model).suffix.lower() == ".ifc":
        from bsa.split_system.ifc_survey import dispatch

        def shared():
            from bsa.plant import bank_issue

            if siting_seed is not None:
                raise ValueError("A split siting seed cannot select a shared system")

            if refine_from:
                raise ValueError("A split glazing study cannot change systems")
            return bank_issue.run(
                model,
                brief,
                out,
                proposal=proposal,
                weather=weather,
                revise_from=revise_from,
                revit=revit,
                runner=runner,
                autocad=autocad,
            )

        return dispatch(
            "issue",
            model,
            brief,
            out,
            lambda prepared: run(
                prepared,
                brief,
                out,
                weather=weather,
                proposal=proposal,
                siting_seed=siting_seed,
                refine_from=refine_from,
                revise_from=revise_from,
                revit=revit,
                runner=runner,
                autocad=autocad,
            ),
            shared=shared,
        )
    (m, b), hashes, d = files(model, brief, out)
    design.check_scope(m, b, hashes)
    design.validate(b)
    controlled = "control_study" in b
    if siting_seed is not None:
        from bsa.split_system import wind_design

        if "parallel_service" in b.get("split", {}):
            raise ValueError(
                "Derive matched pairs from the source IFC without a siting seed"
            )
        if not controlled or not wind_design.eligible(m, b):
            raise ValueError("Use a controlled split study with complete siting inputs")
        proposal = siting_seed
    if controlled and refine_from:
        raise ValueError("Study thermostat changes separately from a glazing amendment")
    if not workspace.allowed(weather):
        raise ValueError("Project weather required")
    energy.weather(weather, b)
    from bsa.split_system import winter_weather

    weather_selection = winter_weather.requested(b)
    b = winter_weather.prepare(b, weather)
    targets = []
    previous = None
    basis = None
    if revise_from:
        from bsa.split_system import revision

        if refine_from or proposal:
            raise ValueError(
                "Replan from the previous issue without an overriding proposal or glazing refinement"
            )
        basis = revision.snapshot(revise_from, d)
    if refine_from:
        if proposal:
            raise ValueError("Use the unchanged proposal in the prior issue")
        proposal, targets, previous, original = prior(
            refine_from, hashes, b["simulation"]
        )
    if basis:
        p = revision.plan(m, b, hashes, basis)
        raw = json.dumps(p, allow_nan=False).encode("utf8")
    elif proposal:
        if not workspace.allowed(proposal):
            raise ValueError("Project proposal required")
        raw = Path(proposal).read_bytes()
        p = json.loads(raw.decode("utf-8-sig"))
        if siting_seed is not None:
            wind_design.check_seed(p)
        if "revision" in p and not refine_from:
            raise ValueError("Issue source revisions using revise_from")
        if (
            p["input_sha256"] != hashes
            or p["building"] != m["building"]
            or p.get("construction_approved") is not False
        ):
            raise ValueError("Submission identity or issue status")
    else:
        p = design.plan(m, b, hashes)
        raw = json.dumps(p, allow_nan=False).encode("utf8")
    levels = survey.prepare(m, b)
    rooms = survey.flatten(levels)
    from . import slab, partition, partition_report

    ground = slab.prepare(m, b, rooms)
    partitions = partition.prepare(m, b, rooms)
    if "control_study" in p:
        raise ValueError(
            "Recompute controls from the initial proposal and original task"
        )
    rows, a = integration.compile_submission(m, b, p, levels, rooms)
    exe, _ = runpy.run_path(str(workspace.ROOT / "scripts/setup_energy.py"))["restore"](
        room_air=True
    )
    d.mkdir(parents=True, exist_ok=False)
    if controlled:
        from . import controls, control_report

        b, p = controls.study(
            d / "Control",
            m,
            b,
            p,
            rooms,
            run=dict(
                raw=raw,
                weather=weather,
                exe=exe,
                automatic=siting_seed is not None or (not proposal and not refine_from),
            ),
        )
        rows, a = integration.compile_submission(m, b, p, levels, rooms)
        raw = json.dumps(p, allow_nan=False).encode("utf8")
        for level in a["levels"]:
            for item in level["boundaries"]:
                item["control"] = controls.note(item, b)
    from . import zoned_control

    if controlled:
        targets = p["control_study"].get("solar_targets", [])
    notes = zoned_control.notes(targets, b)
    for level in a["levels"]:
        for item in level["boundaries"]:
            if item["key"] in notes:
                item["target"] = notes[item["key"]]
    if "room_program" in b:
        from . import program

        usage = {row["key"]: row["program"] for row in rows if "program" in row}
        for level in a["levels"]:
            for item in level["boundaries"]:
                spec = usage[item["key"]]
                item["kind"] = spec["use"]
                item["program"] = program.comment(spec)
    if b.get("split"):
        (d / "inputs").mkdir()
        for name, source, expected in zip(
            ("building.json", "brief.json"), (model, brief), hashes, strict=True
        ):
            stored = d / "inputs" / name
            stored.write_bytes(Path(source).read_bytes())
            if digest(stored) != expected:
                raise ValueError("Changed design input during snapshot")
    (d / "plan.json").write_bytes(raw)
    receipt, revit_exit = host.author(m, b, a, d, revit, runner)
    if receipt["survey"].get("solar_targets", {}) != notes:
        raise ValueError("Reopened RVT solar-control notes")
    if "room_program" in b:
        program.verify_native(receipt, rows)
    measured, service = integration.replay(m, b, levels, rooms, a, rows, receipt)
    if revit_exit != 0:
        raise ValueError("Revit job failed to exit")
    save(d / "verified.json", measured)
    from bsa.split_system import parallel

    equipment, settings = parallel.thermal(rooms, measured, b)
    extra = {"ground": ground} if slab.active(ground) else {}
    if partition.active(partitions):
        extra["partitions"] = partitions
    data = annual.annual(
        d / "energy", rooms, equipment, settings, weather, exe, targets, **extra
    )
    levels, rooms = parallel.mechanical(levels, a)
    if "outlet_review" in p:
        data["outlet_review"] = integration.verify_reach(p, rooms, measured, b)
    if controlled:
        controls.verify_final(p, receipt, data, b)
        data["control_study"] = p["control_study"]
    if "frame" in receipt["survey"]:
        edges = [*a["ducts"].values(), *a.get("services", {}).get("pipes", {}).values()]
        angle = frame.rotation(a["levels"], edges)
        data["project_frame"] = frame.verify(
            a["levels"], angle, receipt["survey"]["frame"]
        )
    if targets and refine_from:
        verify_replay(original, data, b["simulation"])
    alerts = receipt["warnings"] + [u["message"] for u in receipt["alerts"]]
    artifacts = {
        "Model": hashes[0],
        "Brief": hashes[1],
        "Proposal": digest(d / "plan.json"),
        "Revit": digest(d / "Air.rvt"),
        "Readback": digest(d / "reopened.json"),
        "Annual": digest(d / "energy/annual.json"),
    }
    if "ifc_sha256" in m:
        artifacts["IFC"] = m["ifc_sha256"]
    from bsa.spatial_review import review

    air_summary = {}
    if partitions is not None:
        air_summary["partition_review"] = data["partition_review"] = partition.summary(
            partitions, data
        )
    if ground is not None:
        air_summary["ground_review"] = data["ground_review"] = slab.summary(
            ground, data
        )
    ventilation_sheets = {}
    diagrams = {}
    if service:
        from bsa.split_system import distribution, facade
        from bsa.split_system.air_log import suggested
        from bsa.split_system.field_stations import template
        from bsa.split_system import wind, low_speed, wind_design, winter
        from bsa.split_system import indoor_height

        data["indoor_height"] = air_summary["indoor_height"] = indoor_height.validate(
            p, m, b, rooms, measured, a, receipt
        )

        service["wind"] = wind.evaluate(m, b, service, receipt, data, d / "energy")
        wind_design.verify(p, service, b, data, d / "energy")
        save(d / "services.json", service)
        artifacts["Services"] = digest(d / "services.json")
        traverse = template(rooms, receipt, service, artifacts)
        save(d / "field-template.json", traverse)
        artifacts["Traverse"] = digest(d / "field-template.json")
        save(d / "logger-map.json", suggested(traverse, artifacts["Traverse"]))
        artifacts["Logger map"] = digest(d / "logger-map.json")
        data["services"] = service
        data["winter_duty"] = air_summary["winter_duty"] = winter.study(
            measured, service, b
        )
        data["winter_weather"] = air_summary["winter_weather"] = winter_weather.screen(
            b,
            data["winter_duty"],
            d / "energy/base/climate.epw",
            selected=weather_selection,
        )
        if "balanced_ventilation" in service:
            from bsa.split_system import outdoor_air, outdoor_sheets

            vent = service["balanced_ventilation"]
            air_summary["balanced_ventilation"] = outdoor_air.annual(vent, data)
            data.update(air_summary)
            ventilation_sheets = outdoor_sheets.sheets(m, levels[0], vent)
        data["distribution"] = distribution.assess(rooms, measured, b)
        if basis:
            change = revision.compare(basis, p, receipt, service, data, b)
            save(d / "revision.json", change)
            data["revision"] = change
            artifacts["Revision"] = digest(d / "revision.json")
    analysis = review.evaluate(m, levels, a, receipt, measured, data)
    analysis["input_sha256"] = {
        k: artifacts[k]
        for k in ("Model", "Brief", "Proposal", "Revit", "Readback", "Annual")
    }
    coordination = review.publish(
        d / "Coordination", str(m["building"]), analysis, integration.lookup(receipt)
    )
    artifacts["BCF"] = analysis["bcf_sha256"]
    sheets = []
    plotted = levels
    sections = {}
    if service:
        from bsa.split_system import sheet_sets

        plotted = sheet_sets.paginate(levels)
        if sections := sheet_sets.index(plotted):
            data["drawing_sets"] = sections
    drawings = [
        (f"M-{i + 1:03d}", sheet.drawing(m, lv, i, measured, a, data, analysis))
        for i, lv in enumerate(plotted)
    ]
    if service:
        from bsa.split_system import detail, schematic
        from bsa.split_system.sheet import drawing

        installation_plans, index = detail.expand(
            m, plotted, drawings, a, integration.lookup(receipt)
        )
        if index:
            data["installation_plans"] = index
            drawings.extend(installation_plans)
        diagrams, data["air_paths"] = schematic.sheets(
            m, plotted, service, receipt, data
        )
        air_summary["system_schematics"] = schematic.index(data["air_paths"])
        drawings.extend(diagrams.items())
        drawings.extend(ventilation_sheets.items())
        drawings.extend(
            (f"M-{i + 501:03d}", drawing(m, lv, i, service, receipt, b))
            for i, lv in enumerate(plotted)
        )
    for name, drawing_data in drawings:
        file = d / (name + ".json")
        save(file, drawing_data)
        result = drawing_document.run(file, d / name, autocad=Path(autocad))
        plot = result["plot"]
        if not (
            result["native_reopen_pass"]
            and plot["dwg_unchanged"]
            and plot["pdf_reference_pass"]
            and result["native_audit"]["editable_entity_correspondence"]
        ):
            raise ValueError("Check sheet " + name)
        if name in ventilation_sheets or name in diagrams:
            from bsa.plant import bank_sheet

            bank_sheet.verify(drawing_data, d / name / "reopened/source-export.dxf")
        elif service and name in index:
            detail.verify_export(
                d / name / "reopened/source-export.dxf",
                drawing_data["sheet"],
                index[name],
                integration.lookup(receipt),
            )
        elif service:
            from bsa.split_system.labels import verify_export

            floor = next(
                lv
                for i, lv in enumerate(plotted)
                if name in (f"M-{i + 1:03d}", f"M-{i + 501:03d}")
            )
            if sections:
                sheet_sets.verify_export(
                    d / name / "reopened/source-export.dxf",
                    drawing_data["sheet"],
                    floor,
                    name.startswith("M-5"),
                )
            prefixes = "UO" if name.startswith("M-5") else "ZO"
            tags = [
                prefix + r["key"][1:] for r in floor["rooms"] for prefix in prefixes
            ]
            verify_export(
                d / name / "reopened/source-export.dxf", drawing_data["sheet"], tags
            )
            sheet.verify_diffusers(
                d / name / "reopened/source-export.dxf",
                drawing_data["sheet"],
                floor,
                receipt["items"],
                name.startswith("M-5"),
            )
            if name.startswith("M-5"):
                plot["heading_gap_mm"] = facade.verify_plot(
                    d / name / "Drawing.pdf", floor, service["rooms"]
                )
                facade.verify_sheet(
                    d / name / "reopened/source-export.dxf",
                    drawing_data["sheet"],
                    floor,
                    service["rooms"],
                )
                low_speed.verify_sheet(
                    d / name / "reopened/source-export.dxf",
                    drawing_data["sheet"],
                    floor,
                    service["rooms"],
                )
                wind.verify_sheet(
                    d / name / "reopened/source-export.dxf",
                    drawing_data["sheet"],
                    floor,
                    service["wind"],
                )
            elif "room_program" in b:
                program.verify_sheet(
                    d / name / "reopened/source-export.dxf",
                    drawing_data["sheet"],
                    floor,
                    data,
                )
            if name.startswith("M-0"):
                sheet.verify_duty(
                    d / name / "reopened/source-export.dxf",
                    drawing_data["sheet"],
                    floor,
                    measured,
                    receipt["items"],
                    data,
                )
                distribution.verify_sheet(
                    d / name / "reopened/source-export.dxf",
                    drawing_data["sheet"],
                    floor,
                    data["distribution"],
                )
            if name.startswith("M-0") and controlled:
                zoned_control.verify_sheet(
                    d / name / "reopened/source-export.dxf",
                    drawing_data["sheet"],
                    floor,
                    data,
                )
                control_report.verify_sheet(
                    d / name / "reopened/source-export.dxf",
                    drawing_data["sheet"],
                    floor,
                    data,
                )
            if "ifc_sha256" in m:
                sheet.verify_ifc_text(
                    d / name / "reopened/source-export.dxf",
                    drawing_data["sheet"],
                    m,
                    floor,
                    name.startswith("M-5"),
                )
        if name.startswith("M-0") and data.get("project_frame"):
            frame.check_note(
                d / name / "reopened/source-export.dxf", data["project_frame"]
            )
        artifacts[name] = result["dwg_sha256"]
        sheets.append(dict(sheet=name, reopened=True, plot=plot))
    file = d / "Performance.pdf"
    pages = report.publish(
        file, m, b, rooms, measured, data, artifacts, alerts, analysis
    )
    pdf = PdfReader(file)
    text = " ".join(page.extract_text() for page in pdf.pages)
    if "operating_hours" in b["simulation"]:
        from . import comfort_hours

        operation.verify_report(text, data["base"])
        comfort_hours.verify_report(text, data)
    if "electricity_basis" in b["simulation"]:
        from . import electricity

        electricity.verify_report(text, data)
    if data.get("project_frame") and frame.note(data["project_frame"]) not in text:
        raise ValueError("Performance report survey orientation")
    if service:
        if "circuit_map" in a:
            parallel.verify_report(text, measured)
        facade.verify_report(text, service["rooms"])
        distribution.verify(text, data["distribution"])
        if sections:
            sheet_sets.verify_report(text, sections)
        if index:
            detail.verify_report(text, index)
        schematic.verify_report(text, data["air_paths"])
        winter.verify_report(text, data["winter_duty"])
        indoor_height.verify_report(text, data["indoor_height"])
        winter_weather.verify_report(text, data["winter_weather"])
        if ground is not None:
            slab.verify(text, data["ground_review"])
        if partitions is not None:
            partition_report.verify(text, data["partition_review"])
        if "room_program" in b:
            program.verify_report(text, data["base"]["zones"])
        if controlled:
            control_report.verify_report(text, p["control_study"])
        if ventilation_sheets:
            outdoor_sheets.verify_report(text, vent, data["balanced_ventilation"])
        if basis:
            revision.verify_report(text, change)
        wind.verify_report(text, service["wind"])
        low_speed.verify_report(text, service["rooms"])
    if any(t.get("terminal", "TMRA") != "TMRA" for t in measured):
        from bsa.split_system.terminals import PANELS, drop_label

        if drop_label(measured) not in " ".join(text.split()):
            raise ValueError("Missing supply drop in equipment schedule")

        for key, item in receipt["items"].items():
            if key.startswith("S") and key + " " + item["selection"] not in text:
                raise ValueError("Missing report diffuser " + key)
        for name in {t.get("terminal", "TMRA") for t in measured} - {"TMRA"}:
            if any(
                PANELS[name][q + "_sha256"] not in text
                for q in ("drawing", "performance")
            ):
                raise ValueError("Missing diffuser evidence " + name)
    if "ifc_scope" in m:
        from bsa.split_system import room_scope

        room_scope.verify_report(text, m["ifc_scope"])
    if "outlet_review" in data:
        from bsa.split_system import reach

        reach.verify(text, data["outlet_review"])
    if "ifc_sha256" in m and not all(
        token in text
        for token in [m["ifc_sha256"], *(r["guid"] for r in m["ifc_rooms"].values())]
    ):
        raise ValueError("IFC references missing from performance report")
    if any("boundary_source" in r for r in m.get("ifc_rooms", {}).values()):
        from bsa.split_system.wall_cells import NOTE

        if NOTE not in " ".join(text.split()):
            raise ValueError("Inferred IFC boundary status missing from report")
    if "near_rating" in data:
        from bsa.split_system import coil_state, rating

        case = data["near_rating"]
        study = data["cooling_basis"]
        rating.verify_review(text, study)
        coil_state.verify(text, study)
        if not all(
            tag in text
            for tag in [
                "Cooling capacity and fan heat",
                case["idf_sha256"],
                case["sql_sha256"],
                f"{case['total_kwh']:.2f}",
                f"{study['annual_delta_kwh']:+.2f} kWh",
            ]
        ):
            raise ValueError("Cooling sensitivity report readback")
    if len(pdf.pages) != pages or not all(
        s in text
        for s in [
            *artifacts.values(),
            *(t["key"] for t in measured),
            *(t["indoor"] for t in measured),
            *(t["outdoor"] for t in measured),
            f"{data['base']['total_kwh']:.1f} kWh",
        ]
    ):
        raise ValueError("Report readback")
    if (
        [digest(x) for x in (model, brief)] != hashes
        or proposal
        and digest(proposal)
        != (
            p["control_study"]["original_sha256"]
            if controlled
            else artifacts["Proposal"]
        )
        or digest(weather) != data["weather_sha256"]
    ):
        raise ValueError("Input changed")
    failed = [v["key"] for v in measured if not v["geometry_screen"]]
    if service:
        failed.extend(indoor_height.failed(data))
    if basis:
        revision.check_manifest(basis)
    uncertain = []
    if controlled and controls.status(p["control_study"])["hold"]:
        uncertain.extend(controls.target_keys(data))
    for k, v in data["base"]["zones"].items():
        comfort_status = v["comfort"]["status"]
        if "operation" in data["base"]:
            _, comfort_status = operation.governing(v)
        if comfort_status == "review" and k not in uncertain:
            uncertain.append(k)
        if comfort_status == "fail" or not v["unmet_pass"]:
            failed.append(k)
    summary = dict(
        **air_summary,
        **(dict(distribution=data["distribution"]) if service else {}),
        native_review=host.issue_audit.certificate(d),
        **(dict(drawing_sets=sections) if service and sections else {}),
        **(dict(installation_plans=index) if service and index else {}),
        **(
            dict(control_study=controls.status(p["control_study"]))
            if controlled
            else {}
        ),
        **(
            dict(
                revision=revision.disposition(
                    change, failed, uncertain, alerts, service, coordination
                )
            )
            if basis
            else {}
        ),
        host_warnings=alerts,
        project_frame=data.get("project_frame"),
        coordination=coordination,
        services_review=service["status"] if service else None,
        outdoor_wind_review=service["wind"]["status"] if service else None,
        **(
            dict(outdoor_siting=wind_design.receipt(p["control_study"]["siting"]))
            if service and "siting" in p.get("control_study", {})
            else {}
        ),
        low_fan_review={
            k: state
            for k, v in service["rooms"].items()
            if (state := low_speed.status(v["air"]["low_fan"])) != "Model"
        }
        if service
        else None,
        cooling_rating_review=data.get("cooling_basis", {}).get("status"),
        physical_pipe_edges=service["physical_pipe_edges"] if service else 0,
        refinement=data.get("refinement"),
        previous_issue=previous,
        speed_review={
            v["key"]: [q["q_lps"] for q in v["speed_checks"] if q["status"] != "pass"]
            for v in measured
            if any(q["status"] != "pass" for q in v["speed_checks"])
        },
        traced=2 * len(measured) + (len(vent["circuits"]) if ventilation_sheets else 0),
        checked=service["native_editable"] if service else len(receipt["items"]),
        ducts=len(a["ducts"]),
        rooms=len(equipment),
        **(
            dict(circuits=len(measured), service_zones=p["service_zones"])
            if "circuit_map" in a
            else {}
        ),
        checks_failed=sorted(set(failed)),
        comfort_review=uncertain,
        construction_approved=False,
        visual_review="pending",
    )
    save(
        d / "issue.json",
        dict(
            building=m["building"],
            sha256=artifacts,
            report_sha256=digest(file),
            pages=pages,
            revit_exit=revit_exit,
            sheets=sheets,
            **summary,
        ),
    )
    return dict(
        issue=str(d / "issue.json"),
        dwg_reopened=len(sheets),
        report_pages=pages,
        **summary,
    )
