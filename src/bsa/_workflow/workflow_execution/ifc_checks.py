"""Saved model, inventory, port and clash checks."""

import json

from ..engine import ProjectError
from ..workflow_artifacts import IFC_ARTIFACTS
from .context import Execution, Outcome, changed, file_hashes


def ifc_port_gap_review(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..ifc_port_inventory import inventory as ifc_port_inventory
    from ..ifc_port_inventory import review_status as ifc_review_status

    baseline = ctx.local(task["baseline"]) if "baseline" in task else None
    alignment = ctx.local(task["alignment"]) if "alignment" in task else None
    ifc_path = ctx.local(task["source"])
    payload = ifc_port_inventory(
        ifc_path,
        task["tolerance_m"],
        baseline=baseline,
        max_port_shift_m=task.get("max_port_shift_m"),
        alignment=alignment,
    )
    folder.mkdir()
    if task.get("export_bcf"):
        from ..ifc_port_bcf import write as write_port_bcf

        payload["bcf"] = write_port_bcf(
            payload, ifc_path, folder / "port-issues.bcf", baseline=baseline, alignment=alignment
        )
    (folder / "port-review.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    status, reason = ifc_review_status(payload)
    return Outcome(status, reason)


def revit_inventory_check(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..revit_connectivity import run

    basis = ctx.local(task["expected_connections"]) if "expected_connections" in task else None
    receipt = ctx.local(task["automation_receipt"]) if "automation_receipt" in task else None
    payload = run(
        ctx.local(task["inventory"]),
        ctx.local(task["model"]),
        folder / "diagnosis.json",
        task["tolerance_m"],
        expected_connections=basis,
        automation_receipt=receipt,
    )
    return Outcome(
        payload["diagnostic_status"],
        payload["scope"] + "; native host and complete-system acceptance remain pending",
    )


def ifc_network(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream IFC producer did not pass; hydraulic analysis not executed")
    from ..ifc_network import run

    source = (
        ctx.out / dependency / IFC_ARTIFACTS[ctx.tasks[dependency]["kind"]]
        if dependency
        else ctx.local(task["ifc"])
    )
    payload = run(*(ctx.local(task[k]) for k in ("project", "model", "binding")), source, folder)
    return Outcome("pass" if payload["calculated_checks_pass"] else "fail", payload["scope"])


def ifc_metadata(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream IFC producer did not pass; metadata edit not executed")
    if not ctx.host.ifcmcp_python:
        return Outcome("pending", "isolated IFC MCP Python runtime not supplied")
    from ..ifc_metadata import run

    source = (
        ctx.out / dependency / IFC_ARTIFACTS[ctx.tasks[dependency]["kind"]]
        if dependency
        else ctx.local(task["ifc"])
    )
    payload = run(source, ctx.local(task["patch"]), folder, ctx.host.ifcmcp_python)
    return Outcome("pass" if payload["calculated_checks_pass"] else "fail", payload["scope"])


def ifc_query(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream IFC producer did not pass; query not executed")
    if not ctx.host.ifcmcp_python:
        return Outcome("pending", "isolated IFC MCP Python runtime not supplied")
    from ..ifc_query import run

    source = (
        ctx.out / dependency / IFC_ARTIFACTS[ctx.tasks[dependency]["kind"]]
        if dependency
        else ctx.local(task["ifc"])
    )
    payload = run(source, ctx.local(task["requirements"]), folder, ctx.host.ifcmcp_python)
    return Outcome("pass" if payload["calculated_checks_pass"] else "fail", payload["scope"])


def ifc_preview(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream IFC producer did not pass; preview not executed")
    from ..ifc_preview import run

    source = (
        ctx.out / dependency / IFC_ARTIFACTS[ctx.tasks[dependency]["kind"]]
        if dependency
        else ctx.local(task["ifc"])
    )
    run(source, task["guid"], folder)
    return Outcome(
        "pass", "saved selected-element preview generated; visual review and engineering acceptance pending"
    )


def ids_check(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream IFC producer did not pass; IDS check not executed")
    from ..ids_check import run

    source = (
        ctx.out / dependency / IFC_ARTIFACTS[ctx.tasks[dependency]["kind"]]
        if dependency
        else ctx.local(task["ifc"])
    )
    payload = run(ctx.local(task["ids"]), source, folder)
    return Outcome("pass" if payload["calculated_checks_pass"] else "fail", payload["scope"])


def ifc_clash(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream IFC producer did not pass; no clash result fabricated")
    from ..clash import run

    source = (
        ctx.out / dependency / IFC_ARTIFACTS[ctx.tasks[dependency]["kind"]]
        if dependency
        else ctx.local(task["ifc"])
    )
    payload = run(source, ctx.local(task["policy"]), folder)
    if dependency in ctx.pins.rectangular and changed(ctx.pins.rectangular[dependency]):
        raise ProjectError("rectangular producer artifacts changed during clash check")
    status = "pass" if payload["calculated_checks_pass"] else "fail"
    reason = "saved IFC triangle clearance plus Manifold3D solid-overlap coverage with sourced contact exceptions; product fidelity and complete acceptance pending"
    if dependency in ctx.pins.rectangular:
        ctx.pins.rectangular[task["id"]] = file_hashes(folder)
    return Outcome(status, reason)


HANDLERS = {
    "ifc_port_gap_review": ifc_port_gap_review,
    "revit_inventory_check": revit_inventory_check,
    "ifc_network": ifc_network,
    "ifc_metadata": ifc_metadata,
    "ifc_query": ifc_query,
    "ifc_preview": ifc_preview,
    "ids_check": ids_check,
    "ifc_clash": ifc_clash,
}
