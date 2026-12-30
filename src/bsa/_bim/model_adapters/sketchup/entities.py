"""Native group attributes, placement and SketchUp identity. Positions are metric outside this file."""

import ctypes as c
import json
from ctypes import byref

from .native import INCH, Matrix

PROFILE = "bsa.skp/1"
DICTIONARY = b"BSA.Exchange"
KEY = b"record"
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
ZERO = (0.0, 0.0, 0.0)


def tag(api, group, data, *, model=False, dictionary_name=DICTIONARY):
    owner, ref = ("Model", group) if model else ("Entity", api.cast("GroupToEntity", group))
    dictionary = api.ref(owner + "GetAttributeDictionary", ref, dictionary_name)
    value = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False)
    with api.owned("TypedValue") as typed:
        api.call("TypedValueSetString", typed, value.encode())
        api.call("AttributeDictionarySetValue", dictionary, KEY, typed)


def record(api, group, *, model=False, kind="Group", dictionary_name=DICTIONARY):
    from ...readback.codec import parse_json

    owner, ref = ("Model", group) if model else ("Entity", api.cast(kind + "ToEntity", group))
    # Getting a nonexistent dictionary by name would create it in the open model.
    for d in api.collect(ref, owner, "AttributeDictionaries"):
        if api.text("AttributeDictionaryGetName", d) == dictionary_name.decode():
            with api.owned("TypedValue") as typed:
                api.call("AttributeDictionaryGetValue", d, KEY, byref(typed))
                data = parse_json(api.text("TypedValueGetString", typed))
                if not isinstance(data, dict):
                    raise ValueError("Invalid SketchUp group attributes")
                return data
    return None


def group(api, entities, name, origin=ZERO, basis=IDENTITY):
    ref = api.ref("GroupCreate")
    api.call("EntitiesAddGroup", entities, ref)
    api.call("GroupSetName", ref, name.encode())
    place(api, ref, origin, basis)
    return ref


def place(api, ref, origin, basis=IDENTITY):
    matrix = Matrix()
    for i, axis in enumerate(basis):
        for j, v in enumerate(axis):
            matrix.values[4 * i + j] = v
    for j, v in enumerate(origin):
        matrix.values[12 + j] = v / INCH
    matrix.values[15] = 1.0
    api.call("GroupSetTransform", ref, byref(matrix))


def placement(api, ref, kind="Group"):
    matrix = Matrix()
    api.call(kind + "GetTransform", ref, byref(matrix))
    v = tuple(matrix.values)
    if v[3::4] != (0.0, 0.0, 0.0, 1.0):
        raise ValueError("Unsupported homogeneous SketchUp transform")
    return tuple(x * INCH for x in v[12:15]), tuple(v[4 * i : 4 * i + 3] for i in range(3))


def persistent(api, group, kind="Group"):
    entity = api.cast(kind + "ToEntity", group)
    return api.scalar("EntityGetPersistentID", entity, kind=c.c_int64)


def instance(api, ref, kind):
    return api.cast("GroupToComponentInstance", ref) if kind == "Group" else ref


def volume(api, group, kind="Group"):
    component = instance(api, group, kind)
    return api.scalar("ComponentInstanceComputeVolume", component, None, kind=c.c_double) * INCH**3


def items(api, g, kind="Group"):
    if kind == "ComponentInstance":
        definition = api.ref("ComponentInstanceGetDefinition", g)
        return api.ref("ComponentDefinitionGetEntities", definition)
    return api.ref("GroupGetEntities", g)


def drawing(api, g, kind="Group"):
    return api.cast(kind + "ToDrawingElement", g)


def flag(data, key):
    value = data[key]
    if type(value) is not bool:
        raise ValueError("Invalid SketchUp observation flag")
    return value
