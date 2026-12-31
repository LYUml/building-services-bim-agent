"""Issue an explicitly routed air network from its IFC and project duty record."""

import heapq
import math
from copy import deepcopy
from pathlib import Path

from bsa import drawing_document, workspace
from bsa.module_contract import read_json
from bsa.roomair.native import verify_air
from bsa.split_system import ifc_survey
from . import (
    bank_sheet,
    design_fields,
    interference,
    issue_audit,
    native,
    routed_air,
    routed_context,
    routed_exterior,
    routed_levels,
    routed_piping,
    room_outlets,
    routed_report,
    routed_response,
    routed_revision,
    routed_sheets,
    service_topology,
)
from bsa.issue_files import digest, save


def fit(initial, data, source, *, retained=None):
    """Keep apertures, air duties and fan budget fixed. Reselect from permitted sections."""

    def area(plan):
        return sum(math.pi * d["m"] * d["mm"] / 1000 for d in plan["ducts"].values())

    queue = [(area(initial), (), initial)]
    seen = {()}
    attempts = []
    while queue:
        cost, key, plan = heapq.heappop(queue)
        try:
            interference.planned(plan["ducts"], {})
            routed_context.context(plan, data, source, retained=retained)
        except interference.SectionConflict as clash:
            rejected = {
                m: plan["ducts"][m]["mm"] for m in clash.marks if m in plan["ducts"]
            }
            if not rejected:
                raise
            record = dict(
                reason=str(clash),
                conflict_mm=rejected,
                surface_m2=cost,
                excluded=dict(key),
            )
            attempts.append(record)
            # A smaller envelope on at least one of the interfering runs
            # is necessary. Explore both directions of a pair conflict.
            for mark, diameter in sorted(rejected.items()):
                new = tuple(sorted({**dict(key), mark: diameter}.items()))
                if new in seen:
                    continue
                if len(seen) >= 256:
                    raise ValueError(
                        "Section search exhausted at " + str(clash)
                    ) from clash
                seen.add(new)
                try:
                    variant = routed_air.size_network(source, dict(new))
                except ValueError as error:
                    record.setdefault("infeasible", {})[mark] = str(error)
                    continue
                heapq.heappush(queue, (area(variant), new, variant))
        else:
            if attempts:
                plan["section_recovery"] = dict(
                    attempts=attempts,
                    excluded_at_or_above_mm=dict(key),
                    initial_surface_m2=area(initial),
                    selected_surface_m2=cost,
                    changes={
                        m: dict(before_mm=initial["ducts"][m]["mm"], after_mm=d["mm"])
                        for m, d in plan["ducts"].items()
                        if d["mm"] != initial["ducts"][m]["mm"]
                    },
                )
            return plan
    last = attempts[-1]
    raise ValueError(
        "No feasible section layout. "
        + last["reason"]
        + " / "
        + str(last.get("infeasible", {}))
    )


def build(model, source, sha, *, survey=None, weather=None, retained=None):
    design_fields.fields(
        source,
        "schema ifc_sha256 source rooms limits clearance nodes circuits",
        "services fans ceiling_reserves exterior",
    )
    if (
        source["schema"] != "bsa.routed-air/1"
        or source["ifc_sha256"] != sha
        or not isinstance(source["source"], str)
        or not source["source"].strip()
    ):
        raise ValueError("Specify the routed design basis and original IFC digest")
    a = routed_air.size_network(source)
    data = ifc_survey.survey(model, sha) if survey is None else survey
    station = routed_exterior.weather(source, weather)
    if station is not None:
        data = dict(
            data,
            exposure_weather=station,
            exposure_station=routed_exterior.location(weather),
        )
    a = fit(a, data, source, retained=retained)
    if any(row.get("reserve_pa", 0) for row in source["circuits"].values()):
        baseline = deepcopy(source)
        for row in baseline["circuits"].values():
            row.pop("reserve_pa", None)
        try:
            ref = fit(
                routed_air.size_network(baseline), data, baseline, retained=retained
            )
        except ValueError as exc:
            a["no_reserve_comparison"] = dict(unavailable=str(exc))
        else:
            a["no_reserve_comparison"] = dict(
                required_pa={
                    k: r["final"]["required_pa"] for k, r in ref["pressure"].items()
                },
                straight_m2=sum(
                    math.pi * r["mm"] * r["m"] / 1000 for r in ref["ducts"].values()
                ),
                changed_mm={
                    k: dict(reference_mm=ref["ducts"][k]["mm"], issued_mm=d["mm"])
                    for k, d in a["ducts"].items()
                    if d["mm"] != ref["ducts"][k]["mm"]
                },
            )
    a.update(
        schema="bsa.routed-air-plan/1",
        ifc_sha256=sha,
        source=source["source"],
        design_accepted=False,
        construction_approved=False,
    )
    return routed_response.evaluate(source, a)


