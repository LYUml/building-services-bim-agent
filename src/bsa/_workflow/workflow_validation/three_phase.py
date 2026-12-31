"""Input checks for three phase tasks."""

from pathlib import Path

from ..project_inputs import ProjectError
from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_three_phase(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    if set(task) - {"id", "kind", "project", "requires_pass", "description"}:
        raise ProjectError("three-phase task requires project only; runtime is an explicit CLI option")
    from ..three_phase_bridge import inputs as three_phase_inputs

    inputs.update(three_phase_inputs(local_path(root, task.get("project"))))


def check_three_phase_ifc_project(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    if set(task) - {"id", "kind", "project", "ifc", "binding", "requires_pass", "description"}:
        raise ProjectError("IFC-derived study requires baseline project, IFC and binding only")
    from .. import three_phase_ifc, three_phase_ifc_project
    from ..three_phase_bridge import inputs as three_phase_inputs

    project = local_path(root, task.get("project"))
    inputs.update(three_phase_inputs(project))
    inputs.update(
        three_phase_ifc.inputs(
            project, local_path(root, task.get("ifc")), local_path(root, task.get("binding"))
        )
    )
    inputs.add(Path(three_phase_ifc_project.__file__).resolve())


def check_three_phase_producer(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    kind = task["kind"]
    if set(task) - (
        {"id", "kind", "depends_on", "ifc", "binding", "requires_pass", "description"}
        | (
            {"basis", "pack", "sources"}
            if kind == "three_phase_cable_regulations"
            else {"topology"}
            if kind == "three_phase_topology"
            else {"basis"}
            if kind == "three_phase_bend_limits"
            else {"policy"}
            if kind == "three_phase_coordination"
            else set()
        )
    ):
        raise ProjectError("three-phase IFC inherits study; replacement project forbidden")
    parent = task.get("depends_on")
    if (
        not isinstance(parent, str)
        or parent not in prior
        or prior[parent]["kind"] not in ("three_phase", "three_phase_ifc_project")
    ):
        raise ProjectError("three-phase IFC requires an earlier three_phase study")
    from .. import three_phase_drawing, three_phase_ifc

    producer = prior[parent]
    inputs.update(
        three_phase_ifc.inputs(
            local_path(root, producer["project"]),
            local_path(root, task.get("ifc")),
            local_path(root, task.get("binding")),
        )
    )
    inputs.add(Path(three_phase_drawing.__file__).resolve())
    if kind == "three_phase_topology":
        from ..three_phase_topology import inputs as topology_inputs

        inputs.update(
            topology_inputs(
                local_path(root, producer["project"]),
                local_path(root, task["ifc"]),
                local_path(root, task["binding"]),
                local_path(root, task.get("topology")),
            )
        )
    if kind == "three_phase_bend_limits":
        from ..cable_bend_limits import prepare as prepare_bend_limits

        _, limit_inputs = prepare_bend_limits(local_path(root, task.get("basis")))
        inputs.update(limit_inputs)
    if kind == "three_phase_coordination":
        from ..three_phase_coordination import inputs as coordination_inputs

        inputs.update(
            coordination_inputs(
                local_path(root, producer["project"]),
                local_path(root, task["ifc"]),
                local_path(root, task["binding"]),
                local_path(root, task.get("policy")),
            )
        )
    if kind == "three_phase_cable_regulations":
        from .. import cable_bend_regulations, regulations

        _, basis_files = cable_bend_regulations.prepare(local_path(root, task.get("basis")))
        pack = local_path(root, task.get("pack"))
        directory = task.get("sources")
        if (
            not isinstance(directory, str)
            or Path(directory).is_absolute()
            or not (root / directory).resolve().is_relative_to(root)
        ):
            raise ProjectError("contained official-source directory required")
        rules = read_json(pack)
        inputs.update(basis_files | {pack} | regulations.source_paths(rules, root / directory)
                      | regulations.method_paths(rules))


def check_three_phase_drawing(task: dict, context: ValidationContext) -> None:
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "requires_pass", "description"}:
        raise ProjectError("three-phase drawing inherits its study; replacement project/settings forbidden")
    parent = task.get("depends_on")
    if (
        not isinstance(parent, str)
        or parent not in prior
        or prior[parent]["kind"] not in ("three_phase", "three_phase_ifc_project")
    ):
        raise ProjectError("three-phase drawing requires an earlier three_phase study")
    from .. import three_phase_drawing

    inputs.add(Path(three_phase_drawing.__file__).resolve())


def check_cable_route_drawing(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {
        "id",
        "kind",
        "depends_on",
        "ifc",
        "binding",
        "settings",
        "native_settings",
        "obstacles",
        "requires_pass",
        "description",
    }:
        raise ProjectError("cable route drawing inherits its study; replacement project forbidden")
    parent = task.get("depends_on")
    if (
        not isinstance(parent, str)
        or parent not in prior
        or prior[parent]["kind"] != "three_phase_ifc_project"
    ):
        raise ProjectError("cable route drawing requires earlier IFC-derived study")
    from .. import cable_route_drawing, ifc_native, three_phase_drawing, three_phase_ifc
    from ..ifc_drawing import validate_settings as drawing_settings

    producer = prior[parent]
    inputs.update(
        three_phase_ifc.inputs(
            local_path(root, producer["project"]),
            local_path(root, task.get("ifc")),
            local_path(root, task.get("binding")),
        )
    )
    for field, validator in (
        ("settings", drawing_settings),
        ("native_settings", ifc_native.validate_settings),
    ):
        path = local_path(root, task.get(field))
        inputs.add(path)
        validator(read_json(path))
    inputs.update(Path(m.__file__).resolve() for m in (cable_route_drawing, ifc_native, three_phase_drawing))
    from ..cable_route_audit import inputs as cable_audit_inputs

    inputs.update(cable_audit_inputs())
    if "obstacles" in task:
        from ..obstacle_projection import inputs as obstacle_inputs

        inputs.update(obstacle_inputs(local_path(root, task["obstacles"])))


def check_three_phase_regulations(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "basis", "pack", "sources", "requires_pass", "description"}:
        raise ProjectError("three-phase rules inherit study; replacement project forbidden")
    parent = task.get("depends_on")
    if (
        not isinstance(parent, str)
        or parent not in prior
        or prior[parent]["kind"] not in ("three_phase", "three_phase_ifc_project")
    ):
        raise ProjectError("three-phase rules require earlier three_phase study")
    from .. import three_phase_drawing, three_phase_regulations

    _, basis_files = three_phase_regulations.basis_inputs(local_path(root, task.get("basis")))
    pack = local_path(root, task.get("pack"))
    directory = task.get("sources")
    if (
        not isinstance(directory, str)
        or Path(directory).is_absolute()
        or not (root / directory).resolve().is_relative_to(root)
    ):
        raise ProjectError("relative plan-local official source directory required")
    from ..regulations import method_paths, source_paths

    rules = read_json(pack)
    official = source_paths(rules, (root / directory).resolve())
    if any(not f.is_file() for f in official):
        raise ProjectError("download required official sources before workflow execution")
    inputs.update(
        basis_files
        | official
        | method_paths(rules)
        | {
            pack,
            Path(three_phase_regulations.__file__).resolve(),
            Path(three_phase_drawing.__file__).resolve(),
        }
    )


RULES = (
    (("three_phase",), check_three_phase),
    (("three_phase_ifc_project",), check_three_phase_ifc_project),
    (
        (
            "three_phase_ifc",
            "three_phase_topology",
            "three_phase_bend_limits",
            "three_phase_coordination",
            "three_phase_cable_regulations",
        ),
        check_three_phase_producer,
    ),
    (("three_phase_drawing",), check_three_phase_drawing),
    (("cable_route_drawing",), check_cable_route_drawing),
    (("three_phase_regulations",), check_three_phase_regulations),
)
