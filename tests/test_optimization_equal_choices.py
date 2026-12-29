"""Match a shared setting by ID across groups and verify the restricted catalogue."""

from copy import deepcopy
from itertools import product
import random

import pytest

from bsa.optimization import decision, option_rules, solve


class Example:
    # Equal values may occupy different positions. Only an exact ID match counts.
    variables = {"heat.east": ["high", "low"], "heat.west": ["low", "high"],
                 "cool.east": ["mild", "cold", "warm"], "cool.west": ["cold", "mild"]}
    baseline = {k: v[0] for k, v in variables.items()}
    units = {"energy": "kWh", "hours": "h"}

    @staticmethod
    def evaluate(x):
        power = 2 * (x["heat.east"] == "high") + 3 * (x["heat.west"] == "high")
        power += 4 * (x["cool.east"] == "cold") + 2 * (x["cool.west"] == "cold")
        outside = 2 * (x["heat.east"] == "low") + 5 * (x["heat.west"] == "low")
        outside += 7 * (x["cool.east"] != "cold") + 2 * (x["cool.west"] != "cold")
        return dict(metrics=dict(energy=power, hours=outside), failures=[], details={})


def data():
    objectives = {k: dict(sense="min", weight=1, unit=u, scale=1) for k, u in Example.units.items()}
    policy = dict(search=dict(method="exact", max_evaluations=24), objectives=objectives,
                  constraints=[], source="Example")
    saved = dict(solve(policy, Example()), policy=policy)
    request = dict(schema="bsa.decision/1", source="Example", objectives=objectives, additional_constraints=[],
                   priority_order=["hours", "energy"])
    return saved, request


HEAT = ["heat.east", "heat.west"]
COOL = ["cool.east", "cool.west"]


@pytest.mark.parametrize("groups,count", [([], 24), ([HEAT], 12), ([COOL], 8), ([HEAT, COOL], 4)])
def test_controls_are_compared_with_identical_limits_and_full_observations(groups, count):
    saved, request = data()
    before = deepcopy(saved)
    bound = dict(metric="energy", value=7, unit="kWh", op="<=", source="Example")
    request.update(equal_choices=groups, additional_constraints=[bound])
    result = decision._rank(saved, request, Example(), benchmark_budget=24, compare_to="C00001")
    assert saved == before
    valid = [r for r in saved["candidates"] if all(len({r["choices"][k] for k in g}) == 1 for g in groups)]
    assert len(valid) == count
    if groups:
        assert result["choice_filter"] == dict(space_size=count, evaluated_count=count, all_observed=True,
                                               screened_count=count)
    remaining = [r for r in valid if r["metrics"]["energy"] <= 7]
    best = min(remaining, key=lambda r: (r["metrics"]["hours"], r["metrics"]["energy"], r["id"]))
    assert result["selected_id"] == best["id"]
    assert result["feasible_count"] == result["benchmark"]["feasible_count"] == len(remaining)
    assert result["effects"]["eligible_count"] <= len(remaining)


def test_impossible_group_has_witness_and_disjoint_options_do_not_pass():
    saved, request = data()
    request.update(equal_choices=[HEAT], fixed_choices={"heat.east": "high", "heat.west": "low"})
    result = decision._rank(saved, request, Example())
    assert result["choice_filter"]["space_size"] == result["feasible_count"] == 0
    conflict = result["infeasibility"]["conflict"]
    assert len(conflict) == 3
    assert conflict[-1]["condition"] == dict(group_index=0, variables=HEAT)
    assert conflict[-1]["all_other_conditions"]["options"] == request["fixed_choices"]
    request.update(equal_choices=[["heat.east", "cool.east"]], fixed_choices={})
    result = decision._rank(saved, request, Example())
    assert result["choice_filter"]["space_size"] == 0 and result["selection"] is None
    assert len(result["infeasibility"]["conflict"]) == 1


