"""Route a cell brief through the normal private HVAC handoff and change flow."""

from pathlib import Path
import re

from bsa import workspace, revit_services
from bsa.module_contract import read_json
from bsa.roomair import delivery, staging, transmittal
from . import (
    issue_audit,
    routed_annual,
    routed_issue,
    routed_revision,
    room_layout,
    room_reselection,
)
from bsa.issue_files import digest, save

CHANGES = {room_reselection.CHANGE, "bsa.routed-air-change/1"}
SYSTEM = "routed"


def collect(root, receipt_sha256, out, model_sha256):
    """Keep only verification inputs. Never copy the authoring host directory."""
    files = {}

    def take(name, expected=None):
        transmittal.retain(files, root, root / name, expected)

    take("routed-issue.json", receipt_sha256)
    record = read_json(root / "routed-issue.json")
    source, plan, _ = routed_revision.sealed(root, out, receipt_sha256, model_sha256)
    if (
        "annual" not in record
        or not record["report"]["annual_simulation"]
        or "controls" not in source
        or source["controls"] != plan["controls"]
        or record["design_accepted"]
        or record["construction_approved"]
    ):
        raise ValueError("Expected a routed review package with annual evidence")
    if issue_audit.certificate(root, files=files) != record["native_review"]:
        raise ValueError("Changed native evidence")
    for name, value in {
        "layout.json": record["layout_sha256"],
        "design.json": record["design_sha256"],
        "initial-design.json": record["annual"]["initial_sha256"],
        "annual.json": record["annual"]["sha256"],
        "air-test.json": record["measurement_plan"]["sha256"],
        "Air performance.pdf": record["report"]["sha256"],
    }.items():
        take(name, value)
    if "revision" in record:
        take("change.json", record["revision"]["order_sha256"])
        take("revision.json", record["revision"]["comparison_sha256"])
    annual = read_json(root / "annual.json")
    jobs = {str(i): r["cases"] for i, r in enumerate(annual["trials"])}
    for i, t in enumerate(annual.get("capacity_trials", [])):
        jobs[f"capacity-{i}"] = t["cases"]
    jobs.update(combined=annual["combined"], issued=annual["issued"])
    for run, cases in jobs.items():
        for case in ("declared", "outdoors"):
            for name in routed_annual.FILES:
                take(f"annual/{run}/{case}/{name}", cases[case]["files"][name])
    for key, item in record["drawings"].items():
        if not re.fullmatch("M-[0-9]{3}", key):
            raise ValueError("Unexpected routed drawing identity")
        take(key + ".json")
        for ext in ("dwg", "pdf"):
            take(f"{key}/Drawing.{ext}", item[ext + "_sha256"])
        for name in (
            "Drawing.dxf",
            "drawing-result.json",
            "reopened/source-export.dxf",
        ):
            take(f"{key}/{name}")
    return files, record, annual


def review(record, annual, design):
    cases = record["annual"]["cases"]
    coverage = record.get("revision", {}).get("supply_coverage_change")
    missing_intake_dx = sorted(
        {
            c["unit"]
            for c in design["circuits"].values()
            if c["system"] == "OA"
            and "dx" not in design.get("services", {}).get(c["unit"], {})
        }
    )
    return dict(
        source_holds=record["source_holds"],
        visual_review=record["visual_review"],
        field_verified=False,
        thermal={case: v["failed"] for case, v in cases.items()},
        missing_outdoor_paths=cases["declared"]["missing_paths"],
        missing_plant=cases["declared"]["missing_plant"],
        missing_intake_dx=missing_intake_dx,
        **({"supply_coverage_change": coverage} if coverage is not None else {}),
        **(
            {"outlet_screen": record["outlet_screen"]}
            if "outlet_screen" in record
            else {}
        ),
        wet_without_drain={case: v["wet_without_drain"] for case, v in cases.items()},
        warnings={case: v["warnings"] for case, v in cases.items()},
        occupied_limits_h={
            case: {
                d["tag"]: d["occupied_limited_h"]
                for r in v["result"]["rooms"].values()
                for d in r["units"].values()
                if d.get("occupied_limited_h", 0) > 0
            }
            for case, v in annual["issued"].items()
        },
    )


def package(root, token, target, model_sha256, previous):
    files, record, annual = collect(root, token, target, model_sha256)
    hashes = transmittal.copy(root, target, files)
    (target / "Air performance.pdf").rename(target / "Performance.pdf")
    hashes["Performance.pdf"] = hashes.pop("Air performance.pdf")
    manifest = dict(
        schema="bsa.hvac-transmittal/1",
        system=SYSTEM,
        source_sha256=model_sha256,
        sha256=hashes,
        model="Air.rvt",
        report="Performance.pdf",
        sheets=sorted(record["drawings"]),
        previous_issue_sha256=record.get("revision", {}).get("previous_sha256"),
        previous_manifest_sha256=previous,
        visual_review=record["visual_review"],
        construction_approved=False,
        review_required=True,
        review_items=review(record, annual, read_json(root / "design.json")),
        new_host_run=False,
    )
    save(target / "transmittal.json", manifest)
    signature = digest(target / "transmittal.json")
    transmittal.verify(target, signature)
    routed_revision.sealed(target, root, token, model_sha256)
    return manifest, signature


