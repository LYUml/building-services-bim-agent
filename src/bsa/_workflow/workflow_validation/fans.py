"""Input checks for fans tasks."""

from pathlib import Path

from ..engine import ProjectError
from ..workflow_sources import local_path, read_json
from ..workspace import ROOT
from .context import ValidationContext


def check_tcf_fan_research(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from .. import (
        curve_interpolation,
        fan_interpolation_envelope,
        pump,
        rectangular_binding,
        rectangular_fan,
        tcf_fan_research,
    )

    if set(task) - {"id", "kind", "depends_on", "pdf", "extraction", "basis", "requires_pass", "description"}:
        raise ProjectError("source fan research inherits native inputs; replacements forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] not in (
        "rectangular_model_design",
        "rectangular_network_binding",
    ):
        raise ProjectError("source fan research requires earlier native rectangular producer")
    inputs.update(
        tcf_fan_research.sources(*(local_path(root, task.get(k)) for k in ("pdf", "extraction", "basis")))
    )
    inputs.update(
        Path(m.__file__).resolve()
        for m in (
            tcf_fan_research,
            fan_interpolation_envelope,
            curve_interpolation,
            rectangular_fan,
            pump,
            rectangular_binding,
        )
    )
    inputs.update(
        ROOT / "scripts" / name for name in ("check_tcf_interpolation.py", "extract_tcf_vectors.py")
    )


def check_fan_mechanical_limits(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from .. import fan_mechanical_limits, rectangular_fan_selection

    if set(task) - {"id", "kind", "depends_on", "record", "pdf", "basis", "requires_pass", "description"}:
        raise ProjectError("fan mechanical check inherits selected curve; replacement inputs forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "rectangular_fan_selection":
        raise ProjectError("mechanical fan check requires earlier fan selection")
    files = [local_path(root, task.get(k)) for k in ("record", "pdf", "basis")]
    inputs.update(files)
    inputs.update(Path(m.__file__).resolve() for m in (fan_mechanical_limits, rectangular_fan_selection))
    fan_mechanical_limits.speed_table(read_json(files[0]), files[1])


def check_rectangular_fan_selection(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from .. import (
        network,
        pump,
        rectangular_binding,
        rectangular_fan,
        rectangular_fan_selection,
        rectangular_network,
    )

    if set(task) - {"id", "kind", "depends_on", "catalogue", "requires_pass", "description"}:
        raise ProjectError("fan selection inherits native inputs; replacements forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] not in (
        "rectangular_model_design",
        "rectangular_network_binding",
    ):
        raise ProjectError("fan selection requires earlier rectangular native producer")
    catalogue = local_path(root, task.get("catalogue"))
    inputs.add(catalogue)
    rectangular_fan_selection.candidates(read_json(catalogue))
    inputs.update(rectangular_fan_selection.mechanical_context(catalogue)[0])
    from .. import fan_mechanical_limits

    inputs.add(Path(fan_mechanical_limits.__file__).resolve())
    inputs.update(
        Path(m.__file__).resolve()
        for m in (
            rectangular_fan_selection,
            rectangular_fan,
            rectangular_binding,
            rectangular_network,
            pump,
            network,
        )
    )


def check_circular_fan_metadata(task: dict, context: ValidationContext) -> None:
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "requires_pass", "description"}:
        raise ProjectError(
            "Airflow metadata inherits exact operating state; replacement model/values forbidden"
        )
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "circular_fan_operating_point":
        raise ProjectError("Airflow metadata needs earlier native circular fan operation")
    from .. import circular_fan_metadata

    inputs.add(Path(circular_fan_metadata.__file__).resolve())


def check_circular_fan_selection(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "catalogue", "requires_pass", "description"}:
        raise ProjectError("Circular fan selection inherits exact native pressure; replacements forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "route_pressure":
        raise ProjectError("Circular fan selection needs earlier checked pressure")
    from .. import circular_fan_selection, rectangular_fan_selection

    catalogue = local_path(root, task.get("catalogue"))
    inputs.add(catalogue)
    mechanical_files, _ = rectangular_fan_selection.mechanical_context(catalogue)
    inputs.update(mechanical_files)
    inputs.update(Path(plan) for plan in circular_fan_selection.method_pins())


def check_circular_fan_operating_point(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "curve", "requires_pass", "description"}:
        raise ProjectError(
            "Circular fan inherits exact pressure/native chain; replacement model/network forbidden"
        )
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] not in ("route_pressure", "circular_fan_selection"):
        raise ProjectError("Circular fan needs earlier checked pressure or selected catalogue candidate")
    from .. import (
        circular_fan,
        circular_fan_selection,
        network,
        pump,
        rectangular_fan,
        route_pressure,
    )

    if prior[parent]["kind"] == "circular_fan_selection":
        if "curve" in task:
            raise ProjectError("Selected fan consumer forbids replacement curve")
        inputs.update(Path(plan) for plan in circular_fan_selection.method_pins())
    else:
        curve = local_path(root, task.get("curve"))
        inputs.add(curve)
        rectangular_fan.validate_curve(read_json(curve))
    inputs.update(
        Path(m.__file__).resolve() for m in (circular_fan, rectangular_fan, pump, network, route_pressure)
    )


def check_rectangular_fan_operating_point(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from .. import (
        network,
        pump,
        rectangular_binding,
        rectangular_fan,
        rectangular_fan_binding,
        rectangular_fan_selection,
        rectangular_network,
    )

    if set(task) - {"id", "kind", "project", "depends_on", "curve", "requires_pass", "description"}:
        raise ProjectError("fan inherits native inputs; replacement model/study forbidden")
    inputs.update(
        Path(m.__file__).resolve()
        for m in (
            rectangular_fan,
            rectangular_network,
            pump,
            network,
            rectangular_fan_binding,
            rectangular_binding,
            rectangular_fan_selection,
        )
    )
    if task.get("depends_on"):
        parent = task["depends_on"]
        if (
            "project" in task
            or parent not in prior
            or prior[parent]["kind"]
            not in (
                "rectangular_model_design",
                "rectangular_network_binding",
                "rectangular_fan_selection",
                "module_analysis",
            )
        ):
            raise ProjectError(
                "native fan needs earlier rectangular producer/selection and no replacement project"
            )
        producer = prior[parent]
        if producer["kind"] == "module_analysis":
            from ..module_contract import read_json as read_module
            from ..module_fan import method_paths

            if (
                read_module(local_path(root, producer["request"]))["capability"]
                != "analysis.air.rectangular-ifc-tree"
            ):
                raise ProjectError(
                    "Fan requires saved-native bound budget;declared-only study is insufficient"
                )
            inputs.update(method_paths())
        selected_parent = prior[parent]["kind"] == "rectangular_fan_selection"
        if selected_parent and "curve" in task:
            raise ProjectError("selected fan curve is inherited; replacement forbidden")
    else:
        selected_parent = False
    if not selected_parent:
        curve = local_path(root, task.get("curve"))
        inputs.add(curve)
        rectangular_fan.validate_curve(read_json(curve))
    if not task.get("depends_on"):
        project = local_path(root, task.get("project"))
        inputs.add(project)
        rectangular_fan.prepare(read_json(project), read_json(curve))


RULES = (
    (("tcf_fan_research",), check_tcf_fan_research),
    (("fan_mechanical_limits",), check_fan_mechanical_limits),
    (("rectangular_fan_selection",), check_rectangular_fan_selection),
    (("circular_fan_metadata",), check_circular_fan_metadata),
    (("circular_fan_selection",), check_circular_fan_selection),
    (("circular_fan_operating_point",), check_circular_fan_operating_point),
    (("rectangular_fan_operating_point",), check_rectangular_fan_operating_point),
)
