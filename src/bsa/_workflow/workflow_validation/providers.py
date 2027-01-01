"""Input checks for providers tasks."""

from pathlib import Path

from bsa import module_source

from ..engine import ProjectError
from ..workflow_artifacts import IFC_ARTIFACTS
from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_module_electrical_native(task: dict, context: ValidationContext) -> None:
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "requires_pass", "description"}:
        raise ProjectError("Native electrical task inherits rule producer only;replacement inputs forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "module_electrical_rules":
        raise ProjectError("Native electrical schematic requires earlier same-producer rule task")
    inputs.update(module_source(n) for n in ("module_electrical_native.py", "native_cad.py"))


def check_module_electrical_rules(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if "provider" in task:
        if task["provider"] != "bsa.electrical-path-rules":
            raise ProjectError("Supported registered electrical rule provider required")
        from ..module_runtime import method_paths
        from ..provider_workflow import get_provider

        inputs.update(method_paths(get_provider(task["provider"])))
    if set(task) - {
        "id",
        "kind",
        "depends_on",
        "topology",
        "basis",
        "pack",
        "sources",
        "requires_pass",
        "description",
        "provider",
    }:
        raise ProjectError("Electrical rules inherit exact module;replacement inputs forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "module_analysis":
        raise ProjectError("Electrical rules require earlier electrical module")
    from ..module_contract import read_json as read_module

    producer = prior[parent]
    if (
        read_module(local_path(root, producer["request"]))["capability"]
        != "analysis.electrical.single-phase-circuits"
    ):
        raise ProjectError("Electrical rules require supported single-phase module capability")
    directory = task.get("sources")
    if (
        not isinstance(directory, str)
        or Path(directory).is_absolute()
        or not (root / directory).resolve().is_relative_to(root)
    ):
        raise ProjectError("Plan-local official source directory required")
    from ..module_electrical_rules import paths as electrical_rule_paths

    files, _ = electrical_rule_paths(
        local_path(root, task.get("topology")),
        local_path(root, task.get("basis")),
        local_path(root, task.get("pack")),
        root / directory,
    )
    inputs.update(files)


def check_module_water_rules(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {
        "id",
        "kind",
        "depends_on",
        "basis",
        "pack",
        "sources",
        "requires_pass",
        "description",
        "provider",
    }:
        raise ProjectError("Water rules inherit exact native result;replacement inputs forbidden")
    if "provider" in task:
        if task["provider"] != "bsa.hvac-water-rules":
            raise ProjectError("Supported registered water rule provider required")
        from ..module_runtime import method_paths
        from ..provider_workflow import get_provider

        inputs.update(method_paths(get_provider(task["provider"])))
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "module_analysis":
        raise ProjectError("Water rules require earlier native water module")
    from ..module_contract import read_json as read_module

    producer = prior[parent]
    if read_module(local_path(root, producer["request"]))["capability"] != "analysis.water.ifc-steady-graph":
        raise ProjectError("Water rules require saved-native water graph capability")
    directory = task.get("sources")
    if (
        not isinstance(directory, str)
        or Path(directory).is_absolute()
        or not (root / directory).resolve().is_relative_to(root)
    ):
        raise ProjectError("Plan-local official rule source directory required")
    from ..module_water_rules import paths as water_rule_paths

    files, _ = water_rule_paths(
        local_path(root, task.get("basis")), local_path(root, task.get("pack")), root / directory
    )
    inputs.update(files)


def check_module_thermal_project(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "project", "binding", "requires_pass", "description"}:
        raise ProjectError("Thermal inheritance accepts producer,template and explicit mapping only")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "module_exchange":
        raise ProjectError("Thermal inheritance requires earlier module producer")
    project = local_path(root, task.get("project"))
    binding = local_path(root, task.get("binding"))
    inputs.update((project, binding))
    from ..thermal_binding import validate_contract

    mapping = read_json(binding)
    if set(mapping) != {"source", "spaces", "north_axis_deg"}:
        raise ProjectError("Thermal module mapping cannot bind native equipment")
    validate_contract(read_json(project), mapping)
    inputs.update(module_source(name) for name in ("module_thermal.py", "spatial_thermal_input.py"))


def check_provider_inputs(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    kind = task["kind"]
    if set(task) - {"id", "kind", "request", "provider", "depends_on", "requires_pass", "description"}:
        raise ProjectError(
            "Module task accepts a request and trusted provider ID only;runtime is host configuration"
        )
    from ..workflow_modules import inputs as module_inputs

    parent = task.get("depends_on")
    if kind == "module_analysis":
        from ..module_contract import read_json as read_module

        capability = read_module(local_path(root, task.get("request")))["capability"]
        if capability not in (
            "analysis.lighting.source-power-audit",
            "analysis.air.classified-allocation",
            "analysis.air.native-stub-friction",
            "analysis.electrical.single-phase-circuits",
            "analysis.air.rectangular-tree",
            "analysis.air.rectangular-ifc-tree",
            "analysis.water.steady-graph",
            "analysis.water.ifc-steady-graph",
        ):
            raise ProjectError("Supported numerical analysis capability required")
        if parent and capability == "analysis.air.native-stub-friction":
            if parent not in prior or prior[parent]["kind"] != "spatial_terminal_stubs":
                raise ProjectError("Native friction must inherit earlier short-stub producer")
        elif parent and (
            capability not in ("analysis.air.rectangular-ifc-tree", "analysis.water.ifc-steady-graph")
            or parent not in prior
            or prior[parent]["kind"] != "module_authoring"
        ):
            raise ProjectError("Bound budget requires earlier canonical module authoring producer")
    if kind == "module_authoring":
        if "depends_on" in task:
            raise ProjectError("Authoring module uses explicit project request,not inherited geometry")
        from ..module_contract import read_json as read_module

        if read_module(local_path(root, task.get("request")))["capability"] != "authoring.ifc.bim":
            raise ProjectError("Supported IFC authoring capability required")
    if (
        parent
        and not (kind == "module_analysis" and capability == "analysis.air.native-stub-friction")
        and (parent not in prior or prior[parent]["kind"] not in {*IFC_ARTIFACTS, "module_authoring"})
    ):
        raise ProjectError("Inherited spatial module requires earlier supported saved IFC producer")
    inputs.update(
        module_inputs(local_path(root, task.get("request")), task.get("provider"), inherited=bool(parent))
    )


RULES = (
    (("module_electrical_native",), check_module_electrical_native),
    (("module_electrical_rules",), check_module_electrical_rules),
    (("module_water_rules",), check_module_water_rules),
    (("module_thermal_project",), check_module_thermal_project),
    (("module_exchange", "module_authoring", "module_analysis"), check_provider_inputs),
)
