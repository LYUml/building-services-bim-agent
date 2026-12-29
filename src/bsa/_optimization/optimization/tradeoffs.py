"""Switching rates for a finite Pareto set with two varying objectives."""

from decimal import Decimal, localcontext
from fractions import Fraction


def _number(x):
    # Use the reported decimal values to avoid dropping near-collinear points by a tolerance.
    return Fraction(str(x))


def _text(rate):
    with localcontext() as context:
        context.prec = 16
        return str(Decimal(rate.numerator) / Decimal(rate.denominator))


def _slope(a, b):
    return (a[1] - b[1]) / (b[0] - a[0])


def exchange_rates(ranked, objectives):
    """Minimize rate * signed(x) + signed(y). Retain exact ties on supporting lines."""
    varying = [k for k in sorted(objectives) if len({r["metrics"][k] for r in ranked}) > 1]
    if len(varying) != 2:
        return None
    x, y = varying

    def signed(row, key):
        v = _number(row["metrics"][key])
        return v if objectives[key]["sense"] == "min" else -v

    def coefficient(key):
        g = objectives[key]
        return _number(g["weight"]) / _number(g["scale"])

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
