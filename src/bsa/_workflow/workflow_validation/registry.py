"""Only explicit, locally installed rules can authorize task kinds."""

from types import MappingProxyType

from ..engine import ProjectError
from . import (
    concept,
    contextual,
    diagnostics,
    drawings,
    electrical,
    fans,
    fittings,
    ifc,
    networks,
    plumbing,
    project,
    providers,
    rectangular,
    regulations,
    routing,
    simulation,
    spatial,
    supply_air,
    three_phase,
    water,
)
from .context import Rule, ValidationContext


def check_gates(task: dict, context: ValidationContext) -> None:
    kind = task["kind"]
    prior = context.prior
    if "allow_failed_baseline" in task and (
        kind != "circulation_pump_design"
        or type(task["allow_failed_baseline"]) is not bool
        or not task.get("depends_on")
    ):
        raise ProjectError("allow_failed_baseline requires inherited pump screening and a boolean")
    gates = task.get("requires_pass", [])
    if (
        not isinstance(gates, list)
        or any(not isinstance(g, str) or g not in prior for g in gates)
        or len(gates) != len(set(gates))
    ):
        raise ProjectError("requires_pass must list unique earlier task ids")


def _validated_kinds() -> dict[str, tuple[Rule, ...]]:
    # Check project / knowledge context first, then common gates, then adapter inputs.
    # A manual task still honors prior gates but has no adapter inputs.
    checks: dict[str, tuple[Rule, ...]] = {"manual": (check_gates,)}
    for kinds, check in contextual.RULES:
        for kind in kinds:
            checks[kind] = (check, check_gates)
    for group in (
        drawings.RULES,
        providers.RULES,
        spatial.RULES,
        project.RULES,
        rectangular.RULES,
        three_phase.RULES,
        simulation.RULES,
        diagnostics.RULES,
        plumbing.RULES,
        supply_air.RULES,
        fittings.RULES,
        regulations.RULES,
        water.RULES,
        routing.RULES,
        electrical.RULES,
        ifc.RULES,
        concept.RULES,
        fans.RULES,
        networks.RULES,
    ):
        for kinds, check in group:
            for kind in kinds:
                checks[kind] = (*checks.get(kind, (check_gates,)), check)
    return checks


VALIDATORS = MappingProxyType(_validated_kinds())
