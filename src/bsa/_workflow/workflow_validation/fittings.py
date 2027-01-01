"""Input checks for fittings tasks."""

from pathlib import Path

from .. import duct_fitting_basis
from ..engine import ProjectError
from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_product_alignment(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "junction_from", "connector_from", "basis", "requires_pass", "description"}:
        raise ProjectError("alignment inherits source placement tasks; replacement inputs forbidden")
    for field, expected in (("junction_from", "product_ports"), ("connector_from", "connector_ports")):
        parent = task.get(field)
        if parent not in prior or prior[parent]["kind"] != expected:
            raise ProjectError("alignment requires earlier matching placement producers")
    inputs.add(local_path(root, task.get("basis")))


def check_alignment_native(task: dict, context: ValidationContext) -> None:
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "requires_pass", "description"}:
        raise ProjectError("native comparison inherits alignment and both source bundles")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "product_alignment":
        raise ProjectError("native comparison requires earlier product alignment")


def check_cad_ifc(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    if set(task) - {"id", "kind", "drawing", "basis", "requires_pass", "description"}:
        raise ProjectError("CAD IFC uses explicit drawing/basis and the workflow engine only")
    inputs.update(local_path(root, task.get(k)) for k in ("drawing", "basis"))


def check_connector_ports(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "basis", "requires_pass", "description"}:
        raise ProjectError("connector ports inherit conversion; replacement inputs forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "cad_ifc":
        raise ProjectError("connector ports require an earlier cad_ifc producer")
    inputs.add(local_path(root, task.get("basis")))


def check_product_ports(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "basis", "requires_pass", "description"}:
        raise ProjectError("product ports inherit the conversion; replacement inputs forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "cad_ifc":
        raise ProjectError("product ports require an earlier cad_ifc producer")
    basis = local_path(root, task.get("basis"))
    inputs.add(basis)
    nested = read_json(basis).get("passage_basis")
    if not isinstance(nested, str) or Path(nested).is_absolute():
        raise ProjectError("relative product passage basis required")
    inputs.add(local_path(root, str(basis.relative_to(root).parent / nested)))


def check_tee_selection(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from ..tee_selection import prepare

    _, _, selection_files = prepare(local_path(root, task.get("catalogue")))
    inputs.update(selection_files)
    if any(k in task for k in ("depends_on", "ifc", "tee_spec", "assembly_spec", "basis", "control")):
        raise ProjectError("selection inherits only catalogue sources")


def check_duct_fitting_data(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "requires_pass", "description", "basis"}:
        raise ProjectError("fitting data inherits exact chain; replacement flow or model forbidden")
    if task.get("depends_on") not in prior or prior[task["depends_on"]]["kind"] != "duct_fitting_chain":
        raise ProjectError("fitting data requires earlier duct_fitting_chain")
    _, source_pins = duct_fitting_basis.prepare(local_path(root, task.get("basis")))
    inputs.update(duct_fitting_basis.methods())
    inputs.update(Path(plan) for plan in source_pins)


def check_duct_chain_analysis(task: dict, context: ValidationContext) -> None:
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "requires_pass", "description"}:
        raise ProjectError(
            "duct chain analysis inherits exact producer; replacement geometry, flow and air forbidden"
        )
    if task.get("depends_on") not in prior or prior[task["depends_on"]]["kind"] != "duct_fitting_chain":
        raise ProjectError("duct chain analysis requires an earlier duct_fitting_chain")


def check_duct_fitting_chain(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    if set(task) - {"id", "kind", "project", "requires_pass", "description"}:
        raise ProjectError("duct chain requires its complete source project; replacement IFC forbidden")
    from ..duct_chain_sources import collect_sources

    inputs.update(collect_sources(local_path(root, task.get("project")), verify=context.verify_workflow))


def check_rectangular_tee_transitions(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    if set(task) - {"id", "kind", "project", "requires_pass", "description"}:
        raise ProjectError(
            "tee-transition composition requires explicit source project; replacement IFC forbidden"
        )
    from ..rectangular_tee_transitions import prepare as prepare_composition

    composition_source = local_path(root, task.get("project"))
    composition_project, _, composition_tee, _, _ = prepare_composition(composition_source)
    inputs.update((composition_project, composition_tee))


def check_rectangular_transition(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    if set(task) - {"id", "kind", "project", "requires_pass", "description"}:
        raise ProjectError(
            "rectangular transition requires explicit source project; replacement IFC forbidden"
        )
    from ..rectangular_transition import validate as validate_transition

    transition_source = local_path(root, task.get("project"))
    inputs.add(transition_source)
    validate_transition(read_json(transition_source))


def check_rectangular_tee_assembly(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    if set(task) - {"id", "kind", "tee_spec", "assembly_spec", "requires_pass", "description"}:
        raise ProjectError(
            "rectangular tee assembly requires explicit source specs; replacement IFC forbidden"
        )
    from ..rectangular_tee import validate as validate_tee
    from ..rectangular_tee_assembly import validate as validate_assembly

    tee_source = local_path(root, task.get("tee_spec"))
    assembly_source = local_path(root, task.get("assembly_spec"))
    inputs.update((tee_source, assembly_source))
    validate_tee(read_json(tee_source))
    validate_assembly(read_json(assembly_source))


def check_rectangular_tee(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    if set(task) - {"id", "kind", "project", "requires_pass", "description"}:
        raise ProjectError("rectangular tee requires explicit source project; replacement IFC forbidden")
    from ..rectangular_tee import validate

    tee_source = local_path(root, task.get("project"))
    inputs.add(tee_source)
    validate(read_json(tee_source))


def check_tee_assembly(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    inputs.update(local_path(root, task.get(k)) for k in ("tee_spec", "assembly_spec"))
    if any(k in task for k in ("depends_on", "ifc")):
        raise ProjectError("tee assembly uses explicit source specs")


def check_tee_analysis(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    kind = task["kind"]
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] not in (
        ("tee_assembly", "tee_selection") if kind == "tee_drawing" else ("tee_assembly",)
    ):
        raise ProjectError("tee losses require an earlier tee_assembly")
    if any(k in task for k in ("ifc", "model", "tee_spec", "assembly_spec")):
        raise ProjectError("tee losses inherit producer IFC and specs; replacement inputs forbidden")
    if kind != "tee_drawing":
        inputs.add(local_path(root, task.get("basis")))
    if kind == "tee_split":
        inputs.add(local_path(root, task.get("control")))


RULES = (
    (("product_alignment",), check_product_alignment),
    (("alignment_native",), check_alignment_native),
    (("cad_ifc",), check_cad_ifc),
    (("connector_ports",), check_connector_ports),
    (("product_ports",), check_product_ports),
    (("tee_selection",), check_tee_selection),
    (("duct_fitting_data",), check_duct_fitting_data),
    (("duct_chain_analysis",), check_duct_chain_analysis),
    (("duct_fitting_chain",), check_duct_fitting_chain),
    (("rectangular_tee_transitions",), check_rectangular_tee_transitions),
    (("rectangular_transition",), check_rectangular_transition),
    (("rectangular_tee_assembly",), check_rectangular_tee_assembly),
    (("rectangular_tee",), check_rectangular_tee),
    (("tee_assembly",), check_tee_assembly),
    (("tee_losses", "tee_pressure", "tee_split", "tee_drawing"), check_tee_analysis),
)
