"""Finite Pareto sets, objective bounds, joint attainment and switching rates."""

from bisect import bisect_right
from decimal import Decimal, localcontext
from fractions import Fraction
from math import inf, isfinite


class Pareto:
    """Collect signed objectives for minimization, retaining the payload of every tie.

    For a fixed prefix only minima of the last coordinate can survive. Defer
    comparisons between prefixes until the caller requests the front. No score
    or tie breaker participates in the dominance relation.
    """

    def __init__(self):
        self._width = None
        self._groups = {}

    def add(self, values, row):
        if not values or self._width not in (None, len(values)):
            raise ValueError("Expected a fixed positive number of objectives")
        for value in values:
            if type(value) is not int and (type(value) is not float or not isfinite(value)):
                raise ValueError("Expected finite objective values")
        self._width = len(values)
        prefix, last = tuple(values[:-1]), values[-1]
        group = self._groups.get(prefix)
        if group is None or last < group[0]:
            self._groups[prefix] = last, [row]
        elif last == group[0]:
            group[1].append(row)

    def rows(self):
        """Yield nondominated rows in coordinate order, stable within ties."""
        if self._width == 3:
            yield from _three_goals(self._groups)
            return
        if self._width and self._width > 3:
            yield from _many_goals(self._groups)
            return
        best = inf
        for prefix in sorted(self._groups):
            last, rows = self._groups[prefix]
            if last >= best:
                continue
            best = last
            yield from rows


def _three_goals(groups):
    """A Fenwick tree stores the lowest z over prefixes of compressed y."""
    ranks = {y: i for i, y in enumerate(sorted({y for x, y in groups}), 1)}
    tree = [inf] * (len(ranks) + 1)
    for key in sorted(groups):
        z, rows = groups[key]
        i = ranks[key[1]]
        while i and tree[i] > z:
            i -= i & -i
        if i:  # A point already visited has x' <= x, y' <= y and z' <= z.
            continue
        i = ranks[key[1]]
        while i < len(tree) and tree[i] > z:
            tree[i] = z
            i += i & -i
        yield from rows


def _columns(points):
    """For each threshold store the positions in this block at or below it."""
    for column in zip(*points, strict=True):
        values, masks = [], [0]
        for i in sorted(range(len(column)), key=column.__getitem__):
            if not values or values[-1] != column[i]:
                values.append(column[i])
                masks.append(masks[-1])
            masks[-1] |= 1 << i
        yield values, masks


def _covered(point, blocks, pending):
    for _, columns in blocks:
        matches = -1
        for (values, masks), x in zip(columns, point, strict=True):
            matches &= masks[bisect_right(values, x)]
            if not matches:
                break
        else:
            # At least one *same* earlier point qualifies in every column.
            return True
    for earlier in pending:
        for x, y in zip(earlier, point, strict=True):
            if x > y:
                break
        else:
            return True
    return False


def _many_goals(groups):
    """Test earlier nondominated prefixes in bounded blocks of up to 512 bits.

    Lexicographic order guarantees a weakly smaller first coordinate and
    at least one strict improvement in the prefix. All remaining comparisons
    are inclusive. Equal full vectors share a single group, including ties.
    """
    blocks, pending = [], []
    for prefix in sorted(groups):
        last, rows = groups[prefix]
        point = (*prefix[1:], last)
        if _covered(point, blocks, pending):
            continue
        pending.append(point)
        if len(pending) == 8:
            # Merge equal sizes like binary carries. A full block is never
            # merged again, bounding prefix mask storage per retained point.
            while blocks and len(pending) < 512 and len(blocks[-1][0]) == len(pending):
                pending = blocks.pop()[0] + pending
            blocks.append((pending if len(pending) < 512 else (), tuple(_columns(pending))))
            pending = []
        yield from rows


def attainment(ranked, objectives, complete):
    """A dominated alternative cannot improve a single-coordinate bound on the front."""
    scope = "finite_catalogue" if complete else "evaluated_candidates_only"
    if not ranked:
        return dict(scope=scope, status="no_eligible_design", objectives={}, joint_best_ids=[])
    selected = ranked[0]["metrics"]
    bounds = {}
    for name, goal in sorted(objectives.items()):
        sign = 1 if goal["sense"] == "min" else -1
        witness = min(ranked, key=lambda r: sign * recorded(r["metrics"][name]))
        optimum = witness["metrics"][name]
        bounds[name] = dict(
            sense=goal["sense"], unit=goal["unit"], best_value=optimum, witness_id=witness["id"],
            selected_shortfall=sign * (recorded(selected[name]) - recorded(optimum)) or 0,
        )
    joint = [r["id"] for r in ranked
             if all(recorded(r["metrics"][k]) == recorded(v["best_value"]) for k, v in bounds.items())]
    return dict(scope=scope, status="joint_best" if joint else "trade_off", objectives=bounds, joint_best_ids=joint)


def recorded(x):
    """Keep comparisons consistent with the decimal numbers in the ledger.

    Beyond 2**53 all finite binary64 values are integral, but their shortest
    decimal rendering can differ from the integer obtained by casting.
    """
    if type(x) is float and abs(x) >= 2**53:
        return int(Decimal(str(x)))
    return x


def ratio(x):
    return Fraction(x if type(x) is int else Decimal(str(x)))


def differences(selected, reference):
    return {k: recorded(selected[k]) - recorded(value) for k, value in reference.items()}


def _text(rate):
    with localcontext() as context:
        context.prec = 16
        return str(Decimal(rate.numerator) / Decimal(rate.denominator))


def _slope(a, b):
    return (a[1] - b[1]) / (b[0] - a[0])


def exchange_rates(ranked, objectives):
    """Minimize rate * signed(x) + signed(y). Retain exact ties on supporting lines."""
    varying = [k for k in sorted(objectives) if len({recorded(r["metrics"][k]) for r in ranked}) > 1]
    if len(varying) != 2:
        return None
    x, y = varying

    def signed(row, key):
        v = ratio(row["metrics"][key])
        return v if objectives[key]["sense"] == "min" else -v

    def coefficient(key):
        g = objectives[key]
        return ratio(g["weight"]) / ratio(g["scale"])

    ids = {}
    for row in ranked:
        point = (signed(row, x), signed(row, y))
        ids.setdefault(point, []).append(row["id"])
    # All other objectives are constant on the front. With x increasing, y strictly decreases.
    hull = []
    for p in sorted(ids):
        while len(hull) >= 2 and _slope(hull[-2], hull[-1]) < _slope(hull[-1], p):
            hull.pop()
        hull.append(p)
    ranges = []
    lower = Fraction(0)
    for i in range(len(hull) - 1, -1, -1):
        upper = _slope(hull[i - 1], hull[i]) if i else None
        ranges.append(dict(ids=ids.pop(hull[i]), lower=_text(lower),
                           upper=None if upper is None else _text(upper), tie_only=lower == upper))
        lower = upper
    return dict(per_unit_improvement_in=x, expressed_in=y, current_rate=_text(coefficient(x) / coefficient(y)),
                ranges=ranges, unsupported_ids=sorted(i for group in ids.values() for i in group))
