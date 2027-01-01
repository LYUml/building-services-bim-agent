"""Finite Pareto search over trusted evaluators. No command or callback from a study."""

import heapq
import itertools
import math

from .policy import assess, checked_failures, validate
from .tradeoffs import Pareto, differences, ratio, recorded


def objective_values(goals, metrics, *, ordered=False, exact_on_overflow=False):
    """Compare signed goals in priority order when requested, else apply the recorded scales."""
    values = tuple(recorded(metrics[k] if goal["sense"] == "min" else -metrics[k]) for k, goal in goals)
    if ordered:
        return values, values
    try:
        score = math.fsum(v / goal["scale"] * goal["weight"]
                          for v, (_, goal) in zip(values, goals, strict=True))
        if not math.isfinite(score):
            raise ValueError("Invalid objective scaling")
    except (OverflowError, ValueError):
        # fsum can also raise for intermediate overflow or opposite infinities.
        # Only an internal queue priority may exceed the reportable range.
        if not exact_on_overflow:
            raise
        score = sum(ratio(v) * ratio(goal["weight"]) / ratio(goal["scale"])
                    for v, (_, goal) in zip(values, goals, strict=True))
    return values, score


class Frontier(Pareto):
    """Keep *all* equally performing designs, even if selection needs a tie break."""

    def ranked(self):
        return sorted(self.rows(), key=lambda row: (row["score"], row["id"]))


def _enumerate(lengths, start):
    yield start, None
    for point in itertools.product(*(range(n) for n in lengths)):
        if point != start:
            yield point, None


class Adaptive:
    """Best-first coordinate moves, rotating between the policy and individual goals.

    The grid is connected. Retain rejected parents for traversing infeasible gaps.
    Store lazy neighbours, not the Cartesian product or an all-pairs distance matrix.
    """

    def __init__(self, lengths, start, objectives):
        self.lengths = lengths
        self.start = start
        self.visited = set()
        self.queues = [[] for _ in range(1 + objectives)]
        self.remaining = {}

    def neighbours(self, point):
        for axis, bound in enumerate(self.lengths):
            for step in (1, -1):
                value = point[axis] + step
                if 0 <= value < bound:
                    yield (*point[:axis], value, *point[axis + 1:])

    def feedback(self, point, row, values):
        self.visited.add(point)
        self.remaining[row["id"]] = self.neighbours(point)
        for queue, priority in zip(self.queues, (row["score"], *values), strict=True):
            heapq.heappush(queue, (len(row["failures"]), priority, row["id"]))

    def __iter__(self):
        yield self.start, None
        for i in itertools.count():
            queue = self.queues[i % len(self.queues)]
            while queue:
                parent = queue[0][2]
                for point in self.remaining[parent]:
                    if point not in self.visited:
                        yield point, parent
                        break
                else:
                    heapq.heappop(queue)
                    continue
                break
            else:
                return


def _schedule(evaluator, objectives=None):
    variables = evaluator.variables
    names = sorted(variables)
    lengths = tuple(len(variables[k]) for k in names)
    baseline = evaluator.baseline
    start = tuple(variables[k].index(baseline[k]) for k in names)
    stream = (Adaptive(lengths, start, objectives) if objectives is not None
              else _enumerate(lengths, start))

    def trials():
        for i, (point, parent) in enumerate(stream, 1):
            choices = {k: variables[k][j] for k, j in zip(names, point, strict=True)}
            yield f"C{i:05d}", choices, point, parent

    return stream, trials(), variables


def exact_trials(evaluator):
    """The independent jobs in exactly the order used for ranking and replay."""
    _, trials, _ = _schedule(evaluator)
    for uid, choices, *_ in trials:
        yield uid, choices


def solve(policy, evaluator, evaluate=None):
    """Use an explicit evaluation callback for disk evidence or replay, if supplied."""
    size = validate(policy, evaluator)
    search = policy["search"]
    return _sweep(policy, evaluator, evaluate, size, search["max_evaluations"], search["method"] == "adaptive")


def replay(policy, evaluator, observations):
    """Rebuild the finite decision from observations, without running an evaluator."""
    size = validate(policy, evaluator)
    search = policy["search"]
    if not isinstance(observations, list) or len(observations) != min(size, search["max_evaluations"]):
        raise ValueError("Changed optimization search history length")
    return _sweep(policy, evaluator, None, size, search["max_evaluations"],
                  search["method"] == "adaptive", history=observations)


def _check_row(actual, row):
    # Metrics are checked inputs. For derived numeric fields ordinary dictionary
    # equality would accept 1 for true, or an integer or signed zero for 0.0.
    if (actual != row or actual["feasible"] is not row["feasible"]
            or repr(actual["score"]) != repr(row["score"])):
        raise ValueError(f"Changed optimization search history at {row['id']}")


def _sweep(policy, evaluator, evaluate, size, budget, adaptive, *, priority_order=None, history=None,
           exact_on_overflow=False):
    """Shared traversal for validated new runs and bounded, already-recorded observations."""
    goals = [(k, policy["objectives"][k]) for k in priority_order or sorted(policy["objectives"])]
    stream, schedule, variables = _schedule(evaluator, len(goals) if adaptive else None)
    rows, front = [], Frontier()
    limit = min(size, budget)
    count = feasible = 0
    for uid, choices, point, parent in itertools.islice(schedule, limit):
        if history is None:
            result = (evaluate(uid, choices.copy()) if evaluate is not None
                      else evaluator.evaluate(choices.copy()))
            failures = assess(policy, evaluator.units, result)
            metrics = result["metrics"].copy()
        else:
            actual = history[count]
            if not isinstance(actual, dict) or actual.get("id") != uid or actual.get("choices") != choices:
                raise ValueError("Changed search order or decisions")
            metrics = actual.get("metrics")
            failures = checked_failures(policy, evaluator.units, metrics, actual.get("failures"))
        values, score = objective_values(goals, metrics, ordered=bool(priority_order),
                                         exact_on_overflow=exact_on_overflow)
        row = dict(id=uid, parent=parent, choices=choices, metrics=metrics, score=score,
                   failures=failures, feasible=not failures)
        if history is None:
            rows.append(row)
        else:
            _check_row(actual, row)
        if not count:
            baseline = row
        count += 1
        if not failures:
            feasible += 1
            front.add(values, row)
        if adaptive:
            stream.feedback(point, row, values)
    if not count or count != limit:
        raise RuntimeError("Search terminated before covering its stated budget")
    ranked = front.ranked()
    best = ranked[0] if ranked else None
    summary = dict(
        space_size=size, evaluated_count=count, search_complete=count == size,
        stop="catalogue_exhausted" if count == size else "budget_exhausted",
        feasible_count=feasible, baseline_id=baseline["id"],
        pareto_ids=[r["id"] for r in ranked], selected_id=best["id"] if best else None,
        selected_minus_baseline=differences(best["metrics"], baseline["metrics"]) if best else None,
        units=evaluator.units, variables=variables, design_accepted=False,
    )
    if history is None:
        summary["candidates"] = rows
    return summary
