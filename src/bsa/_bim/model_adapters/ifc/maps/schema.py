"""Identity and explicit metre-based properties for a room analysis exchange."""

from ....readback import result_fields
from ..properties import attributes, properties
from ..writer import guid

GROUP = "BSA_WORKPLANE"
CELL = "BSA_SENSOR"
FIELD_SET = "BSA_Workplane"
CELL_SET = "BSA_Reading"


def identity(field, *keys):
    return guid(field["frame"], GROUP, field["room_uid"], field["case"], field["metric"], *keys)


def title(field):
    return " / ".join((field["case"].upper(), field["title"], field["units"], field["status"].upper()))


def kind(key, value):
    if key in ("x_m", "y_m", "z_m"):
        return "IfcLengthMeasure"
    if key == "area_m2":
        return "IfcAreaMeasure"
    return {str: "IfcText", float: "IfcReal", bool: "IfcBoolean", int: "IfcInteger"}[type(value)]


def put(writer, item, name, values):
    attrs = {k: (kind(k, v), v) for k, v in values.items()}
    attributes(writer.m, item, attrs, gid=writer.gid, name=name)


def get(item, name):
    try:
        props = properties(item, name)
        definitions = item.IsDefinedBy
        if len(definitions) != 1 or len(definitions[0].RelatingPropertyDefinition.HasProperties) != len(
            props
        ):
            raise ValueError("Unexpected result property sets")
        values = {}
        for key, prop in props.items():
            value = prop.NominalValue.wrappedValue
            if prop.Unit or prop.NominalValue.is_a() != kind(key, value):
                raise ValueError("Changed unit or property type on " + key)
            values[key] = value
        return result_fields.field(values) if name == FIELD_SET else values
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError("Expected a complete set of typed workplane properties") from exc
