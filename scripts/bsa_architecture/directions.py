"""Allowed dependency directions for the application, independent of import time."""

# A new module defaults to engineering. Give adapters, renderers and coordinators
# explicit roles in their owning domains. Naming alone cannot prove purity.
ALLOWED = {
    "foundation": {"foundation"},
    "engineering": {"foundation", "engineering"},
    "adapter": {"foundation", "engineering", "adapter"},
    "drawing": {"foundation", "engineering", "drawing"},
    "report": {"foundation", "engineering", "drawing", "report"},
    "optimization": {"foundation", "engineering", "optimization"},
    "workflow": {"foundation", "engineering", "adapter", "drawing", "report", "optimization", "workflow"},
    "interface": {
        "foundation",
        "engineering",
        "adapter",
        "drawing",
        "report",
        "optimization",
        "workflow",
        "interface",
    },
}

# SDK boundaries are checked even if the library is only imported inside a function.
EXTERNAL = {
    "adapter": {"bpy", "ifcopenshell", "openstudio", "rhino3dm", "win32com", "pythoncom", "pyrevit"},
    "drawing": {"ezdxf", "reportlab", "fitz", "pypdf"},
    "interface": {"mcp"},
}

FOUNDATION = {
    "project_inputs",
    "issue_files",
    "source_refs",
    "workspace",
    "work_area",
    "module_contract",
    "runtime_logs",
    "runtime_evidence",
    "verification_scope",
    "candidate_evidence",
    "packaged_source",
    "release_source",
    "reference_library",
    "cli_errors",
}

ADAPTERS = {
    "distribution_model",
    "model_adapters",
    "ubuntu_energyplus",
    "moosas_runtime",
    "moosas",
    "bim",
    "olefile",
    "autocad_source",
    "dwg_readback",
    "native_cad",
    "native_case_reader",
    "ids_check",
    "osm_records",
    "epanet",
    "readback_ifc",
    "routing_site",
    "revit_services",
    "rfa_metadata",
}

# Multi-stage operations own the choice of hosts, engineering inputs and outputs.
COORDINATORS = {
    "codex_setup",
    "check_runner",
    "coordination_tools",
    "doctor",
    "project_skills",
    "upstream_tests",
    "drawing_upstreams",
    "modules",
    "host_runtime",
    "public_floor",
    "residential_issue",
    "storey_issue",
    "air_floor_issue",
    "coordination_recovery",
    "model_exchange",
    "dwelling_delivery",
    "changes",
    "providers",
    "hvac_project",
    "hvac_refresh",
    "hvac_compare",
    "hvac_package",
    "electrical_project",
    "source_network_delivery",
    "annual_evaluator",
}

DRAWINGS = {
    "plant.bank_annotation",
    "plant.bank_schematic",
    "plant.air_register",
    "plant.drain_register",
    "plant.routed_sections",
    "plant.routed_details",
    "plant.routed_schematic",
    "plant.routed_penetrations",
    "plant.outlet_schedule",
    "split_system.labels",
    "split_system.detail",
    "split_system.schematic",
    "split_system.footprint_plate",
    "split_system.enclosure_plate",
    "split_system.sheet_sets",
    "split_system.sanitary_elevations",
    "roomair.frame",
    "storey_callouts",
    "air_floor_labels",
    "vav_schedule",
    "source_network_tags",
    "split_system.field_book",
}


def role(src):
    if src.name == "bsa" or src.group[4:] in FOUNDATION:
        return "foundation"
    group = src.group[4:]
    name = src.name[4:]
    leaf = name.split(".")[-1]
    if name in {"distribution_model.project", "system_design.takeoff", "system_design.pressure"}:
        return "engineering"
    if name in {
        "system_design.evidence",
        "system_design.lighting",
        "system_design.occupied",
        "system_design.thermal",
        "system_design.thermal_input",
    } or group.endswith("_workflow"):
        return "workflow"
    if group == "services_model":
        return "adapter"
    if (
        group in {"cli", "worker_transport"}
        or group.endswith("_cli")
        or group.startswith("mcp_")
        or group.endswith("_mcp")
    ):
        return "interface"
    if (
        src.domain == "workflow"
        or group in COORDINATORS
        or name == "roomair.coordination"
        or leaf in {"workflow", "delivery", "transmittal", "issue"}
        or leaf.endswith(("_workflow", "_issue", "_delivery"))
    ):
        return "workflow"
    if (
        name in ADAPTERS
        or group in {"model_adapters", "moosas", "moosas_runtime", "revit_services", "ubuntu_energyplus"}
        or leaf.startswith(("ifc_", "revit_", "native_storey_"))
        or leaf.endswith(("_ifc", "_native"))
        or leaf == "native"
        or name == "routing_site.models"
    ):
        return "adapter"
    if leaf in {"report", "reports"} or leaf.endswith(("_report", "_reports", "_report_pdf")):
        return "report"
    if (
        src.domain == "cad"
        or name in DRAWINGS
        or leaf in {"sheet", "sheets", "drawing", "drawings"}
        or leaf.endswith(("_sheet", "_sheets", "_drawing", "_drawings"))
    ):
        return "drawing"
    if src.domain == "optimization" or name.startswith("roomair.optimization"):
        return "optimization"
    return "engineering"


def violations(modules, rows):
    roles = {k: role(v) for k, v in modules.items()}
    sdks = {lib: kind for kind, packages in EXTERNAL.items() for lib in packages}
    for row in rows:
        current = roles[row.source]
        if row.origin == "internal":
            target = roles[row.target]
            if row.physical:
                yield "physical", row
            if target not in ALLOWED[current]:
                yield f"direction/{current}/{target}", row
        elif row.origin == "third-party":
            sdk = sdks.get(row.target.partition(".")[0])
            if sdk and sdk not in ALLOWED[current]:
                yield f"sdk/{current}/{sdk}", row
        elif row.origin == "computed":
            yield "computed", row
