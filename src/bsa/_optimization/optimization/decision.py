"""Read-only decisions over previously evaluated alternatives without running a solver."""

from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from .. import workspace
from ..readback.codec import load_json
from ..source_refs import file_hash
from . import benchmark, option_rules
from .policy import DISTRIBUTION_LIMIT, assess, keys, validate
from .regret import Regret
from .search import Frontier, objective_values, solve
from .receipts import _manifest, _same
from .tradeoffs import attainment, differences, exchange_rates


def _history(saved):
    """Reconstruct the original search using only its ordered observations."""
    rows = saved["candidates"]
    if saved["schema"] != "bsa.optimization-result/1" or not isinstance(rows, list) or not rows:
        raise ValueError("Expected an optimization ledger with candidates")
    domain = SimpleNamespace(variables=saved["variables"], units=saved["units"],
                             baseline=rows[0]["choices"])
    if saved["evaluator"] == "distribution":
        domain.exact_limit = DISTRIBUTION_LIMIT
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


def _rank(saved, preferences, domain, digest=None, *, benchmark_budget=None, exclusions=None, compare_to=None):
    fields = {"schema", "source", "objectives", "additional_constraints"}
    if isinstance(preferences, dict):
        fields.update({"fixed_choices", "allowed_choices", "equal_choices", "priority_order", "criterion"} & preferences.keys())
    if isinstance(preferences, dict) and "ledger_sha256" in preferences:
        fields.add("ledger_sha256")
        if not digest or preferences["ledger_sha256"] != digest:
            raise ValueError("Decision belongs to a different optimization ledger")
    keys(preferences, fields, "Decision")
    if preferences["schema"] != "bsa.decision/1":
        raise ValueError("Expected bsa.decision/1")
    required = option_rules.rules(preferences, domain.variables)
    matched = screened = 0
    policy = dict(search=saved["policy"]["search"], source=preferences["source"],
                  objectives=preferences["objectives"], constraints=preferences["additional_constraints"])
    validate(policy, domain)
    order = preferences.get("priority_order")
    criterion = preferences.get("criterion", "lexicographic" if order else "weighted_sum")
    if "criterion" in preferences and (
        "priority_order" in preferences or criterion not in ("weighted_sum", "minimax_regret")
    ):
        raise ValueError("Use either priority_order or one criterion (weighted_sum or minimax_regret)")
    if "priority_order" in preferences and (
        not isinstance(order, list) or not all(isinstance(k, str) for k in order)
        or sorted(order) != sorted(policy["objectives"])
    ):
        raise ValueError("Priority order must list every objective exactly once")
    goals = [(k, policy["objectives"][k]) for k in order or sorted(policy["objectives"])]
    front = Frontier()
    eligible = set()
    baseline, previous = saved["baseline_id"], saved["selected_id"]
    reasons = {}
    exclusions = dict(exclusions or {})
    screened_out = {uid for uid, failures in exclusions.items() if failures}
    available = {k: {option: 0 for option in options} for k, options in domain.variables.items() if len(options) > 1}
    blocked = Counter()
    for row in saved["candidates"]:
        conflicts = [option_rules.reason(rule) for rule in required if not option_rules.matches(row["choices"], rule)]
        if not conflicts:
            matched += 1
            screened += int(row["feasible"] and row["id"] not in screened_out)
        if conflicts:
            exclusions[row["id"]] = exclusions.get(row["id"], []) + conflicts
        problems = assess(policy, domain.units, dict(metrics=row["metrics"], failures=[], details={}))
        problems.extend(exclusions.get(row["id"], ()))
        if row["feasible"]:
            blocked.update(set(problems))
        if row["id"] in (baseline, previous):
            reasons[row["id"]] = dict(original=row["failures"], additional=problems)
        if not row["feasible"] or problems:
            continue
        eligible.add(row["id"])
        for key, counts in available.items():
            counts[row["choices"][key]] += 1
        values, score = objective_values(goals, row["metrics"], ordered=criterion != "weighted_sum")
        front.add(values, dict(id=row["id"], choices=row["choices"], metrics=row["metrics"], score=score))
    regret = None
    if criterion == "minimax_regret":
        # Absolute weighted levels may overflow even when every gap is zero.
        efficient = list(front.rows())
        regret = Regret(efficient, policy["objectives"])
        ranked = regret.rank(efficient)
    else:
        ranked = front.ranked()
    best = ranked[0] if ranked else None
    original = saved["candidates"][0]["metrics"]
    result = dict(
        schema="bsa.decision-result/1", decision=preferences, original_policy=saved["policy"],
        baseline_id=baseline, original_selected_id=previous, reference_failures=reasons,
        search_complete=saved["search_complete"], space_size=saved["space_size"],
        evaluated_count=saved["evaluated_count"], original_feasible_count=saved["feasible_count"],
        feasible_count=len(eligible), pareto_ids=[r["id"] for r in ranked],
        eligible_by_option=available, additional_exclusion_counts=dict(sorted(blocked.items())),
        ranking=criterion,
        attainment=attainment(ranked, policy["objectives"], saved["search_complete"]),
        exchange_rates=exchange_rates(ranked, policy["objectives"]) if criterion == "weighted_sum" else None,
        selected_id=best["id"] if best else None, selection=dict(best, score=None) if order and best else best,
        units=domain.units,
        selected_minus_baseline=differences(best["metrics"], original) if best else None,
        front_scope="finite_catalogue" if saved["search_complete"] else "evaluated_candidates_only",
        recalculated_count=0, design_accepted=False,
    )
    if required:
        size = option_rules.space_size(domain.variables, required)
        result["choice_filter"] = dict(space_size=size, evaluated_count=matched, all_observed=size == matched,
                                       screened_count=screened)
    if compare_to is not None:
        from .effects import explain

        result["effects"] = explain(saved, compare_to, result["selected_id"], screened_out, eligible)
    if not eligible:
        from .conflicts import diagnose

        result["infeasibility"] = diagnose(saved, screened_out, policy["constraints"], required)
    if regret is not None:
        result["regret"] = regret.summary(ranked)
    if benchmark_budget is not None:
        observations = saved
        if exclusions:
            observations = dict(saved, candidates=[
                dict(r, failures=r["failures"] + exclusions.get(r["id"], [])) for r in saved["candidates"]
            ])
        result["benchmark"] = benchmark.compare(observations, domain, policy, ranked, benchmark_budget,
                                                priority_order=order, regret=regret)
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