def fit_layout(model, source, sha, survey, study, weather, released, history):
    """Reroute only named rooms and never alter a submitted set of explicit endpoints."""
    from . import room_layout, room_siting

    def compile_network(candidate):
        return build(
            model,
            candidate,
            sha,
            survey=survey,
            weather=weather,
            retained=study.get("retained_service_runs"),
        )

    try:
        plan = compile_network(source)
    except routed_exterior.ExposureConflict as conflict:
        if not released:
            raise
        return room_siting.refit(
            survey, source, study, weather, released, conflict, compile_network, history
        )
    room_layout.audit(survey, study, plan)
    return source, study, plan


def verify(plan, receipt, *, weather=None):
    rooms = [r for level in plan["levels"] for r in level["boundaries"]]
    verify_air(plan, rooms, receipt, shared=True)
    if receipt["warnings"] or receipt["alerts"]:
        raise ValueError("Review Revit warnings and transaction alerts")
    survey = receipt["survey"]
    from . import routed_openings

    routed_openings.verify(plan, survey)
    for k, area in plan["room_areas_m2"].items():
        if not math.isclose(survey["areas"][k], area, abs_tol=0.01, rel_tol=0.001):
            raise ValueError("Room area changed at " + k)
    expected = {
        c["probe"]: c for level in plan["levels"] for c in level["air_openings"]
    }
    observed = survey.get("air_openings", {})
    if expected.keys() != observed.keys():
        raise ValueError("Reopened wall opening inventory")
    for tag, c in expected.items():
        side = c["opening_m"]
        if not math.dist(observed[tag], [side, side, 0, c["depth_m"]]) <= 0.0002:
            raise ValueError("Reopened opening " + tag)
    tags = []
    for mark, run in service_topology.terminal_branches(plan).items():
        terminal = receipt["items"][mark]
        duct = receipt["items"][run]
        tags.append(f"{mark} D{duct['mm']:g} {terminal['airflow']:g} m3/h")
    if sorted(tags) != sorted(" ".join(s.split()) for s in receipt["labels"]):
        raise ValueError("Reopened terminal label")
    checks = dict(rooms=len(rooms), openings=len(expected), terminal_notes=len(tags))
    if plan.get("reserved_openings"):
        checks["wall_leaf_probes"] = len(survey["service_openings"])
    if "services" in plan:
        checks["services"] = routed_piping.verify(plan, receipt)
    if "exterior" in plan:
        checks["exterior"] = routed_exterior.verify(plan, receipt, weather)
    return checks


