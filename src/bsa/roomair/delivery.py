"""Produce one review package from project inputs. Reopen the exact handoff before publishing."""

from pathlib import Path
import json

from bsa import drawing_document, revit_services, workspace
from . import issue, staging, transmittal
from .transmittal import read, sha


def indexed(rows, label):
    result = {row["id"]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate native ID in " + label)
    return result


def capture(path):
    """ConnectorSet iteration order may change between two reads of one RVT."""
    data = read(path)
    data["elements"] = indexed(data["elements"], "model")
    for key, obj in data["elements"].items():
        obj["connectors"] = indexed(obj["connectors"], f"element {key}")
    return data


def native(package, folder, model):
    expected = read(package / "NativeReview/check.json")
    if model["sha256"] != sha(package / "Air.rvt") or model["revit_exit_code"]:
        raise ValueError("Different delivered model or unsuccessful Revit exit")
    for file, digest in (
        ("services.json", "capture_sha256"),
        ("physical-paths.json", "paths_sha256"),
        ("service-intersections.json", "interference_sha256"),
    ):
        if sha(folder / file) != model[digest]:
            raise ValueError("Changed readback " + file)
        if (
            file != "services.json"
            and read(folder / file)["capture_sha256"] != model["capture_sha256"]
        ):
            raise ValueError("Stale readback " + file)

    before = capture(package / "NativeReview/services.json")
    after = capture(folder / "services.json")
    if before != after:
        for key in sorted(before["elements"].keys() | after["elements"].keys()):
            if before["elements"].get(key) != after["elements"].get(key):
                raise ValueError(f"Changed native HVAC element or port on {key}")
        raise ValueError("Changed native schedules, systems or document evidence")

    # Recomputed inventory and path files include capture-specific hashes.
    for field in (
        "sha256",
        "ports",
        "physical_pairs",
        "traced_to_equipment",
        "condensate_routes",
        "air_schedules",
        "warnings",
    ):
        if expected["native"][field] != model[field]:
            raise ValueError("Native delivery mismatch in " + field)
    for field in (
        "unreadable_air_schedules",
        "open_ports",
        "assigned_but_zero_terminal_ports",
        "continuity_faults",
        "continuity_holds",
        "straight_overlaps",
        "skipped_runs",
        "condensate_ambiguous_ports",
        "condensate_untraced_ports",
        "condensate_faults",
        "condensate_holds",
        "condensate_warning_leads",
    ):
        if model[field]:
            raise ValueError(f"Native delivery check {field} = {model[field]}")
    if (
        model["ports"] != 2 * model["physical_pairs"]
        or model["ports"] != expected["checked_ports"]
        or model["traced_to_equipment"] != expected["terminal_routes"]
        or model["traced_to_equipment"] != model["air_terminal_ports"]
        or model["condensate_routes"] != expected["condensate_routes"]
    ):
        raise ValueError("Incomplete terminal or service path coverage")
    return dict(
        ports=model["ports"],
        terminals=model["traced_to_equipment"],
        condensate=model["condensate_routes"],
        cells=expected["flow_cells"],
        warnings=model["warnings"],
    )


def compare(package, folder, labels, result):
    receipt = folder / "reopen.json"
    token = sha(receipt)
    if read(receipt) != result:
        raise ValueError("Readback receipt differs from the new host result")
    proof = native(package, folder, result["model"])
    sheets = {}
    for i, (key, row) in enumerate(zip(labels, result["sheets"], strict=True), 1):
        export = folder / f"sheet-{i:02}/source-export.dxf"
        if (
            row["export"] != export.relative_to(folder).as_posix()
            or row["export_sha256"] != sha(export)
            or row["sha256"] != sha(package / key / "Drawing.dwg")
        ):
            raise ValueError("Different DWG or export " + key)
        check = drawing_document.audit(package / key / "Drawing.dxf", export)
        sheets[key] = check["model_entities"]
    if sha(receipt) != token:
        raise ValueError("Readback receipt changed during comparison")
    return dict(**proof, editable_entities=sheets, reopen_sha256=token)


def write(path, value):
    with path.open("x", encoding="utf8") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)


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
    """The ready directory appears only after a complete, matching host readback."""
    model, brief, weather, out = (
        Path(p).resolve() for p in (model, brief, weather, out)
    )
    job = staging.Staging(out, work)
    work = job.path
    previous = Path(revise_from).resolve() if revise_from else None
    seed = Path(siting_seed).resolve() if siting_seed is not None else None
    if seed and (previous or not workspace.allowed(seed) or not seed.is_file()):
        raise ValueError("Use a project siting seed only on a fresh design")
    if (
        any(not workspace.intake_output(p) or p.exists() for p in (out, work))
        or work.is_relative_to(out)
        or out.is_relative_to(work)
        or any(
            not workspace.allowed(p) or not p.is_file() for p in (model, brief, weather)
        )
        or (previous and any(p.is_relative_to(previous) for p in (out, work)))
    ):
        raise ValueError("Use project inputs and two separate new output directories")
    if bool(previous) != (previous_sha256 is not None):
        raise ValueError("Use the previous delivery and its separate receipt together")

    def unchanged():
        if previous:
            transmittal.verify(previous, previous_sha256)
        return dict(
            model=sha(model),
            brief=sha(brief),
            weather=sha(weather),
            previous=previous_sha256,
            **(dict(siting_seed=sha(seed)) if seed else {}),
        )

    sources = unchanged()
    hosts = dict(revit=revit, runner=runner, autocad=autocad)
    job.create()
    record = dict(
        schema="bsa.hvac-delivery/1",
        inputs=sources,
        work=str(work),
        status="hold",
        review_required=True,
        construction_approved=False,
    )
    step = "issue"
    try:
        issued = work / "issue"
        result = issue.run(
            model,
            brief,
            issued,
            weather=weather,
            revise_from=previous,
            siting_seed=seed,
            **hosts,
        )
        if result.get("status") == "hold" or (
            "issue" in result and result["issue"] is None
        ):
            record.update(step=step, design=result)
            write(work / "hold.json", record)
            return record
        step = "package"
        job.capture_issue()
        package = work / "package"
        report = transmittal.run(model, issued, package, revise_from=previous)
        token = report["manifest_sha256"]
        labels = report["sheets"]
        step = "reopen"
        folder = work / "check"
        fresh = revit_services.run(
            package / "Air.rvt",
            folder,
            drawings=[package / key / "Drawing.dwg" for key in labels],
            **hosts,
        )
        step = "compare"
        job.capture_check()
        proof = compare(package, folder, labels, fresh)

        def check_inputs():
            if unchanged() != sources:
                raise ValueError("Project input changed during delivery")
            if sha(folder / "reopen.json") != proof["reopen_sha256"]:
                raise ValueError("Host receipt changed during delivery")

        step = "handoff"
        proof["manifest_sha256"] = token
        write(work / "readback.json", proof)
        out.parent.mkdir(parents=True, exist_ok=True)
        transmittal.publish(package, out, token, check_inputs)
        step = "verify_handoff"
        job.finish(out, token, proof, record)
    except Exception as error:
        write(work / "hold.json", dict(record, step=step, reason=str(error)))
        raise
    return dict(
        record,
        status="delivered_for_review",
        directory=str(out),
        system=report["system"],
        manifest_sha256=token,
        sheets=labels,
        review_items=report["review_items"],
        visual_review=report["visual_review"],
        readback=proof,
        report_pages=result["report_pages"],
        corrections=result["native_review"]["corrections"],
        **(
            {"outdoor_siting": result["outdoor_siting"]}
            if "outdoor_siting" in result
            else {}
        ),
    )
