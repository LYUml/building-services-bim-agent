"""An explanation cannot relax a study check or convert a failed trial into a selection."""

from copy import deepcopy
import random

from bsa.optimization import decision, solve


class Example:
    variables = {"layout": list("ABCDE")}
    baseline = {"layout": "A"}
    units = {"energy": "kWh", "degree_hours": "K.h", "light": "lx"}
    objective = {"energy": dict(sense="min", scale=1, weight=1, unit="kWh")}

    def evaluate(self, choices):
        # Every pair of requested limits is possible, the triple requires a rejected option.
        name = choices["layout"]
        values = {"A": (5, 1, 5), "B": (3, 1, 2), "C": (3, 2, 5), "D": (2, 1, 9), "E": (1, 0, 6)}
        return dict(metrics=dict(zip(self.units, values[name])), failures=["Outside envelope"] if name == "D" else [],
                    details={})


def bound(metric, value):
    return dict(metric=metric, value=value, op=">=" if metric == "light" else "<=",
                unit=Example.units[metric], source="Example")


def ledger():
    policy = dict(search=dict(method="exact", max_evaluations=5), objectives=Example.objective, source="Example",
                  constraints=[dict(bound("degree_hours", 1), op=">=")])
    return dict(solve(policy, Example()), policy=policy)


def request(limits, **fixed):
    return dict(schema="bsa.decision/1", source="test", additional_constraints=limits, fixed_choices=fixed,
                objectives=Example.objective)


def test_pairwise_compatibility_does_not_imply_a_joint_solution():
    saved = ledger()
    before = deepcopy(saved)
    limits = [bound("energy", 4), bound("degree_hours", 1), bound("light", 4)]
    r = decision._rank(saved, request(limits), Example())
    assert saved == before
    assert r["selection"] is None and r["pareto_ids"] == [] and not r["design_accepted"]
    report = r["infeasibility"]
    assert report["scope"] == "finite_catalogue" and report["eligible_before_conditions"] == 3
    assert report["status"] == "decision_conditions"
    assert len(report["conflict"]) == 3
    for i, (entry, uid, closest, gap) in enumerate(zip(report["conflict"], ["C00001", "C00003", "C00002"],
                                                     [5, 2, 2], [1, 1, 2])):
        assert entry["condition"] == dict(limits[i], constraint_index=i)
        expected = dict(candidate_id=uid, count=1, value=closest, gap=gap)
        assert entry["all_other_conditions"] == entry["other_conflict_conditions"] == expected
        again = decision._rank(saved, request(limits[:i] + limits[i + 1:]), Example())
        assert again["selected_id"] == uid and "infeasibility" not in again


def test_conflicts_do_not_relax_mounting_or_search_beyond_the_observations():
    saved = ledger()
    banned = {r["id"]: ["Existing mounting screen"] for r in saved["candidates"]}
    r = decision._rank(saved, request([bound("light", 6)]), Example(), exclusions=banned)
    assert r["infeasibility"] == dict(scope="finite_catalogue", status="required_screens",
                                      eligible_before_conditions=0, conflict=[])
    empty = dict(saved, feasible_count=0, candidates=[dict(r, feasible=False) for r in saved["candidates"]])
    assert decision._rank(empty, request([]), Example())["infeasibility"]["status"] == "original_checks"
    partial = dict(saved, search_complete=False)
    r = decision._rank(partial, request([bound("energy", 4)], layout="A"), Example(),
                       exclusions={"C00002": ["Withdrawn"]})
    info = r["infeasibility"]
    assert info["scope"] == "evaluated_candidates_only" and info["eligible_before_conditions"] == 2
    energy, lock = info["conflict"]
    assert energy["all_other_conditions"]["candidate_id"] == "C00001"
    assert lock["condition"] == {"variable": "layout", "option": "A"}
    assert lock["all_other_conditions"] == dict(candidate_id="C00003", option="C", count=1)


def test_redundancy_and_multiple_conflicts_never_promise_a_single_fix():
    limits = [bound("degree_hours", 3), bound("light", 8), bound("light", 8)]
    result = decision._rank(ledger(), request(limits, layout="A"), Example())
    entry, = result["infeasibility"]["conflict"]
    assert entry["condition"]["constraint_index"] == 2
    assert entry["other_conflict_conditions"] == dict(candidate_id="C00001", count=3, value=5, gap=3)
    assert entry["all_other_conditions"] is None


def test_random_limits_and_locks_against_direct_enumeration():
    rng = random.Random(41)
    saved = ledger()
    rows = [r for r in saved["candidates"] if r["feasible"]]
    cases = 0

    def matches(r, rule):
        if "variable" in rule:
            return r["choices"][rule["variable"]] == rule["option"]
        value = r["metrics"][rule["metric"]]
        return value >= rule["value"] if rule["metric"] == "light" else value <= rule["value"]

    def passing(tests):
        return [r for r in rows if all(matches(r, rule) for rule in tests)]

    for _ in range(100):
        limits = [bound(rng.choice(list(Example.units)), rng.randrange(1, 9)) for _ in range(rng.randrange(1, 7))]
        fixed = {"layout": rng.choice(Example.variables["layout"])} if rng.randrange(2) else {}
        rules = [dict(rule, constraint_index=i) for i, rule in enumerate(limits)]
        rules.extend(dict(variable=k, option=v) for k, v in fixed.items())
        result = decision._rank(saved, request(limits, **fixed), Example())
        assert result["feasible_count"] == len(passing(rules))
        if result["feasible_count"]:
            continue
        cases += 1
        entries = result["infeasibility"]["conflict"]
        core = [member["condition"] for member in entries]
        assert core and not passing(core)
        for member in entries:
            rule = member["condition"]
            assert rule in rules
            for key, subset in [("other_conflict_conditions", core), ("all_other_conditions", rules)]:
                possible = passing([r for r in subset if r != rule])
                witness = member[key]
                if not possible:
                    assert key == "all_other_conditions" and witness is None
                    continue
                assert witness["count"] == len(possible)
                assert witness["candidate_id"] in {r["id"] for r in possible}
                if "metric" in rule:
                    assert witness["gap"] == min(abs(r["metrics"][rule["metric"]] - rule["value"]) for r in possible)
    assert cases >= 50
