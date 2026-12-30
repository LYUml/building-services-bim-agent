"""Compare identity, connectivity, dimensions and placement after a real file reopen."""

from dataclasses import fields
from math import dist

from .model import Model


class _Differences:
    def __init__(self, precision):
        self.precision = precision
        self.changes = []
        self.max_error = {}

    def compare(self, key, field, a, b):
        if a == b:
            return
        if isinstance(a, tuple) and isinstance(b, tuple) and len(a) == len(b):
            if (
                field in ("origin_m", "axis_m", "loops_m", "sill_center_m", "normal", "width_axis")
                and a
                and type(a[0]) in (int, float)
            ):
                self.numeric(key, field, a, b, dist(a, b))
            else:
                for i, (x, y) in enumerate(zip(a, b, strict=True)):
                    self.compare((*key, i), field, x, y)
        elif type(a) in (float, int) and type(b) in (float, int):
            self.numeric(key, field, a, b, abs(a - b))
        else:
            self.changes.append(dict(object=key, field=field, before=a, after=b))

    def numeric(self, key, field, a, b, error):
        self.max_error[field] = max(error, self.max_error.get(field, 0))
        if error > self.precision.get(field, 0.0):
            self.changes.append(dict(object=key, field=field, before=a, after=b, error=error))

    def objects(self, parent, group, before, after, identity="uid"):
        old = {getattr(e, identity): e for e in before}
        new = {getattr(e, identity): e for e in after}
        for uid in sorted(old.keys() | new.keys()):
            key = (*parent, group, uid)
            if uid not in old or uid not in new:
                self.changes.append(dict(object=key, field="present", before=uid in old, after=uid in new))
                continue
            for field in fields(old[uid]):
                name = field.name
                left, right = getattr(old[uid], name), getattr(new[uid], name)
                if name == "ports":
                    self.objects(key, name, left, right, "id")
                elif name == "box" and (left or right):
                    if left and right:
                        for subfield, value in left.record().items():
                            self.compare(
                                (*key, "box"),
                                "width_axis" if subfield == "x_axis" else subfield,
                                value,
                                getattr(right, subfield),
                            )
                    else:
                        self.compare(
                            key, name, left.record() if left else None, right.record() if right else None
                        )
                elif name == "peers":
                    self.compare(key, name, tuple(sorted(left)), tuple(sorted(right)))
                else:
                    self.compare(key, name, left, right)


def glazing_differences(before, after, *, tolerance):
    """Check identity, supporting spaces and dimensions in room-only formats."""
    result = _Differences({k: tolerance for k in ("sill_center_m", "width_m", "height_m")})
    result.objects((), "glazing", before.glazing, after.glazing)
    return result.changes


def compare(before: Model, after: Model, *, precision=None):
    """Tolerances cover serialization only. The separate design check uses project inputs."""
    limits = dict(precision or {})
    if any(e.outer_diameter_m is not None for m in (before, after) for e in m.elements):
        limits.setdefault("outer_diameter_m", limits.get("size_m", 0.0))
    if before.glazing or after.glazing:
        limits.setdefault("sill_center_m", limits.get("loops_m", 0.0))
        limits.setdefault("width_m", limits.get("height_m", 0.0))
    result = _Differences(limits)
    result.compare((), "frame", before.frame, after.frame)
    result.objects((), "elements", before.elements, after.elements)
    result.objects((), "spaces", before.spaces, after.spaces)
    result.objects((), "glazing", before.glazing, after.glazing)
    result.objects((), "architecture", before.architecture, after.architecture)
    return dict(
        status="changed" if result.changes else "preserved",
        precision=result.precision,
        maximum_errors=result.max_error,
        differences=result.changes,
    )