def run(model, design, out, *, revit, runner, autocad, revise_from=None, weather=None):
    model, design, out = (Path(q).resolve() for q in (model, design, out))
    inputs = [model, design]
    if weather is not None:
        weather = Path(weather).resolve()
        if weather.suffix.lower() != ".epw":
            raise ValueError("Expected station EPW")
        inputs.append(weather)
    if (
        model.suffix.lower() != ".ifc"
        or not all(p.is_file() and workspace.allowed(p) for p in inputs)
        or out.exists()
        or not workspace.intake_output(out)
        or revise_from is not None
        and out.is_relative_to(Path(revise_from).resolve())
    ):
        raise ValueError("Original IFC, design and fresh project directory required")
    hashes = [digest(p) for p in inputs]

    def unchanged():
        if hashes != [digest(p) for p in inputs]:
            raise ValueError("Routed issue source changed")

    out.mkdir(parents=True)
    stage = "design"
    try:
        filename = "design.json" if revise_from is None else "change.json"
        with (out / filename).open("xb") as copy:
            copy.write(design.read_bytes())
        if digest(out / filename) != hashes[1]:
            raise ValueError("Source changed before compilation")
        source = read_json(out / filename)
        from . import room_layout

        study = None
        survey = None
        if revise_from is None and source.get("schema") == room_layout.SCHEMA:
            stage = "room layout"
            filename = "layout.json"
            (out / "design.json").rename(out / filename)
            survey = ifc_survey.survey(model, hashes[0])
            study = dict(brief_sha256=hashes[1])
            try:
                source = room_layout.develop(survey, source, hashes[0], study)
            except Exception:
                save(out / "layout-hold.json", study)
                raise
        if revise_from is not None:
            stage = "revision"
            order = source
            previous = routed_revision.bind(revise_from, out, hashes[0], order)
            from . import room_reselection

            reselect = order["schema"] == room_reselection.CHANGE
            if reselect:
                stage = "room reselection"
                survey = ifc_survey.survey(model, hashes[0])
                study = {}
                try:
                    source = room_reselection.reselect(survey, previous, order, study)
                except Exception:
                    save(out / "layout-hold.json", study)
                    raise
                save(out / "layout.json", study["brief"])
                study["brief_sha256"] = digest(out / "layout.json")
                lowering = {}
            else:
                if "room_layout" in previous[1]:
                    study = deepcopy(previous[1]["room_layout"])
                    survey = ifc_survey.survey(model, hashes[0])
                    with (out / "layout.json").open("xb") as archived:
                        archived.write((Path(revise_from) / "layout.json").read_bytes())
                source, automatic = routed_revision.amend(
                    previous[0],
                    previous[1],
                    order["terminals"],
                    fixed_joints=order.get("fixed_joints", []),
                    fixed_returns=order.get("fixed_returns", []),
                    ceiling_reserves=order.get("ceiling_reserves"),
                )
                source, lowering = routed_levels.adjust(source, previous, order)
        stage = "design"
        annual = None
        effect = None
        yearly = study is not None and "simulation" in study["brief"]
        if study is not None:
            prior = source.pop("controls", {}) if revise_from is not None else {}
            station = None if yearly and "exterior" not in source else weather
            released = study["rooms"]
            if revise_from is not None:
                released = order["loads"] if reselect else ()
            history = {}
            try:
                source, study, plan = fit_layout(
                    model, source, hashes[0], survey, study, station, released, history
                )
            except Exception:
                if history:
                    save(out / "facade-hold.json", history)
                raise
            if yearly:
                from . import routed_annual

                stage = "seasonal controls"
                save(out / "initial-design.json", source)
                exe, annual = routed_annual.prepare(
                    out, survey, plan, weather, prior, released
                )
                from . import routed_capacity

                def rebuild(candidate, layout):
                    return fit_layout(
                        model, candidate, hashes[0], survey, layout, station, (), {}
                    )[2]

                def simulate(candidate):
                    return routed_annual.cases(
                        out / "annual" / "combined",
                        routed_annual.options(survey, candidate, None),
                        weather,
                        exe,
                        annual["controls"],
                    )

                stage = "outdoor capacity"
                source, study, plan = routed_capacity.recover(
                    out, source, study, plan, annual, rebuild, simulate
                )
                if revise_from is not None and reselect:
                    from . import routed_impact

                    stage = "annual change review"
                    effect = routed_impact.evaluate(out, revise_from, order, annual)
                routed_annual.apply(plan, source, annual)
        else:
            plan = build(model, source, hashes[0], weather=weather)
        if study is not None or revise_from is not None:
            save(out / "design.json", source)
        design_hash = digest(out / "design.json")
        if revise_from is not None and lowering:
            plan["lowering"] = lowering
        plan["design_sha256"] = design_hash
        save(out / "plan.json", plan)
        unchanged()
        stage = "layout"
        # Prove we can place labels for this scope before starting a host.
        expected = {"items": {**plan["nodes"], **plan["ducts"]}}
        if "services" in plan:
            expected["services"] = {"items": plan["services"]["pipes"]}
        for _, doc in routed_sheets.drawings(plan, expected):
            drawing_document.validate(doc)
        stage = "model"
        receipt, status = native.author(
            {}, {}, plan, out, revit, runner, stage_only=True
        )
        if status != 0:
            raise ValueError("Check Revit author exit")
        checks = verify(plan, receipt, weather=weather)
        proof = issue_audit.certificate(out, staged=True)
        if yearly:
            stage = "annual native replay"
            energy_proof = routed_annual.replay(
                out, survey, plan, receipt, weather, exe, annual
            )
            energy_proof["initial_sha256"] = digest(out / "initial-design.json")
        revision = {}
        if revise_from is not None:
            stage = "comparison"
            issued = read_json(out / "plan.json")
            if reselect:
                comparison = room_reselection.compare(
                    previous, source, issued, receipt, order
                )
                revision.update(reselected_rooms=sorted(order["loads"]))
                if effect is not None:
                    # Annual replay already required identical combined and native results.
                    comparison["annual_change"] = effect
                    revision["previous_annual_sha256"] = effect[
                        "previous_annual_sha256"
                    ]
            else:
                comparison = routed_revision.compare(
                    previous, issued, receipt, order, automatic
                )
                revision.update(
                    **(dict(lowering=lowering) if lowering else {}),
                    **(
                        dict(fan_changes=comparison["fan_changes"])
                        if "fan_changes" in comparison
                        else {}
                    ),
                    automatic_returns=automatic,
                    ceiling_changes=comparison.get("ceiling_changes", {}),
                    fixed_returns=comparison["fixed_returns"],
                    return_method=comparison["return_method"],
                    moved_joints=comparison["moved_joints"],
                )
            from . import outlet_plan

            coverage = outlet_plan.changes(previous[1], issued, order.get("loads", {}))
            if coverage is not None:
                comparison["supply_coverage_change"] = coverage
                revision["supply_coverage_change"] = coverage
            save(out / "revision.json", comparison)
            revision.update(
                previous_sha256=order["previous_sha256"],
                order_sha256=hashes[1],
                comparison_sha256=digest(out / "revision.json"),
                affected_circuits=comparison["affected_circuits"],
                unchanged_terminals=comparison["unchanged_terminals"],
            )
        stage = "drawings"
        docs = {}
        for index, (name, doc) in enumerate(routed_sheets.drawings(plan, receipt)):
            path = out / (name + ".json")
            target = out / name
            save(path, doc)
            result = drawing_document.run(path, target, autocad=autocad)
            plot = result["plot"]
            if not (
                result["native_reopen_pass"]
                and plot["dwg_unchanged"]
                and plot["pdf_reference_pass"]
            ):
                raise ValueError("Check native drawing " + name)
            texts = bank_sheet.verify(doc, target / "reopened/source-export.dxf")
            docs[name] = dict(
                texts=texts,
                dwg_sha256=result["dwg_sha256"],
                pdf_sha256=digest(target / "Drawing.pdf"),
            )
            if index < len(plan["levels"]):
                if count := routed_sheets.check_marks(
                    doc, target / "reopened/source-export.dxf"
                ):
                    docs[name]["checked_mark_edges"] = count
                dims = routed_sheets.check_dimensions(
                    plan, receipt, index, target / "reopened/source-export.dxf"
                )
                docs[name]["dimensioned_ducts_mm"] = {
                    k: v for k, v in dims.items() if not k.startswith("span/")
                }
                spans = {k[5:]: v for k, v in dims.items() if k.startswith("span/")}
                if spans:
                    docs[name]["terminal_spans_mm"] = spans
            elif "H-GAP" in doc["layers"]:
                docs[name]["coverage_edges"] = routed_sheets.check_marks(
                    doc,
                    target / "reopened/source-export.dxf",
                    layers={"H-GAP", "H-ZONE", "A-WALL", "H-HATCH", "H-SUPPLY"},
                )
            elif name.startswith("M-2"):
                docs[name]["schematic_edges"] = routed_sheets.check_marks(
                    doc,
                    target / "reopened/source-export.dxf",
                    layers={"H-UNIT", "H-SUPPLY", "H-EXTRACT"},
                )
            elif name.startswith("M-3"):
                from . import routed_sections

                export = target / "reopened/source-export.dxf"
                docs[name]["section_edges"] = routed_sheets.check_marks(
                    doc,
                    export,
                    layers={"A-WALL", "H-UNIT", "H-PIPE-AXIS", "H-PIPE-C", "H-INSUL"},
                )
                routed_sections.check(export)
            elif name.startswith("M-4"):
                from . import routed_penetrations

                docs[name]["opening_dimensions"] = routed_penetrations.verify(
                    doc, target / "reopened/source-export.dxf"
                )
            elif "services" in plan and name.startswith("M-5"):
                from . import routed_details

                docs[name]["dimensioned_pipe_runs_mm"] = routed_details.check(
                    plan, receipt, name, target / "reopened/source-export.dxf"
                )
        stage = "report"
        measurement = None
        if study is not None:
            from . import routed_measurements

            stations = routed_measurements.stations(plan, receipt, proof)
            save(out / routed_measurements.FILE, stations)
            measurement = dict(
                routed_measurements.summary(stations),
                sha256=digest(out / routed_measurements.FILE),
            )
        report_draft = out / "host/Review.pdf"
        pages = routed_report.publish(
            report_draft,
            plan,
            receipt,
            proof,
            docs,
            comparison if revision else None,
            **(dict(annual=annual) if yearly else {}),
        )
        report_hash = digest(report_draft)
        stage = "check"
        if (
            not docs
            or digest(report_draft) != report_hash
            or issue_audit.certificate(out, staged=True) != proof
            or read_json(out / "design.json") != source
            or digest(out / "design.json") != design_hash
            or digest(out / filename) != hashes[1]
            or study is not None
            and (
                digest(out / "layout.json") != study["brief_sha256"]
                or read_json(out / "layout.json") != study["brief"]
                or read_json(out / "plan.json")["room_layout"] != study
            )
            or revision
            and digest(out / "revision.json") != revision["comparison_sha256"]
            or any(
                digest(out / name / ("Drawing." + ext)) != row[ext + "_sha256"]
                for name, row in docs.items()
                for ext in ("dwg", "pdf")
            )
        ):
            raise ValueError("Native evidence changed")
        unchanged()
        if revise_from is not None:
            routed_revision.bind(revise_from, out, hashes[0], order)
        result = dict(
            schema="bsa.routed-air-issue/1",
            status="issued_for_review",
            ifc_sha256=hashes[0],
            design_sha256=design_hash,
            **(
                dict(
                    layout_sha256=study["brief_sha256"],
                    layout_service=study["brief"]["service"],
                    outlet_screen=room_outlets.summary(study),
                )
                if study is not None
                else {}
            ),
            **(dict(revision=revision) if revision else {}),
            plan_sha256=digest(out / "plan.json"),
            **(dict(measurement_plan=measurement) if measurement else {}),
            **(dict(annual=energy_proof) if yearly else {}),
            revit_exit_code=status,
            native_review=proof,
            report=dict(
                sha256=report_hash,
                pages=pages,
                annual_simulation=yearly,
                field_measurements=False,
            ),
            recovered_sections=len(plan.get("section_recovery", {}).get("changes", {})),
            checks=checks,
            drawings=docs,
            air_schematics=sorted(k for k in docs if k.startswith("M-2")),
            drain_sections=sorted(k for k in docs if k.startswith("M-3")),
            pressure_revisions=sum(
                len(r["changes"]) for r in plan["pressure"].values()
            ),
            **(
                dict(
                    fan_selections={
                        tag: row["selected"] for tag, row in plan["fans"].items()
                    },
                    filter_response={
                        tag: dict(
                            status=row["status"],
                            worst=row.get("worst"),
                            minimum_fraction=min(
                                row.get("retained", {}).values(), default=None
                            ),
                            input_over_limit=row.get("input_over_limit"),
                            field_verified=False,
                        )
                        for tag, row in plan["filter_response"].items()
                    },
                )
                if "fans" in plan
                else {}
            ),
            source_holds=len(plan["source_pending"]),
            ceiling_zones=len(plan.get("ceiling_reserves", {})),
            unselected_rooms=len(plan["unselected_rooms"]),
            coordination_cells=len(plan.get("room_cells", {})),
            unselected_cells=len(plan.get("unselected_cells", [])),
            design_accepted=False,
            construction_approved=False,
            visual_review="pending",
            scope=(
                "Specified round air circuits and direct plant connections. "
                if "services" in plan
                else "Specified round air circuits only. "
            )
            + "Check all source holds, other storeys, structure, access, loads, fan curves, noise, comfort, balancing and site measurements separately.",
        )
        stage = "promotion"
        # A failed plotting, comparison or evidence check leaves only a draft.
        final = out / "Air.rvt"
        pdf = out / "Air performance.pdf"
        if final.exists() or pdf.exists() or (out / "routed-issue.json").exists():
            raise ValueError("Unexpected prior issue at destination")
        (out / "host/Unissued.rvt").rename(final)
        try:
            report_draft.rename(pdf)
            if (
                issue_audit.certificate(out) != proof
                or digest(pdf) != report_hash
                or measurement
                and (
                    digest(out / routed_measurements.FILE) != measurement["sha256"]
                    or read_json(out / routed_measurements.FILE) != stations
                )
            ):
                raise ValueError("Native evidence changed at promotion")
            if yearly:
                routed_annual.sealed(out, energy_proof, plan)
            save(out / "routed-issue.json", result)
        except Exception:
            if not (out / "host/Unissued.rvt").exists() and final.is_file():
                final.rename(out / "host/Unissued.rvt")
            if not report_draft.exists() and pdf.is_file():
                pdf.rename(report_draft)
            raise
        return dict(result, receipt_sha256=digest(out / "routed-issue.json"))
    except Exception as e:
        save(
            out / "hold.json",
            dict(
                status="hold",
                stage=stage,
                reason=str(e),
                design_accepted=False,
                inputs=hashes,
            ),
        )
        raise