def test_matched_scope_counts_original_failures_screens_and_partial_coverage():
    saved, request = data()
    request.update(equal_choices=[HEAT, COOL])
    pool = [r for r in saved["candidates"] if all(r["choices"][g[0]] == r["choices"][g[1]] for g in [HEAT, COOL])]
    pool[0].update(feasible=False, failures=["Original violation"])
    saved.update(feasible_count=23)
    blocked = {pool[1]["id"]: ["Required screen"]}
    answer = decision._rank(saved, request, Example(), exclusions=blocked)
    assert answer["choice_filter"] == dict(space_size=4, evaluated_count=4, all_observed=True, screened_count=2)
    saved["candidates"].remove(pool[2])
    saved.update(evaluated_count=23, search_complete=False, feasible_count=22)
    answer = decision._rank(saved, request, Example(), exclusions=blocked)
    assert answer["choice_filter"] == dict(space_size=4, evaluated_count=3, all_observed=False, screened_count=1)
    assert answer["front_scope"] == "evaluated_candidates_only"


def test_overlapping_groups_and_locks_against_an_independent_cartesian_product():
    rng = random.Random(819)
    for _ in range(100):
        variables = {name: rng.sample(list("abc"), rng.randint(1, 3)) for name in "ABCDE"}
        fixed = {k: rng.choice(opts) for k, opts in variables.items() if rng.random() < .35}
        groups = [["A", "B"], ["B", "C"], ["D", "E"]][:rng.randrange(4)]
        if rng.randrange(2):
            groups.append(["A", "C", "E"])
        available = {k: rng.sample(opts, rng.randint(1, len(opts))) for k, opts in variables.items() if rng.random() < .7}
        request = dict(equal_choices=groups, fixed_choices=fixed, allowed_choices=available)
        conditions = option_rules.rules(request, variables)
        observed = 0
        for settings in product(*variables.values()):
            x = dict(zip(variables, settings))
            valid = all(x[k] == v for k, v in fixed.items()) and all(len({x[k] for k in g}) == 1 for g in groups)
            valid = valid and all(x[k] in options for k, options in available.items())
            assert all(option_rules.matches(x, rule) for rule in conditions) == valid
            observed += valid
        assert option_rules.space_size(variables, conditions) == observed


def test_available_options_intersect_fixed_choices_and_shared_groups():
    saved, request = data()
    before = deepcopy(saved)
    request.update(allowed_choices={"cool.east": ["cold", "warm"], "heat.west": ["low"]}, equal_choices=[COOL])
    result = decision._rank(saved, request, Example(), benchmark_budget=24)
    assert result["choice_filter"] == dict(space_size=2, evaluated_count=2, all_observed=True, screened_count=2)
    assert result["feasible_count"] == result["benchmark"]["feasible_count"] == 2
    assert result["selection"]["choices"] == {"cool.east": "cold", "cool.west": "cold",
                                               "heat.west": "low", "heat.east": "high"}
    assert result["eligible_by_option"]["cool.east"] == {"cold": 2, "warm": 0, "mild": 0}
    request["fixed_choices"] = {"cool.east": "mild"}
    conflict = decision._rank(saved, request, Example())
    assert not conflict["selection"] and conflict["choice_filter"]["space_size"] == 0
    a, b = conflict["infeasibility"]["conflict"]
    assert a["condition"]["option"] == "mild" and b["condition"] == dict(variable="cool.east", allowed=["cold", "warm"])
    assert a["all_other_conditions"]["option"] == "cold" and b["all_other_conditions"]["option"] == "mild"
    assert saved == before


@pytest.mark.parametrize("choices", [None, [], "heat", {"unknown": ["high"]}, {"heat.east": "high"},
                                     {"heat.east": []}, {"heat.east": ["high", "high"]}, {"heat.east": ["off"]},
                                     {"heat.east": [None]}, {"heat.east": [["high"]]}])
def test_reject_unknown_repeated_or_malformed_option_sets(choices):
    saved, request = data()
    with pytest.raises(ValueError, match="Allowed choices"):
        decision._rank(saved, dict(request, allowed_choices=choices), Example())


@pytest.mark.parametrize("groups", [None, "heat", [HEAT, HEAT[::-1]], ["x"], [[]], [["x", []]],
                                    [[HEAT[0], HEAT[0]]], [[HEAT[0], "unknown"]]])
def test_reject_unknown_repeated_or_incomplete_groupings(groups):
    saved, request = data()
    with pytest.raises(ValueError, match="Equal choices"):
        decision._rank(saved, dict(request, equal_choices=groups), Example())
