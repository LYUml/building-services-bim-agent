"""Author untagged-by-BSA surveys in the signed C API, independent of BSA's model writer."""

from ctypes import byref
from pathlib import Path

from bsa.model_adapters.sketchup import entities, host, mesh, scene
from bsa.model_adapters.sketchup.native import API, INCH, Count, Matrix

I = entities.IDENTITY
CCW = ((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
CW = ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))


def define(api, doc, name):
    ref = api.ref("ComponentDefinitionCreate")
    api.call("ComponentDefinitionSetName", ref, name.encode())
    api.call("ModelAddComponentDefinitions", doc, Count(1), byref(ref))
    return ref, api.ref("ComponentDefinitionGetEntities", ref)


def add(api, parent, definition, name, *, origin=(0, 0, 0), basis=I, tag=None):
    ref = api.ref("ComponentDefinitionCreateInstance", definition)
    api.call("EntitiesAddInstance", parent, ref, None)
    api.call("ComponentInstanceSetName", ref, name.encode())
    matrix = Matrix()
    matrix.values[15] = 1
    for i in range(3):
        for j in range(3):
            matrix.values[i * 4 + j] = basis[i][j]
        matrix.values[12 + i] = origin[i] / INCH
    api.call("ComponentInstanceSetTransform", ref, byref(matrix))
    if tag is not None:
        api.call("DrawingElementSetLayer", api.cast("ComponentInstanceToDrawingElement", ref), tag)
    return ref


def fill(api, doc, parent, case):
    rooms = scene._layer(api, doc, "A-ROOM", True)
    glass = scene._layer(api, doc, "A-GLAZ", True)
    pane, clear = define(api, doc, "Clear opening")
    points = [(0, -0.8, 0), (0, 0.8, 0), (0, 0.8, 1.2), (0, -0.8, 1.2)]
    mesh.fill(api, clear, points, faces=[((0, 1, 2, 3),)])
    add(api, parent, pane, "W-East", origin=(dict(outside=8.05, escaped=18).get(case, 8), 3, 1.1), tag=glass)
    group = entities.group(api, parent, "W-East" if case == "duplicate" else "W-West", (0, 3, 1.1))
    api.call("DrawingElementSetLayer", entities.drawing(api, group), glass)
    mesh.fill(api, entities.items(api, group), points, faces=[((3, 2, 1, 0),)])
    definition, room = define(api, doc, "Office volume")
    vertices = [(x, y, z) for z in (0, 3) for x, y in ((0, 0), (8, 0), (8, 6), (0, 6))]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), *((i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4))]
    mesh.fill(api, room, vertices, faces=[(f,) for f in faces])
    add(api, parent, definition, "Office", tag=rooms)
    return definition, rooms


def build(api, doc, case):
    root = api.ref("ModelGetEntities", doc)
    if case == "components":
        fill(api, doc, root, case)
        return
    suite, interior = define(api, doc, "Repeated suite")
    room, room_tag = fill(api, doc, interior, case)
    transform = dict(
        scaled=((0.0, 2.0, 0.0), *CCW[1:]),
        mirrored=((0.0, -1.0, 0.0), *CCW[1:]),
        skew=((0.1, 1.0, 0.0), *CCW[1:]),
    ).get(case, CCW)
    origin = (8, 0, 0) if case == "cancelled" else (40, 10, 3)
    level = entities.group(api, root, "Level", origin, transform)
    parent = entities.items(api, level)
    if case == "cancelled":
        add(api, parent, suite, "West", origin=(0, 8, 0), basis=CW)
        return
    add(api, parent, suite, "First")
    if case == "escaped":
        add(api, parent, room, "Another suite", origin=(10, 0, 0), tag=room_tag)
        return
    xyz = dict(stack=(0, 0, 3), overlap=(0, 0, 0), intersect=(0, 0, 2.5)).get(case, (10, 0, 0))
    add(api, parent, suite, "Second", origin=xyz)
    # A decorative, unmarked scaled instance must not participate in the survey.
    decor, context = define(api, doc, "Context")
    mesh.fill(api, context, [(0, 0, 0), (1, 0, 0), (0, 1, 0)], faces=[((0, 1, 2),)])
    add(api, root, decor, "Context", basis=((0.5, 0, 0), *I[1:]))
    entities.group(api, root, "Ignored group")


if __name__ == "__main__":
    api = API(host.verified()[0])
    try:
        for case in (
            "pair",
            "stack",
            "cancelled",
            "components",
            "scaled",
            "skew",
            "mirrored",
            "duplicate",
            "outside",
            "overlap",
            "intersect",
            "escaped",
        ):
            with api.model() as doc:
                build(api, doc, case)
                api.save(doc, Path.cwd() / (case + ".skp"))
    finally:
        api.close()
