"""Strict checks shared by services, cost schedules and design studies."""

from math import isfinite


def keys(data, names, label):
    if not isinstance(data, dict) or set(data) != set(names):
        raise ValueError(f"{label} requires exactly {sorted(names)}")
    return data


def identifier(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing {label}")
    return value


def number(value, label, *, positive=False, minimum=None):
    if (type(value) not in (int, float) or abs(value) > 1e100 or not isfinite(value)
            or positive and value <= 0 or minimum is not None and value < minimum):
        raise ValueError(f"Invalid finite value for {label}")
    return value


def table(data, label):
    if not isinstance(data, dict) or not data:
        raise ValueError(f"Expected nonempty {label} mapping")
    for name in data:
        identifier(name, label)
    return data
