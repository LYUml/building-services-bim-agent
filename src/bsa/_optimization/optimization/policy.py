"""Closed engineering study contracts. Objective scales never relax constraints."""

from math import prod

from ..design_inputs import identifier, keys, number, table

DISTRIBUTION_LIMIT = 100000


def validate(policy, evaluator):
    keys(policy, ("search", "objectives", "constraints", "source"), "Policy")
    identifier(policy["source"], "decision policy source")
    space = table(evaluator.variables, "variables")
    keys(evaluator.baseline, space, "Baseline")
    for name, options in space.items():
        if not isinstance(options, list) or not options or len(options) > 10000:
            raise ValueError(f"Expected bounded options for {name}")
        for option in options:
            identifier(option, "option ID")
        if len(set(options)) != len(options) or evaluator.baseline[name] not in options:
            raise ValueError(f"Duplicate options or missing baseline for {name}")
    if len(space) > 128:
        raise ValueError("At most 128 discrete variables per study")
    size = prod(len(options) for options in space.values())
    search = keys(policy["search"], ("method", "max_evaluations"), "Search")
    budget = search["max_evaluations"]
    maximum = 50000 if search["method"] == "factored" else 10000
    if search["method"] == "exact":
        maximum = getattr(evaluator, "exact_limit", maximum)
    if type(budget) is not int or not 1 <= budget <= maximum:
        raise ValueError(f"Expected an evaluation budget from 1 to {maximum}")
    if search["method"] not in ("exact", "adaptive", "factored"):
        raise ValueError("Use exact, adaptive or factored search")
    if search["method"] != "adaptive" and size > budget:
        raise ValueError(f"Exact search needs {size} evaluations, above budget {budget}")
    units = table(evaluator.units, "metric units")
    for unit in units.values():
        identifier(unit, "metric unit")
    for name, spec in table(policy["objectives"], "objectives").items():
        keys(spec, ("sense", "unit", "scale", "weight"), name)
        if spec["sense"] not in ("min", "max") or name not in units or spec["unit"] != units[name]:
            raise ValueError(f"Unknown objective, direction or unit for {name}")
        for key in ("scale", "weight"):
            number(spec[key], key, positive=True)
    constraints = policy["constraints"]
    if not isinstance(constraints, list):
        raise ValueError("Expected constraint list")
    for rule in constraints:
        keys(rule, ("metric", "op", "value", "unit", "source"), "Constraint")
        name = identifier(rule["metric"], "constraint metric")
        if name not in units or units[name] != rule["unit"] or rule["op"] not in ("<=", ">="):
            raise ValueError(f"Unknown constraint, direction or unit for {name}")
        number(rule["value"], name)
        identifier(rule["source"], "limit source")
    return size


def _findings(policy, units, result):
    keys(result, ("metrics", "failures", "details"), "Evaluation")
    metrics = keys(result["metrics"], units, "Metrics")
    for name, value in metrics.items():
        number(value, name)
    if not isinstance(result["failures"], list) or not isinstance(result["details"], dict):
        raise ValueError("Expected a failure list and evaluation details")
    failures = [identifier(item, "failure reason") for item in result["failures"]]
    violations = []
    for i, rule in enumerate(policy["constraints"]):
        value, limit = metrics[rule["metric"]], rule["value"]
        if not (value <= limit if rule["op"] == "<=" else value >= limit):
            violations.append(f"constraint[{i}] {rule['metric']} {rule['op']} {limit} {rule['unit']}")
    return failures, violations


def assess(policy, units, result):
    failures, violations = _findings(policy, units, result)
    failures.extend(violations)
    return failures


def checked_failures(policy, units, metrics, recorded):
    """Recompute policy failures after validating all recorded observations."""
    failures, violations = _findings(policy, units, dict(metrics=metrics, failures=recorded, details={}))
    # Earlier entries are evaluator findings. Policy failures must appear last
    # in their original order and must count just once in adaptive feedback.
    if violations and failures[-len(violations):] != violations:
        raise ValueError("Changed optimization constraint evidence")
    return failures
