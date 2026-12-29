"""Measure a limited adaptive search against all observed finite alternatives."""

from math import comb

from .policy import validate
from .regret import Regret, as_score
from .search import _sweep


def _chance(total, count, successes):
    """Probability of drawing any target after a mandatory, unsuccessful baseline."""
    n, k = total - 1, count - 1
    if n == 0 or k == 0 or successes == 0:
        return 0.0
    if n - successes < k:
        return 1.0
    ways = comb(n, k)
    return (ways - comb(n - successes, k)) / ways


def compare(saved, domain, policy, ranked, budget, *, priority_order=None, regret=None):
    """Reveal one result per request. The full front is used only for scoring afterwards."""
    if not saved["search_complete"]:
        raise ValueError("A complete catalogue is required to measure a limited search")
    total = validate(policy, domain)
    if total != saved["space_size"] or total != len(saved["candidates"]):
        raise ValueError("Search coverage differs from the recorded catalogue")
    if type(budget) is not int or not 1 <= budget <= total:
        raise ValueError(f"Use a benchmark budget from 1 to {total}")
    names = sorted(domain.variables)

    def key(choices):
        return tuple(choices[k] for k in names)

    source = {key(row["choices"]): row for row in saved["candidates"]}
    visited = {}

    def observe(uid, choices):
        row = source[key(choices)]
        visited[uid] = row["id"]
        # Original evaluator findings and hard constraints are fixed. The
        # current policy adds only the new constraints, including in feedback.
        return dict(metrics=row["metrics"], failures=row["failures"], details={})

    limited = _sweep(policy, domain, observe, total, budget, adaptive=True, priority_order=priority_order)
    if regret is not None and limited["pareto_ids"]:
        # No catalogue-wide ideal may influence visits or the choice on the sample.
        ids = set(limited["pareto_ids"])
        subset = [row for row in limited["candidates"] if row["id"] in ids]
        local = Regret(subset, policy["objectives"]).rank(subset)
        limited.update(pareto_ids=[row["id"] for row in local], selected_id=local[0]["id"])
    front = {row["id"] for row in ranked}
    best = ranked[0] if ranked else None
    optimal = (set(regret.optimal_ids(ranked)) if regret is not None else
               {row["id"] for row in ranked if row["score"] == best["score"]})
    sampled = next((row for row in limited["candidates"] if row["id"] == limited["selected_id"]), None)
    order = list(visited.values())
    found = [visited[uid] for uid in limited["pareto_ids"] if visited[uid] in front]
    baseline = saved["baseline_id"]
    positions = {uid: i for i, uid in enumerate(order, 1)}
    chance = None
    if best:
        chance = 1.0 if baseline in optimal else _chance(total, budget, len(optimal))

    gap = None
    if sampled and not priority_order:
        gap = (as_score(regret.loss(sampled) - regret.loss(best)) if regret is not None
               else sampled["score"] - best["score"])
    return dict(
        method="adaptive", budget=budget, reference_count=total,
        feasible_count=limited["feasible_count"], trial_ids=order,
        first_feasible_trial=next((i for i, row in enumerate(limited["candidates"], 1) if row["feasible"]), None),
        first_optimal_trial=min((positions[uid] for uid in optimal if uid in positions), default=None),
        selected_id=visited.get(limited["selected_id"]),
        reference_selected_id=best["id"] if best else None,
        selected_minus_reference=(
            {k: v - best["metrics"][k] for k, v in sampled["metrics"].items()} if sampled else None
        ),
        score_gap=gap,
        first_differing_priority=next((k for k in priority_order or ()
                                      if sampled and sampled["metrics"][k] != best["metrics"][k]), None),
        pareto_ids=[visited[uid] for uid in limited["pareto_ids"]],
        reference_pareto_count=len(front), recovered_pareto_ids=found,
        uniform_optimum_probability=chance, recalculated_count=0,
    )
