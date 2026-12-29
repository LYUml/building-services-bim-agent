"""Small typed XDATA records. Geometry lives on CAD entities, peers are native handles."""

from ...readback import envelopes
from ...readback.model import identifier, point

APP = "BSA_MODEL_1"
BUILDING = "BSA architectural profiles"
TEXT = {
    *envelopes.TEXT,
    "source_uid",
    "part_kind",
    "kind",
    "frame",
    "uid",
    "role",
    "mark",
    "fitting",
    "id",
    "service",
    "system",
    "direction",
    "shape",
    "number",
    "name",
}
REAL = {
    *envelopes.LENGTHS,
    *envelopes.AXES,
    "flow_l_s",
    "assigned_l_s",
    "length_m",
    "area_m2",
    "first_m",
    "second_m",
}
FLAGS = {"located", "connected"}
DIRECTIONS = {"normal", "width_axis"}
CODES = {
    **dict.fromkeys(TEXT, 1000),
    **dict.fromkeys(REAL, 1040),
    **dict.fromkeys(FLAGS, 1070),
    **dict.fromkeys(DIRECTIONS, 1013),
    "peer": 1005,
    "room": 1005,
    "ring": 1071,
}


def _text(value):
    if len(identifier(value).encode("utf8")) > 250:
        raise ValueError("DXF exchange fields support 250 UTF-8 bytes per value")
    return value


def attach(entity, kind, **kwargs):
    tags = []
    for key, value in dict(kind=kind, **kwargs).items():
        if value is None:
            continue
        if key in TEXT:
            value = _text(value)
        elif key in FLAGS:
            value = int(value)
        tags.extend([(1000, key), (CODES[key], value)])
    entity.set_xdata(APP, tags)


def read_tags(entity):
    tags = entity.get_xdata(APP)
    if not tags or len(tags) % 2:
        raise ValueError("Incomplete DXF exchange properties")
    data = {}
    for index in range(0, len(tags), 2):
        field, prop = tags[index], tags[index + 1]
        key = field.value
        if field.code != 1000 or key not in CODES or key in data or prop.code != CODES[key]:
            raise ValueError("Invalid or duplicate DXF exchange property")
        value = prop.value
        if key in FLAGS:
            if value not in (0, 1):
                raise ValueError("Invalid DXF observation flag")
            value = bool(value)
        elif key in DIRECTIONS:
            value = point(tuple(value))
        elif key in TEXT:
            value = _text(value)
        data[key] = value
    return data


def fields(obj, *names):
    return {name: getattr(obj, name) for name in names}


def engine():
    import ezdxf

    if ezdxf.__version__ != "1.4.5":
        raise ValueError("Pinned ezdxf 1.4.5 required")
    return ezdxf
