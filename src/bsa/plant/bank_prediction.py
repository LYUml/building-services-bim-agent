"""Bind proposed services to annual output before applying the common comparison."""

from copy import deepcopy

from . import bank_exhaust, bank_snapshot, bank_space, gravity_branch


def services(plan, result, b):
    """Reconcile exhaust energy and drain loading with the proposed installation."""
    state = dict(
        banks=plan["banks"],
        annual=result,
        openings=len(bank_space.openings(plan)),
    )
    if "separate_exhaust" in plan:
        state["separate_exhaust"] = plan["separate_exhaust"]
        bank_exhaust.reconcile(state)
    if "condensate" in plan:
        state["condensate"] = deepcopy(plan["condensate"])
        for unit, branch in state["condensate"]["lines"].items():
            branch.update(pipe="C" + unit, receiver="T" + unit)
        gravity_branch.compare_annual(state, b)
    if "heat_rejection" in plan:
        state["heat_rejection"] = plan["heat_rejection"]
    return state


def predicted(model, plan, result, b):
    """Use the same room, terminal and duty checks as a reopened installation."""
    return bank_snapshot.details(model, services(plan, result, b))
