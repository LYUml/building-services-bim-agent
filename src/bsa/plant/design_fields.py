"""Validate project fields, component marks and dimensions at the plant boundary."""

import math
import re


def positive(v):
    return type(v) in (int, float) and math.isfinite(v) and v > 0


def fields(row, required, optional=""):
    if (
        not isinstance(row, dict)
        or set(required.split()) - row.keys()
        or row.keys() - set((required + " " + optional).split())
    ):
        raise ValueError("Expected fields " + required + " with optional " + optional)


def identity(key):
    if not isinstance(key, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,47}", key
    ):
        raise ValueError("Use short, unambiguous component marks")
    return key.casefold()


def vector(p, size=False):
    if (
        not isinstance(p, list)
        or len(p) != 3
        or any(
            type(v) not in (int, float) or not math.isfinite(v) or (size and v <= 0.024)
            for v in p
        )
    ):
        raise ValueError(
            "Expected three coordinates or positive device dimensions in metres"
        )
    return p