def run(
    model,
    brief,
    out,
    *,
    weather,
    revit,
    runner,
    autocad,
    work=None,
    siting_seed=None,
    revise_from=None,
    previous_sha256=None,
):
    brief = Path(brief).resolve()
    if not workspace.allowed(brief) or not brief.is_file():
        raise ValueError("Select a project HVAC brief")
    brief_sha = digest(brief)
    command = read_json(brief)
    kind = command.get("schema")
    if kind not in {room_layout.SCHEMA, *CHANGES}:
        return delivery.run(
            model,
            brief,
            out,
            weather=weather,
            revit=revit,
            runner=runner,
            autocad=autocad,
            work=work,
            siting_seed=siting_seed,
            revise_from=revise_from,
            previous_sha256=previous_sha256,
        )
    model, weather, out = (Path(p).resolve() for p in (model, weather, out))
    job = staging.Staging(out, work)
    work = job.path
    previous = Path(revise_from).resolve() if revise_from else None
    if (
        siting_seed is not None
        or (kind in CHANGES) != (previous is not None)
        or (previous is not None) != (previous_sha256 is not None)
        or not previous
        and "simulation" not in command
    ):
        raise ValueError(
            "Supply a routed layout with simulation or a bound change with previous package and manifest"
        )
    if (
        any(not workspace.allowed(p) or not p.is_file() for p in (model, weather))
        or any(
            p.exists()
            or not workspace.intake_output(p)
            or (previous and p.is_relative_to(previous))
            for p in (out, work)
        )
        or out.is_relative_to(work)
        or work.is_relative_to(out)
    ):
        raise ValueError(
            "Select project inputs and fresh separate package and work directories"
        )

    def inputs():
        if previous:
            transmittal.verify(previous, previous_sha256)
            prior = read_json(previous / "transmittal.json")
            if (
                prior["system"] != SYSTEM
                or prior["source_sha256"] != digest(model)
                or prior["sha256"]["routed-issue.json"] != command["previous_sha256"]
            ):
                raise ValueError("Different prior routed issue")
        return dict(
            model=digest(model),
            brief=digest(brief),
            weather=digest(weather),
            previous=previous_sha256,
        )

    before = inputs()
    if brief_sha != before["brief"]:
        raise ValueError("HVAC brief changed during routing")
    job.create()
    record = dict(
        schema="bsa.hvac-delivery/1",
        system=SYSTEM,
        work=str(work),
        status="hold",
        inputs=before,
        review_required=True,
        construction_approved=False,
    )
    step = "issue"
    hosts = dict(revit=revit, runner=runner, autocad=autocad)
    try:
        root = work / "issue"
        result = routed_issue.run(
            model, brief, root, weather=weather, revise_from=previous, **hosts
        )
        if (
            result["ifc_sha256"] != before["model"]
            or (
                result["revision"]["order_sha256"]
                if previous
                else result["layout_sha256"]
            )
            != before["brief"]
            or read_json(root / "annual.json")["epw_sha256"] != before["weather"]
        ):
            raise ValueError("Routed inputs do not match the delivery request")
        token = result["receipt_sha256"]
        step = "package"
        job.capture_issue()
        stage = work / "package"
        manifest, signature = package(
            root, token, stage, before["model"], previous_sha256
        )
        labels = manifest["sheets"]
        step = "reopen"
        check = work / "check"
        fresh = revit_services.run(
            stage / "Air.rvt",
            check,
            drawings=[stage / k / "Drawing.dwg" for k in labels],
            **hosts,
        )
        step = "compare"
        job.capture_check()
        proof = delivery.compare(stage, check, labels, fresh)
        proof["manifest_sha256"] = signature
        save(work / "readback.json", proof)

        def unchanged():
            if (
                before != inputs()
                or digest(check / "reopen.json") != proof["reopen_sha256"]
                or read_json(work / "readback.json") != proof
            ):
                raise ValueError(
                    "Changed design inputs or native handoff during verification"
                )

        step = "handoff"
        out.parent.mkdir(parents=True, exist_ok=True)
        transmittal.publish(stage, out, signature, unchanged)
        step = "verify_handoff"
        job.finish(out, signature, proof, record)
    except Exception as exc:
        save(work / "hold.json", dict(record, step=step, reason=str(exc)))
        raise
    return dict(
        record,
        status="delivered_for_review",
        directory=str(out),
        manifest_sha256=signature,
        receipt_sha256=token,
        sheets=labels,
        review_items=manifest["review_items"],
        visual_review=result["visual_review"],
        readback=proof,
        report_pages=result["report"]["pages"],
        corrections=result["native_review"]["corrections"],
        annual=result["annual"],
        design_accepted=False,
    )
