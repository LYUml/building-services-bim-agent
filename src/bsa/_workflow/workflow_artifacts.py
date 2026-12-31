"""Shared artifact names, inherited project paths and supporting evidence."""

from pathlib import Path

from .engine import ProjectError
from .workflow_sources import local_path

IFC_ARTIFACTS = {
    "duct_fitting_chain": "chain.ifc",
    "rectangular_tee_transitions": "assembly.ifc",
    "rectangular_transition": "transition.ifc",
    "rectangular_tee_assembly": "assembly.ifc",
    "rectangular_tee": "rectangular-tee.ifc",
    "concept_facade": "facade.ifc",
    "rectangular_model_design": "selected-coordination/bim/model.ifc",
    "rectangular_network_binding": "bim/model.ifc",
    "product_alignment": "alignment.ifc",
    "connector_ports": "placed-connector.ifc",
    "cad_ifc": "fitting.ifc",
    "product_ports": "placed-fitting.ifc",
    "tee_selection": "selected/assembly/assembly.ifc",
    "tee_assembly": "assembly.ifc",
    "ifc_metadata": "native/model.ifc",
    "selected_pump_ifc": "selected-model.ifc",
    "regulated_water_model": "selected-coordination/bim/model.ifc",
    "annual_energy_ifc": "analysis.ifc",
    "bim": "model.ifc",
    "network_coordination": "bim/model.ifc",
    "route_model": "bound/bim/model.ifc",
    "route_optimize": "selected/bound/bim/model.ifc",
    "route_ports": "route/selected/bound/bim/model.ifc",
    "route_join": "joined.ifc",
    "circular_fan_metadata": "Operating Airflow Study.ifc",
    "network_model_design": "selected-coordination/bim/model.ifc",
    "electrical_coordination": "bim/model.ifc",
    "electrical_lighting": "shared/bim/model.ifc",
    "pump_electrical": "model.ifc",
    "water_coordination": "model.ifc",
}
ROUTE_MODEL_ARTIFACTS = {
    "route_model": "model-input.json",
    "route_optimize": "selected/model-input.json",
    "route_ports": "route/selected/model-input.json",
}
NETWORK_ARTIFACTS = {
    "regulated_water_model": "selected-coordination/network-input.json",
    "network_coordination": "network-input.json",
    "network_design": "selected-network.json",
    "network_model_design": "selected-coordination/network-input.json",
}


def screening_project(task, tasks, root, out):
    """Resolve the exact screening scenario; reconcile inherited saved geometry."""
    parent = task.get("depends_on")
    if not parent:
        return local_path(root, task["project"])
    from .ifc_circulation_checks import verify_producer

    producer = next(x for x in tasks if x["id"] == parent)
    verify_producer(
        out / parent, local_path(root, producer["project"]), local_path(root, producer["binding"])
    )
    return out / parent / "network-input.json"


def three_phase_locations(root, out, producer):
    """Resolve inseparable project/study paths from a validated producer kind."""
    if producer["kind"] == "three_phase_ifc_project":
        return out / producer["id"] / "project.json", out / producer["id"] / "study"
    if producer["kind"] == "three_phase":
        return local_path(root, producer["project"]), out / producer["id"]
    raise ProjectError("not a three-phase numerical producer")


def requirement_support(requirement, tasks, artifacts):
    """Related calculation evidence never changes primary execution/acceptance."""
    return {
        name: dict(
            status=tasks[name]["status"],
            scope=tasks[name]["scope"],
            evidence=sorted(path for path in artifacts if path.startswith(name + "/")),
        )
        for name in requirement.get("supporting_tasks", [])
    }


def result_path(run, task):
    """Dependent providers retain their exchange in a separate folder."""
    return Path(run) / task["id"] / ("exchange/result.json" if task.get("depends_on") else "result.json")
