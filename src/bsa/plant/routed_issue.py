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


def run(model, design, out, *, revit, runner, autocad):
    model, design, out = (Path(q).resolve() for q in (model, design, out))
    if (
        model.suffix.lower() != ".ifc"
        or not all(p.is_file() and workspace.allowed(p) for p in (model, design))
        or out.exists()
        or not workspace.intake_output(out)
    ):
        raise ValueError("Original IFC, design and fresh project directory required")
    hashes = [digest(p) for p in (model, design)]

    def unchanged():
        if hashes != [digest(p) for p in (model, design)]:
            raise ValueError("Routed issue source changed")

    out.mkdir(parents=True)
    stage = "design"
    try:
        source = read_json(design)
        plan = build(model, source, hashes[0])
        plan["design_sha256"] = hashes[1]
        save(out / "design.json", source)
        save(out / "plan.json", plan)
        unchanged()
        stage = "layout"
        # Prove we can place labels for this scope before starting a host.
        expected = {"items": {**plan["nodes"], **plan["ducts"]}}
        for _, doc in routed_sheets.drawings(plan, expected):
            drawing_document.validate(doc)
        stage = "model"
        receipt, status = native.author({}, {}, plan, out, revit, runner)
        if status != 0:
            raise ValueError("Check Revit author exit")
        checks = verify(plan, receipt)
        proof = issue_audit.certificate(out)
        stage = "drawings"
        docs = {}
        for name, doc in routed_sheets.drawings(plan, receipt):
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
        stage = "check"
        if (
            not docs
            or issue_audit.certificate(out) != proof
            or read_json(out / "design.json") != source
        ):
            raise ValueError("Native evidence changed")
        unchanged()
        result = dict(
            schema="bsa.routed-air-issue/1",
            status="issued_for_review",
            ifc_sha256=hashes[0],
            design_sha256=hashes[1],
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
            design_accepted=False,
            construction_approved=False,
            visual_review="pending",
            scope="Specified round air circuits only. Check all source holds, other storeys, structure, access, loads, fan curves, noise, comfort, balancing and site measurements separately.",
        )
        save(out / "routed-issue.json", result)
        return result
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
