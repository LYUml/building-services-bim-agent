"""Input checks for ifc tasks."""

from bsa import module_source

from ..engine import ProjectError
from ..workflow_artifacts import IFC_ARTIFACTS, ROUTE_MODEL_ARTIFACTS
from ..workflow_methods import bim_method_paths
from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_ifc_source(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    kind = task["kind"]
    if kind == "ifc_preview":
        if set(task) - {"id", "kind", "guid", "ifc", "depends_on", "requires_pass", "description"}:
            raise ProjectError("unexpected IFC preview task fields")
        if not isinstance(task.get("guid"), str) or len(task["guid"]) != 22:
            raise ProjectError("explicit IFC preview GlobalId required")
        inputs.update(bim_method_paths(task))
    elif kind == "ifc_network":
        from ..network_binding import prepare

        network_paths = [local_path(root, task.get(k)) for k in ("project", "model", "binding")]
        inputs.update(network_paths)
        prepare(*(read_json(plan) for plan in network_paths))
    elif kind == "ifc_metadata":
        inputs.add(local_path(root, task.get("patch")))
    elif kind == "ifc_query":
        from ..ifc_query import validate

        query_requirements = local_path(root, task.get("requirements"))
        inputs.add(query_requirements)
        validate(read_json(query_requirements))
    elif kind == "ids_check":
        inputs.add(local_path(root, task.get("ids")))
    elif kind == "ifc_clash":
        from ..clash import validate_policy

        policy = local_path(root, task.get("policy"))
        inputs.add(policy)
        validate_policy(read_json(policy))
    elif kind in ("ifc_drawing", "ifc_route_drawing"):
        from ..ifc_drawing import validate_settings

        inputs.add(module_source("ifc_drawing.py"))
        settings = local_path(root, task.get("settings"))
        inputs.add(settings)
        validate_settings(read_json(settings))
        if kind == "ifc_route_drawing":
            from ..bim import validate as validate_bim

            inputs.update(
                module_source(name)
                for name in (
                    "ifc_route_drawing.py",
                    "ifc_route_source.py",
                    "circular_geometry.py",
                    "circular_elbow.py",
                    "route_dxf.py",
                    "route_annotations.py",
                    "route_annotation_audit.py",
                    "cad_path_checks.py",
                    "cad_overlay.py",
                )
            )
            if "model" in task:
                source_model = local_path(root, task.get("model"))
                inputs.add(source_model)
                validate_bim(read_json(source_model))
            elif (
                not task.get("depends_on")
                or task["depends_on"] not in prior
                or prior[task["depends_on"]]["kind"] not in ROUTE_MODEL_ARTIFACTS
            ):
                raise ProjectError(
                    "Route drawing needs explicit model or earlier route producer model inheritance"
                )
    elif kind == "ifc_views":
        from ..ifc_views import validate_settings

        settings = local_path(root, task.get("settings"))
        inputs.add(settings)
        validate_settings(read_json(settings))
        inputs.update(
            module_source(name) for name in (
                "ifc_views.py", "ifc_drawing.py", "ifc_native.py", "cad_overlay.py", "cad_path_checks.py"
            )
        )
        if read_json(settings).get("annotation_mode") == "keyed-schedule":
            inputs.update(module_source(name) for name in ("view_tags.py", "route_annotations.py"))
    elif kind == "annual_energy_ifc":
        from ..annual_energy import read_weather
        from ..thermal_binding import validate_contract

        binding = local_path(root, task.get("binding"))
        inputs.add(binding)
        data = read_json(local_path(root, task["project"]))
        validate_contract(data, read_json(binding))
        weather = local_path(root, task.get("weather"))
        inputs.add(weather)
        read_weather(weather, data["weather"], data["calendar_year"])
    else:
        from ..water_binding import validate_contract

        binding = local_path(root, task.get("binding"))
        inputs.add(binding)
        validate_contract(read_json(local_path(root, task["project"])), read_json(binding))
    if bool(task.get("ifc")) == bool(task.get("depends_on")):
        raise ProjectError("IFC task requires exactly one source IFC or earlier model dependency")
    if task.get("depends_on"):
        dependency = task["depends_on"]
        if dependency not in prior or (
            prior[dependency]["kind"] not in IFC_ARTIFACTS
            and not (kind == "ifc_views" and prior[dependency]["kind"] == "module_authoring")
        ):
            raise ProjectError("IFC dependency must be an earlier supported IFC producer")
    else:
        ifc_source = local_path(root, task.get("ifc"))
        inputs.add(ifc_source)
        if ifc_source.suffix.lower() != ".ifc":
            raise ProjectError("task source must be IFC")


def check_ifc_views_native(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    inputs.update(
        module_source(name)
        for name in (
            "ifc_views.py",
            "ifc_native.py",
            "native_cad.py",
            "cad_intake.py",
            "cad_overlay.py",
            "cad_path_checks.py",
            "cad_sheet.py",
            "pdf_geometry.py",
        )
    )
    if bool(task.get("manifest")) == bool(task.get("depends_on")):
        raise ProjectError("native views require exactly one multiview manifest or earlier producer")
    if task.get("depends_on"):
        if task["depends_on"] not in prior or prior[task["depends_on"]]["kind"] != "ifc_views":
            raise ProjectError("native multiview dependency must be an earlier ifc_views task")
    else:
        from ..ifc_views import verify_manifest

        manifest = local_path(root, task["manifest"])
        data = verify_manifest(manifest)
        inputs.add(manifest)
        inputs.update((manifest.parent / name).resolve() for name in data["artifacts"])


def check_ifc_equipment(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from ..ifc_equipment import validate_settings

    settings = local_path(root, task.get("settings"))
    inputs.add(settings)
    validate_settings(read_json(settings))
    dependency = task.get("depends_on")
    if dependency:
        if (
            task.get("ifc")
            or task.get("report")
            or dependency not in prior
            or prior[dependency]["kind"] != "annual_energy_ifc"
        ):
            raise ProjectError("equipment drawing dependency must be an earlier IFC annual producer")
    else:
        inputs.add(local_path(root, task.get("ifc")))
        inputs.add(local_path(root, task.get("report")))


def check_ifc_native(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    inputs.update(
        module_source(name)
        for name in (
            "ifc_native.py", "native_cad.py", "cad_intake.py", "cad_overlay.py",
            "cad_path_checks.py", "cad_sheet.py", "pdf_geometry.py",
        )
    )
    from ..ifc_native import validate_settings

    settings = local_path(root, task.get("settings"))
    inputs.add(settings)
    validate_settings(read_json(settings))
    if bool(task.get("dxf")) == bool(task.get("depends_on")):
        raise ProjectError("native IFC diagram requires exactly one DXF or earlier drawing dependency")
    if task.get("depends_on"):
        if task["depends_on"] not in prior or prior[task["depends_on"]]["kind"] not in (
            "tee_drawing",
            "ifc_drawing",
            "ifc_route_drawing",
            "ifc_equipment",
        ):
            raise ProjectError("native IFC dependency must be an earlier supported drawing task")
    else:
        diagram_source = local_path(root, task.get("dxf"))
        inputs.add(diagram_source)
        if diagram_source.suffix.lower() != ".dxf":
            raise ProjectError("native diagram source must be DXF")


RULES = (
    (
        (
            "ifc_preview",
            "ifc_network",
            "ifc_metadata",
            "ifc_query",
            "ids_check",
            "ifc_clash",
            "ifc_drawing",
            "ifc_route_drawing",
            "ifc_views",
            "water_coordination",
            "annual_energy_ifc",
        ),
        check_ifc_source,
    ),
    (("ifc_views_native",), check_ifc_views_native),
    (("ifc_equipment",), check_ifc_equipment),
    (("ifc_native",), check_ifc_native),
)
