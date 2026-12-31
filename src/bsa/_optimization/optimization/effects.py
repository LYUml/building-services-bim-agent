"""Order-averaged changes on a complete set of matched, admissible observations."""

from math import comb, factorial, fsum

from .tradeoffs import recorded


def _by_metric(rows, variables, key, unit, weights):
    raw = [r["metrics"][key] for r in rows]
    values = [recorded(x) for x in raw]
    change = values[-1] - values[0]
    changes = {}
    for i, name in enumerate(variables):
        bit = 1 << i
        terms = [(values[j | bit] - value, weights[j.bit_count()]) for j, value in enumerate(values) if not j & bit]
        changes[name] = dict(mean=fsum(delta * weight for delta, weight in terms),
                             minimum=min(d for d, _ in terms), maximum=max(d for d, _ in terms))
    return dict(unit=unit, reference=raw[0], selected=raw[-1], change=change, by_variable=changes,
                residual=change - fsum(v["mean"] for v in changes.values()))


def explain(saved, reference_id, selected_id, screened_out, eligible):
    """Use each measured combination exactly as stored. Never predict a missing or failed trial."""
    index = {r["id"]: r for r in saved["candidates"]}
    if not isinstance(reference_id, str) or reference_id not in index:
        raise ValueError("Comparison reference must be an evaluated candidate ID in this study")
    result = dict(reference_id=reference_id, selected_id=selected_id, metrics={})
    if selected_id is None:
        return dict(result, status="no_selection")
    a, b = index[reference_id]["choices"], index[selected_id]["choices"]
    names = sorted(k for k in a if a[k] != b[k])
    bits = {k: 1 << i for i, k in enumerate(names)}
    matches = {}
    # Scan the observations, never the theoretical product. A limited search
    # can have far more absent corners than there are rows in the catalogue.
    for row in index.values():
        x = row["choices"]
        if any(x[k] != a[k] and x[k] != b[k] for k in a):
            continue
        mask = sum(bit for k, bit in bits.items() if x[k] == b[k])
        if mask in matches:
            raise ValueError("Ambiguous intermediate choice mapping")
        matches[mask] = row
    failed = [r["id"] for r in matches.values() if not r["feasible"] or r["id"] in screened_out]
    required = 1 << len(names)
    result.update(
        variables=[dict(variable=k, from_option=a[k], to_option=b[k]) for k in names],
        required_count=required, observed_count=len(matches), excluded_count=len(failed),
        eligible_count=sum(r["id"] in eligible for r in matches.values()), first_exclusion=next(iter(failed), None),
    )
    if len(matches) != required:
        return dict(result, status="incomplete_observations")
    if failed:
        return dict(result, status="failed_checks")
    if not names:
        return dict(result, status="unchanged")
    rows = [matches[i] for i in range(required)]
    # A set of s predecessors has s! (n-1-s)! out of n! orders.
    n = len(names)
    weights = [1 / (n * comb(n - 1, s)) for s in range(n)]
    metrics = {k: _by_metric(rows, names, k, unit, weights) for k, unit in saved["units"].items()}
    return dict(result, status="complete", method="shapley", order_count=factorial(n),
                candidate_ids_by_mask=[r["id"] for r in rows], metrics=metrics)
