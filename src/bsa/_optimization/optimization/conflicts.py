"""Explain an empty decision on the observed rows, with original screens held fixed."""


from . import option_rules


def _matches(rule, row):
    if "metric" not in rule:
        return option_rules.matches(row["choices"], rule)
    value = row["metrics"][rule["metric"]]
    return value <= rule["value"] if rule["op"] == "<=" else value >= rule["value"]


def _except_each(masks, universe, *, reduce=False):
    """Intersect every other set. Optionally discard redundant rules as we go."""
    right = [universe]
    for mask in reversed(masks):
        right.append(right[-1] & mask)
    left = universe
    for index, mask in enumerate(masks):
        others = left & right[-(index + 2)]
        if reduce and not others:
            continue
        yield index, others
        left &= mask


def _witness(rows, mask, rule):
    """A witness is only evidence of a limit, never a selection or an accepted design."""
    if not mask:
        return None
    if "metric" not in rule:
        first = rows[(mask & -mask).bit_length() - 1]
        witness = dict(count=mask.bit_count(), candidate_id=first["id"])
        if "variable" in rule:
            return dict(witness, option=first["choices"][rule["variable"]])
        return dict(witness, options={k: first["choices"][k] for k in rule["variables"]})
    # Retain evaluation order on exact ties. Compare the observed values directly.
    metric = rule["metric"]
    best = min if rule["op"] == "<=" else max
    bits = format(mask, "b")[::-1]
    chosen = best((rows[i] for i, b in enumerate(bits) if b == "1"), key=lambda r: r["metrics"][metric])
    observed = chosen["metrics"][metric]
    return dict(count=mask.bit_count(), candidate_id=chosen["id"], value=observed,
                gap=abs(observed - rule["value"]))


def diagnose(saved, screened_out, limits, required):
    """Find one inclusion-minimal conflict, without modifying any decision or study."""
    rows = [r for r in saved["candidates"] if r["feasible"] and r["id"] not in screened_out]
    status = "decision_conditions" if rows else "required_screens" if saved["feasible_count"] else "original_checks"
    report = dict(status=status, scope="finite_catalogue" if saved["search_complete"] else "evaluated_candidates_only",
                  eligible_before_conditions=len(rows), conflict=[])
    if not rows:
        return report

    rules = [dict(constraint_index=i, **rule) for i, rule in enumerate(limits)]
    rules.extend(required)
    # Bit i identifies row i. A limit is redundant if removing it leaves the
    # intersection empty. The witness for any retained limit survives all
    # subsequent removals, so one pass suffices for inclusion minimality.
    universe = (1 << len(rows)) - 1
    masks = [int("".join("1" if _matches(rule, r) else "0" for r in reversed(rows)), 2) for rule in rules]
    core = [i for i, _ in _except_each(masks, universe, reduce=True)]
    if not core:
        raise ValueError("No decision conflict found after the original screens")
    all_other = dict(_except_each(masks, universe))
    for j, rest in _except_each([masks[i] for i in core], universe):
        i = core[j]
        if not rest or rest & masks[i]:
            raise ValueError("Inconsistent decision conflict")
        witness = _witness(rows, rest, rules[i])
        single = witness if all_other[i] == rest else _witness(rows, all_other[i], rules[i])
        report["conflict"].append(dict(condition=rules[i], other_conflict_conditions=witness,
                                       all_other_conditions=single))
    return report
