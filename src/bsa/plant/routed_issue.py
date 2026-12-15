"""Issue an explicitly routed air network from its IFC and project duty record."""

import math
from pathlib import Path

from bsa import drawing_document, workspace
from bsa.module_contract import read_json
from bsa.roomair.native import verify_air
from bsa.split_system import ifc_survey
from . import (
    air_tables,
    bank_sheet,
    issue_audit,
    native,
    routed_air,
    routed_context,
    routed_revision,
    routed_sheets,
)
from .issue import digest, save


def build(model, source, sha):
    routed_air.fields(
        source, "schema ifc_sha256 source rooms limits clearance nodes circuits"
    )
    if (
        source["schema"] != "bsa.routed-air/1"
        or source["ifc_sha256"] != sha
        or not isinstance(source["source"], str)
        or not source["source"].strip()
    ):
        raise ValueError("Specify the routed design basis and original IFC digest")
    a = routed_air.compile_network(source)
    data = ifc_survey.survey(model, sha)
    routed_context.context(a, data, source)
    a.update(
        schema="bsa.routed-air-plan/1",
        ifc_sha256=sha,
        source=source["source"],
        design_accepted=False,
        construction_approved=False,
    )
    return a


def verify(plan, receipt):
    rooms = [r for level in plan["levels"] for r in level["boundaries"]]
    verify_air(plan, rooms, receipt, shared=True)
    if receipt["warnings"] or receipt["alerts"]:
        raise ValueError("Review Revit warnings and transaction alerts")
    survey = receipt["survey"]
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
    for mark, run in air_tables.terminal_branches(plan).items():
        terminal = receipt["items"][mark]
        duct = receipt["items"][run]
        tags.append(f"{mark} D{duct['mm']:g} {terminal['airflow']:g} m3/h")
    if sorted(tags) != sorted(" ".join(s.split()) for s in receipt["labels"]):
        raise ValueError("Reopened terminal label")
    return dict(rooms=len(rooms), openings=len(expected), terminal_notes=len(tags))


def run(model, design, out, *, revit, runner, autocad, revise_from=None):
    model, design, out = (Path(q).resolve() for q in (model, design, out))
    if (
        model.suffix.lower() != ".ifc"
        or not all(p.is_file() and workspace.allowed(p) for p in (model, design))
        or out.exists()
        or not workspace.intake_output(out)
        or revise_from is not None
        and out.is_relative_to(Path(revise_from).resolve())
    ):
        raise ValueError("Original IFC, design and fresh project directory required")
    hashes = [digest(p) for p in (model, design)]

    def unchanged():
        if hashes != [digest(p) for p in (model, design)]:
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
        if revise_from is not None:
            stage = "revision"
            order = source
            previous = routed_revision.bind(revise_from, out, hashes[0], order)
            source, automatic = routed_revision.amend(
                previous[0], previous[1], order["terminals"]
            )
            save(out / "design.json", source)
        design_hash = digest(out / "design.json")
        stage = "design"
        plan = build(model, source, hashes[0])
        plan["design_sha256"] = design_hash
        save(out / "plan.json", plan)
        unchanged()
        stage = "layout"
        # Prove we can place labels for this scope before starting a host.
        expected = {"items": {**plan["nodes"], **plan["ducts"]}}
        for _, doc in routed_sheets.drawings(plan, expected):
            drawing_document.validate(doc)
        stage = "model"
        receipt, status = native.author(
            {}, {}, plan, out, revit, runner, stage_only=True
        )
        if status != 0:
            raise ValueError("Check Revit author exit")
        checks = verify(plan, receipt)
        proof = issue_audit.certificate(out, staged=True)
        revision = {}
        if revise_from is not None:
            stage = "comparison"
            comparison = routed_revision.compare(
                previous, read_json(out / "plan.json"), receipt, order, automatic
            )
            save(out / "revision.json", comparison)
            revision = dict(
                previous_sha256=order["previous_sha256"],
                order_sha256=hashes[1],
                comparison_sha256=digest(out / "revision.json"),
                affected_circuits=comparison["affected_circuits"],
                automatic_returns=automatic,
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
                docs[name]["dimensioned_ducts_mm"] = routed_sheets.check_dimensions(
                    plan, receipt, index, target / "reopened/source-export.dxf"
                )
        stage = "check"
        if (
            not docs
            or issue_audit.certificate(out, staged=True) != proof
            or read_json(out / "design.json") != source
            or digest(out / "design.json") != design_hash
            or digest(out / filename) != hashes[1]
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
            **(dict(revision=revision) if revision else {}),
            plan_sha256=digest(out / "plan.json"),
            revit_exit_code=status,
            native_review=proof,
            checks=checks,
            drawings=docs,
            pressure_revisions=sum(
                len(r["changes"]) for r in plan["pressure"].values()
            ),
            source_holds=len(plan["source_pending"]),
            unselected_rooms=len(plan["unselected_rooms"]),
            coordination_cells=len(plan.get("room_cells", {})),
            unselected_cells=len(plan.get("unselected_cells", [])),
            design_accepted=False,
            construction_approved=False,
            visual_review="pending",
            scope="Specified round air circuits only. Check all source holds, other storeys, structure, access, loads, fan curves, noise, comfort, balancing and site measurements separately.",
        )
        stage = "promotion"
        # A failed plotting, comparison or evidence check leaves only a draft.
        final = out / "Air.rvt"
        if final.exists() or (out / "routed-issue.json").exists():
            raise ValueError("Unexpected prior issue at destination")
        (out / "host/Unissued.rvt").rename(final)
        if issue_audit.certificate(out) != proof:
            raise ValueError("Native evidence changed at promotion")
        save(out / "routed-issue.json", result)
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
