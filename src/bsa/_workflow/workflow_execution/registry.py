"""Fixed dispatch table. Plans can select a known task, never an import path."""

from collections.abc import Callable, Mapping
from types import MappingProxyType

from . import (
    drawings,
    electrical,
    fans,
    fittings,
    ifc_checks,
    ifc_drawings,
    models,
    networks,
    plumbing,
    providers,
    regulations,
    routing,
    simulation,
    spatial,
    supply_air,
    three_phase,
    water,
)
from .context import Execution, Outcome

Handler = Callable[[Execution, dict], Outcome]


def manual(ctx: Execution, task: dict) -> Outcome:
    return Outcome("pending", task.get("description", "manual engineering/visual verification required"))


def _registry(*groups: Mapping[str, Handler]) -> Mapping[str, Handler]:
    handlers = {"manual": manual}
    for group in groups:
        duplicates = handlers.keys() & group.keys()
        if duplicates:
            raise ValueError(f"Duplicate workflow task handlers: {sorted(duplicates)}")
        handlers.update(group)
    return MappingProxyType(handlers)


HANDLERS = _registry(
    drawings.HANDLERS,
    electrical.HANDLERS,
    fans.HANDLERS,
    fittings.HANDLERS,
    ifc_checks.HANDLERS,
    ifc_drawings.HANDLERS,
    models.HANDLERS,
    networks.HANDLERS,
    plumbing.HANDLERS,
    providers.HANDLERS,
    regulations.HANDLERS,
    routing.HANDLERS,
    simulation.HANDLERS,
    spatial.HANDLERS,
    supply_air.HANDLERS,
    three_phase.HANDLERS,
    water.HANDLERS,
)
