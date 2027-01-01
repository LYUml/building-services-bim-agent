"""Shared artifact names, inherited project paths and supporting evidence."""

import os
from pathlib import Path

from .project_inputs import ProjectError, load_json, same_json
from .source_refs import file_hash as digest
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


MODULE_TASKS = ("module_exchange", "module_authoring", "module_analysis")
RULE_PROVIDERS = {
    "module_electrical_rules": "bsa.electrical-path-rules",
    "module_water_rules": "bsa.hvac-water-rules",
}
DIRECT_PROVIDERS = {"air_allocation": "bsa.classified-air-allocation"}
SELECTABLE_TASKS = (*MODULE_TASKS, *RULE_PROVIDERS, *DIRECT_PROVIDERS)


def selected_rule_provider(task, selection):
    provider = selection["providers"].get(task["id"], task.get("provider"))
    if provider is not None and provider != RULE_PROVIDERS.get(task["kind"]):
        raise ValueError("Compatible registered rule provider required for " + task["id"])
    return provider


def selection_record(tasks, overrides=None, disabled=()):
    """Canonicalize host choices against source tasks without loading providers."""
    known = {t["id"]: t for t in tasks if t["kind"] in SELECTABLE_TASKS}
    overrides = {} if overrides is None else overrides
    if not isinstance(overrides, dict) or set(overrides) - set(known):
        raise ValueError("Module overrides must name existing module tasks")
    if (not isinstance(disabled, (list, tuple)) or any(not isinstance(p, str) for p in disabled)
            or len(set(disabled)) != len(disabled)):
        raise ValueError("Unique disabled provider IDs required")
    if any(not isinstance(p, str) for p in overrides.values()):
        raise ValueError("Expected provider IDs")
    record = dict(schema="bsa.workflow-module-selection/1", providers=dict(overrides), disabled_providers=sorted(disabled))
    for task in known.values():
        if task["kind"] in RULE_PROVIDERS:
            selected_rule_provider(task, record)
        if task["kind"] in DIRECT_PROVIDERS and task["id"] in overrides:
            if overrides[task["id"]] != DIRECT_PROVIDERS[task["kind"]]:
                raise ValueError("Compatible direct analysis provider required")
    return record


def required_selection(tasks, report):
    """Only plans with no selectable tasks may omit a host selection."""
    if "module_selection" not in report and not any(t["kind"] in SELECTABLE_TASKS for t in tasks):
        return None
    selection = report.get("module_selection")
    if not isinstance(selection, dict):
        raise ValueError("Supported exact module host selection required")
    return selection


def validate_selection(tasks, selection):
    if not isinstance(selection, dict) or set(selection) != {"schema", "providers", "disabled_providers"}:
        raise ValueError("Supported exact module host selection required")
    if selection != selection_record(tasks, selection["providers"], selection["disabled_providers"]):
        raise ValueError("Noncanonical module host selection")


def check_allocation_selection(folder, selected):
    """A direct allocation has no module request or provider directory."""
    if not selected and ((folder / "request.json").exists() or (folder / "module").exists()):
        raise ValueError("Allocation provider evidence lacks its host selection")


def execution_status(result, kind):
    execution = result["execution"]["status"]
    if kind == "module_analysis" and execution == "completed":
        if result["payload_schema"] == "bsa.air-allocation/1":
            return "pass"
        if result["payload_schema"] not in (
            "bsa.lighting-source-audit/1", "bsa.straight-friction-components/1", "bsa.electrical-circuits/1",
            "bsa.air-budget/1", "bsa.bound-air-budget/1", "bsa.water-graph/1", "bsa.bound-water-graph/1",
        ):
            raise ValueError("Supported numerical analysis payload required")
        return result["payload"]["status"]
    return {"completed": "pass", "failed": "fail", "unavailable": "pending", "pending": "pending"}[execution]


def verify_selected_result(task, selection, result, status):
    """Compare a verified result with the requested provider and its recorded disposition."""
    provider = selection["providers"].get(task["id"], task.get("provider"))
    if status is not None and status != execution_status(result, task["kind"]):
        raise ValueError("Workflow task status contradicts retained module result")
    if result["provider"]["id"] != provider:
        raise ValueError("Executed module provider differs from host selection")
    disabled = provider in selection["disabled_providers"]
    recorded = any(d["code"] == "provider_disabled" for d in result["execution"]["diagnostics"])
    if disabled != recorded:
        raise ValueError("Executed module disable state differs from host selection")


def authored_artifact(path, result):
    """Resolve the native model and frame from an already verified authoring result."""
    if (result["execution"]["status"] != "completed" or result["payload_schema"] != "bsa.model-artifact/1"
            or result["payload"] is None or result["payload"]["model"]["format"] != "IFC4"):
        raise ValueError("Verified completed IFC4 model artifact required")
    payload = result["payload"]
    return (path.parent / payload["model"]["path"]).resolve(), payload["coordinate_frame"]


def authored_model(run, producer):
    """Open a verified IFC artifact without importing unrelated module providers."""
    from . import ifc_model_evidence
    from .module_runtime import SavedResult

    path = result_path(run, producer)
    return authored_artifact(path, SavedResult(path).verify(ifc_model_evidence))


def template_roles(capability):
    if capability == "analysis.air.native-stub-friction":
        return {"basis"}
    if capability in ("analysis.air.rectangular-ifc-tree", "analysis.water.ifc-steady-graph"):
        return {"project", "binding"}
    return {"binding"}


def inherited_sources(task, producer, template, run, authored):
    """Build the same source map for execution, independent replay and delivery review."""
    request = load_json(template)
    capability = request["capability"]
    if set(request["sources"]) != template_roles(capability):
        raise ValueError("Inherited module template has wrong source roles;replacement IFC forbidden")
    destination = (Path(run) / task["id"] / "request.json").resolve()
    sources = {}
    for role, row in request["sources"].items():
        path = (template.parent / row["path"]).resolve()
        if Path(row["path"]).is_absolute():
            raise ValueError("Relative module sources required")
        sources[role] = dict(path=os.path.relpath(path, destination.parent), sha256=row["sha256"])

    def source(path):
        return dict(path=os.path.relpath(path, destination.parent), sha256=digest(path))

    parent = Path(run) / producer["id"]
    if capability == "analysis.air.native-stub-friction":
        if producer["kind"] != "spatial_terminal_stubs":
            raise ValueError("Native friction requires exact earlier short-stub producer")
        sources["stubs"] = source((parent / "terminal-stubs.json").resolve())
    else:
        if producer["kind"] == "module_authoring":
            model, frame = authored_artifact(result_path(run, producer), authored)
            if not same_json(frame, request["coordinate_frame"]):
                raise ValueError("Authoring and spatial source frames differ")
        else:
            model = (parent / IFC_ARTIFACTS[producer["kind"]]).resolve()
        if task["kind"] == "module_analysis":
            sources["ifc"] = source(model)
            if capability != "analysis.water.ifc-steady-graph":
                if not authored or authored["capability"] != "authoring.ifc.bim":
                    raise ValueError("Canonical BIM project source required")
                authoring = Path(authored["request"]["path"])
                project = load_json(authoring)["sources"]["project"]
                sources["model"] = source((authoring.parent / project["path"]).resolve())
        else:
            sources = dict(ifc=source(model), binding=sources["binding"])
    return destination, dict(request, sources=sources)
