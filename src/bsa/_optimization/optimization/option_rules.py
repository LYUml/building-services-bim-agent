"""Fixed settings, available options and shared IDs within a saved finite design space."""

from math import prod


def rules(preferences, variables):
    fixed = preferences.get("fixed_choices", {})
    if not isinstance(fixed, dict) or any(k not in variables or v not in variables[k] for k, v in fixed.items()):
        raise ValueError("Fixed choices must use declared variable and option IDs")
    result = [dict(variable=k, option=v) for k, v in sorted(fixed.items())]
    allowed = preferences.get("allowed_choices", {})
    if not isinstance(allowed, dict) or any(k not in variables for k in allowed):
        raise ValueError("Allowed choices must map declared variables to option IDs")
    for key, values in sorted(allowed.items()):
        if (not isinstance(values, list) or not values
                or not all(isinstance(v, str) and v in variables[key] for v in values)
                or len(set(values)) != len(values)):
            raise ValueError("Allowed choices require nonempty lists of distinct declared option IDs")
        result.append(dict(variable=key, allowed=values))
    groups = preferences.get("equal_choices", [])
    if not isinstance(groups, list):
        raise ValueError("Equal choices must be a list of variable groups")
    seen = set()
    for i, group in enumerate(groups):
        if (not isinstance(group, list) or len(group) < 2 or any(not isinstance(k, str) or k not in variables for k in group)
                or len(set(group)) != len(group) or frozenset(group) in seen):
            raise ValueError("Equal choices require distinct groups of at least two different declared variables")
        seen.add(frozenset(group))
        result.append(dict(group_index=i, variables=group))
    return result


def matches(choices, rule):
    if "allowed" in rule:
        return choices[rule["variable"]] in rule["allowed"]
    if "variable" in rule:
        return choices[rule["variable"]] == rule["option"]
    keys = rule["variables"]
    return all(choices[k] == choices[keys[0]] for k in keys[1:])


def reason(rule):
    if "allowed" in rule:
        return f"allowed choices for {rule['variable']}"
    if "variable" in rule:
        return f"fixed choice {rule['variable']} = {rule['option']}"
    return f"equal choices[{rule['group_index']}] " + " = ".join(rule["variables"])


def space_size(variables, conditions):
    """Intersect option IDs in each connected group. Count without expanding the product."""
    blocks = [{k} for k in variables]
    options = {k: set(v) for k, v in variables.items()}
    for rule in conditions:
        if "variable" in rule:
            valid = rule["allowed"] if "allowed" in rule else [rule["option"]]
            options[rule["variable"]].intersection_update(valid)
            continue
        group = set(rule["variables"])
        parts = [b for b in blocks if not b.isdisjoint(group)]
        blocks = [b for b in blocks if b.isdisjoint(group)] + [set.union(*parts)]
    return prod(len(set.intersection(*(options[k] for k in block))) for block in blocks)
