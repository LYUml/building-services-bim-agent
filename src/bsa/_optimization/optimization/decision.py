"""Read-only decisions over previously evaluated alternatives without running a solver."""

from pathlib import Path
from types import SimpleNamespace

from .. import workspace
from ..readback.codec import load_json
from ..source_refs import file_hash
from . import benchmark
from .policy import assess, keys, validate
from .search import Frontier, objective_values, solve
from .study import _manifest, _same
from .tradeoffs import exchange_rates


def _history(saved):
    """Reconstruct the original search using only its ordered observations."""
    rows = saved["candidates"]
    if saved["schema"] != "bsa.optimization-result/1" or not isinstance(rows, list) or not rows:
        raise ValueError("Expected an optimization ledger with candidates")
    domain = SimpleNamespace(variables=saved["variables"], units=saved["units"],
                             baseline=rows[0]["choices"])
    policy = saved["policy"]
    stream = iter(rows)

    def observe(uid, choices):
        row = next(stream, None)
        if not row or row["id"] != uid or row["choices"] != choices:
            raise ValueError("Changed search order or decisions")
        result = dict(metrics=row["metrics"], failures=[], details={})
        # The saved failures consist of evaluator findings followed by policy violations.
        violations = assess(policy, domain.units, result)
        failures = row["failures"]
        if violations:
            _same(failures[-len(violations):], violations, "constraint evidence")
            failures = failures[:-len(violations)]
        return dict(result, failures=failures)

    expected = solve(policy, domain, observe)
    expected.update({k: saved[k] for k in ("schema", "inputs", "evaluator", "policy")})
    _same(saved, expected, "search history or front")
    return domain


def _rank(saved, preferences, domain, digest=None, *, benchmark_budget=None):
    fields = {"schema", "source", "objectives", "additional_constraints"}
    if isinstance(preferences, dict) and "ledger_sha256" in preferences:
        fields.add("ledger_sha256")
        if not digest or preferences["ledger_sha256"] != digest:
            raise ValueError("Decision belongs to a different optimization ledger")
    keys(preferences, fields, "Decision")
    if preferences["schema"] != "bsa.decision/1":
        raise ValueError("Expected bsa.decision/1")
    policy = dict(search=saved["policy"]["search"], source=preferences["source"],
                  objectives=preferences["objectives"], constraints=preferences["additional_constraints"])
    validate(policy, domain)
    goals = sorted(policy["objectives"].items())
    front = Frontier()
    admissible = 0
    baseline, previous = saved["baseline_id"], saved["selected_id"]
    reasons = {}
    for row in saved["candidates"]:
        problems = assess(policy, domain.units, dict(metrics=row["metrics"], failures=[], details={}))
        if row["id"] in (baseline, previous):
            reasons[row["id"]] = dict(original=row["failures"], additional=problems)
        if not row["feasible"] or problems:
            continue
        admissible += 1
        values, score = objective_values(goals, row["metrics"])
        front.add(values, dict(id=row["id"], choices=row["choices"], metrics=row["metrics"], score=score))
    ranked = front.ranked()
    best = ranked[0] if ranked else None
    original = saved["candidates"][0]["metrics"]
    result = dict(
        schema="bsa.decision-result/1", decision=preferences, original_policy=saved["policy"],
        baseline_id=baseline, original_selected_id=previous, reference_failures=reasons,
        search_complete=saved["search_complete"], space_size=saved["space_size"],
        evaluated_count=saved["evaluated_count"], original_feasible_count=saved["feasible_count"],
        feasible_count=admissible, pareto_ids=[r["id"] for r in ranked],
        exchange_rates=exchange_rates(ranked, policy["objectives"]),
        selected_id=best["id"] if best else None, selection=best, units=domain.units,
        selected_minus_baseline=({k: best["metrics"][k] - v for k, v in original.items()} if best else None),
        front_scope="finite_catalogue" if saved["search_complete"] else "evaluated_candidates_only",
        recalculated_count=0, design_accepted=False,
    )
    if benchmark_budget is not None:
        result["benchmark"] = benchmark.compare(saved, domain, policy, ranked, benchmark_budget)
    return result


def read_study(run_dir):
    """Read the checked ledger, its digest and domain, without executing engineering models."""
    root = Path(run_dir).resolve()
    if not workspace.intake_output(root):
        raise ValueError("Expected study in a permitted workspace")
    receipt, ledger = root / "manifest.json", root / "search.json"
    if any(p.is_symlink() or not p.is_file() for p in (receipt, ledger)):
        raise ValueError("A completed study is required")
    inventory = _manifest(root)
    saved = load_json(ledger)
    _same(load_json(receipt), dict(inputs=saved["inputs"], artifacts=inventory), "inputs or artifacts")
    domain = _history(saved)
    _same(file_hash(ledger), inventory["search.json"], "ledger during decision")
    return saved, inventory["search.json"], domain


def reselect(run_dir, preference_file=None, *, benchmark_budget=None):
    """Validate inventory and search, retain original exclusions, then apply a new policy."""
    if preference_file is None:
        saved, digest, domain = read_study(run_dir)
        original = saved["policy"]
        same = dict(schema="bsa.decision/1", source=original["source"], ledger_sha256=digest,
                    objectives=original["objectives"], additional_constraints=[])
        result = _rank(saved, same, domain, digest, benchmark_budget=benchmark_budget)
        return dict(result, ledger_sha256=digest, preferences_sha256=None)
    path = Path(preference_file).resolve()
    if not workspace.allowed(path) or not path.is_file():
        raise ValueError("Expected preference file in a permitted workspace")
    source = file_hash(path)
    saved, digest, domain = read_study(run_dir)
    result = _rank(saved, load_json(path), domain, digest, benchmark_budget=benchmark_budget)
    _same(file_hash(path), source, "preferences during decision")
    return dict(result, ledger_sha256=digest, preferences_sha256=source)