def _preference(path):
    if path is None:
        return None, None
    path = Path(path).resolve()
    if not workspace.allowed(path) or not path.is_file():
        raise ValueError("Expected preference file in a permitted workspace")
    return path, file_hash(path)


def reselect(run_dir, preference_file=None, *, benchmark_budget=None, indoor_height_model=None,
             alternative_roomair=None, also=None, compare_to=None):
    """Read each study once, then evaluate independent preferences over the same checked evidence."""
    if also is not None and (not isinstance(also, list) or not also or any(p is None for p in also)):
        raise ValueError("Supply a nonempty list of additional decision files")
    requests = [_preference(p) for p in [preference_file, *(also or [])]]
    if alternative_roomair is not None and indoor_height_model is None:
        raise ValueError("Supply the original survey for both equipment mounting checks")
    root = Path(run_dir).resolve()
    saved, digest, domain = read_study(root)
    screen, exclusions = None, {}
    if alternative_roomair is not None:
        from . import equipment

        alternate = Path(alternative_roomair).resolve()
        other, other_digest, _ = read_study(alternate)
        studies = [(root, saved, digest), (alternate, other, other_digest)]
        saved, domain, digest, sources, origins, exclusions = equipment.combine(studies, indoor_height_model)
        folders = {"primary": root, "alternative": alternate}
    elif indoor_height_model is not None:
        from .mounting import screen as check_height

        screen, exclusions = check_height(root, saved, indoor_height_model)

    def locate(uid):
        if alternative_roomair is None:
            return root / uid
        origin = origins[uid]
        return folders[sources[origin["system"]]["study"]] / origin["candidate_id"]

    from . import comfort_scenarios, hourly_speed

    room_evidence, augmented, hourly = {}, None, None

    def decide(path, source):
        nonlocal augmented, hourly
        if path is None:
            original = saved["policy"]
            preferences = dict(schema="bsa.decision/1", source=original["source"], ledger_sha256=digest,
                               objectives=original["objectives"], additional_constraints=[])
        else:
            preferences = load_json(path)
            _same(file_hash(path), source, "preferences during decision")
        ranking = preferences
        protection = None
        blocked = exclusions
        if isinstance(preferences, dict) and "room_comfort" in preferences:
            from .room_limits import protect

            ranking = dict(preferences)
            protection = protect(saved, ranking.pop("room_comfort"), locate, exclusions, cache=room_evidence)
            blocked = {**exclusions, **protection.exclusions}
        data, scope, review = saved, domain, None
        varying = comfort_scenarios.requested(ranking, hourly_speed.UNITS)
        if varying or comfort_scenarios.requested(ranking):
            if augmented is None:
                augmented = comfort_scenarios.augment(saved, domain, locate, room_evidence)
            data, scope, review = augmented
        if varying:
            if hourly is None:
                hourly = hourly_speed.augment(data, scope, locate, room_evidence)
            data, scope, history, profiles = hourly
        result = _rank(data, ranking, scope, digest, benchmark_budget=benchmark_budget, exclusions=blocked,
                       compare_to=compare_to)
        if review is not None:
            result["comfort_scenarios"] = review
        if varying:
            result["hourly_speed"] = dict(history, selection=profiles.get(result["selected_id"]),
                                          baseline=profiles[saved["baseline_id"]])
        if protection is not None:
            result.update(decision=preferences, room_comfort=protection.summary(result["selection"]))
        if screen is not None:
            result["indoor_height"] = screen
        if alternative_roomair is not None:
            result["equipment_comparison"] = equipment.explain(result, sources, origins)
            if compare_to is not None:
                ids = {compare_to, *result["effects"].get("candidate_ids_by_mask", ())}
                result["effects"]["origins"] = {uid: origins[uid] for uid in sorted(ids)}
        if result["selection"] and saved["policy"]["search"]["method"] == "factored":
            from .factored import evidence

            result["selection_evidence"] = evidence(root, saved, result["selection"])
        return dict(result, ledger_sha256=digest, preferences_sha256=source)

    first, *comparisons = [decide(*request) for request in requests]
    if comparisons:
        first["comparisons"] = comparisons
    for path, source in requests:
        if path is not None:
            _same(file_hash(path), source, "preferences during decision")
    return first
