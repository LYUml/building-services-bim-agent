"""Explicit coordination volumes for hosts with name-value property sets."""

from .model import CoordinationBox

LENGTHS = ("box_length_m", "box_width_m", "box_height_m")
AXES = ("box_axis_x", "box_axis_y", "box_axis_z")
TEXT = ("box_kind", "box_reference")
FIELDS = (*TEXT, *LENGTHS, *AXES)


def corners(element):
    """Four base corners in project coordinates, in local X then local Y order."""
    from .sweep_mesh import envelope

    if not element.box:
        return ()
    points, _ = envelope(element, (0.0, 0.0, 0.0))
    return tuple(points[:4])


def category(element):
    if not element.box:
        return "envelope"
    if element.role == "equipment":
        return "unit"
    return "return" if {p.service for p in element.ports} == {"return_air"} else "terminal"


def properties(box):
    if box is None:
        return {}
    return dict(
        box_kind=box.kind,
        box_reference=box.reference,
        **dict(zip(LENGTHS, box.size_m, strict=True)),
        **dict(zip(AXES, box.x_axis, strict=True)),
    )


def extract(data, *, rotate=None):
    """Consume a complete record. Partial metadata is an error."""
    if not data.keys() & set(FIELDS):
        return None
    return CoordinationBox.read(
        dict(
            kind=data.pop("box_kind", None),
            reference=data.pop("box_reference", None),
            size_m=tuple(data.pop(k, None) for k in LENGTHS),
            x_axis=tuple(data.pop(k, None) for k in AXES),
        ),
        rotate=rotate,
    )
