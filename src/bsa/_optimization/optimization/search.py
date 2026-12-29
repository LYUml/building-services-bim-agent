"""Finite Pareto search over trusted evaluators. No command or callback from a study."""

import heapq
import itertools
import math

from .policy import assess, validate


def _dominates(a, b):
    return a != b and all(x <= y for x, y in zip(a, b, strict=True))


def objective_values(goals, metrics, *, ordered=False):
    """Compare signed goals in priority order when requested, else apply the recorded scales."""
    values = tuple(metrics[k] if goal["sense"] == "min" else -metrics[k] for k, goal in goals)
    if ordered:
        return values, values
    score = math.fsum(v / goal["scale"] * goal["weight"]
                      for v, (_, goal) in zip(values, goals, strict=True))
    if not math.isfinite(score):
        raise ValueError("Invalid objective scaling")
    return values, score


class Frontier:
    """Keep *all* equally performing designs, even if selection needs a tie break."""

    def __init__(self):
        self.points = {}

    def add(self, values, row):
        if values in self.points:
            self.points[values].append(row)
        elif not any(_dominates(p, values) for p in self.points):
            for p in list(self.points):
                if _dominates(values, p):
                    del self.points[p]
            self.points[values] = [row]

    def ranked(self):
        return sorted(itertools.chain.from_iterable(self.points.values()),
                      key=lambda row: (row["score"], row["id"]))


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


def _sweep(policy, evaluator, evaluate, size, budget, adaptive, *, priority_order=None):
    """Shared traversal for validated new runs and bounded, already-recorded observations."""
    goals = [(k, policy["objectives"][k]) for k in priority_order or sorted(policy["objectives"])]
    stream, schedule, variables = _schedule(evaluator, len(goals) if adaptive else None)
    rows, front = [], Frontier()
    limit = min(size, budget)
    for uid, choices, point, parent in itertools.islice(schedule, limit):
        result = (evaluate(uid, choices.copy()) if evaluate is not None
                  else evaluator.evaluate(choices.copy()))
        failures = assess(policy, evaluator.units, result)
        metrics = result["metrics"].copy()
        values, score = objective_values(goals, metrics, ordered=bool(priority_order))
        row = dict(id=uid, parent=parent, choices=choices, metrics=metrics, score=score,
                   failures=failures, feasible=not failures)
        if not failures:
            front.add(values, row)
        rows.append(row)
        if adaptive:
            stream.feedback(point, row, values)
    if len(rows) != limit:
        raise RuntimeError("Search terminated before covering its stated budget")
    ranked = front.ranked()
    best = ranked[0] if ranked else None
    baseline = rows[0]
    return dict(
        space_size=size, evaluated_count=len(rows), search_complete=len(rows) == size,
        stop="catalogue_exhausted" if len(rows) == size else "budget_exhausted",
        feasible_count=sum(r["feasible"] for r in rows), baseline_id=baseline["id"],
        pareto_ids=[r["id"] for r in ranked], selected_id=best["id"] if best else None,
        selected_minus_baseline=(
            {k: best["metrics"][k] - v for k, v in baseline["metrics"].items()} if best else None
        ),
        units=evaluator.units, variables=variables, candidates=rows, design_accepted=False,
    )
