"""Bind optional catalogue constraints before any room geometry is loaded."""

import math

from . import samsung


def validate(brief):
    """Keep a named study bound to its published pair, speed, pressure and terminal."""
    if samsung.referenced(brief):
        samsung.validate(brief)


def _positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def catalogue(brief):
    """Each row covers the indoor/outdoor pair, three duties, airflow, pressure and sizes."""
    devices = brief["devices"]
    for row in devices:
        if (
            not isinstance(row, (list, tuple))
            or len(row) < 9
            or not all(isinstance(name, str) and name.strip() for name in row[:2])
            or not all(_positive(value) for value in row[2:])
            or row[2] <= row[3]
        ):
            raise ValueError("Invalid catalogue duties")
    for key in ("units", "supply"):
        source = brief["references"].get(key)
        if not isinstance(source, str) or not source.strip():
            raise ValueError("Missing source")
    if not devices or len({row[0] for row in devices}) != len(devices):
        raise ValueError("Duplicate or missing equipment")
    for table in brief["tmra"].values():
        if (
            not isinstance(table, (list, tuple))
            or len(table) < 2
            or any(
                not isinstance(row, (list, tuple))
                or len(row) != 3
                or not all(_positive(value) for value in row)
                for row in table
            )
            or any(a[0] >= b[0] for a, b in zip(table, table[1:]))
        ):
            raise ValueError("Invalid throw data")
