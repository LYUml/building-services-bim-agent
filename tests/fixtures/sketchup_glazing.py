"""Create plain SketchUp groups without using the BSA exchange writer or its dictionaries."""

from pathlib import Path

from bsa.model_adapters.sketchup import entities, host, mesh, scene
from bsa.model_adapters.sketchup.native import API

AXES = ((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0))


def draw(api, model, case):
    layer = scene._layer(api, model, "A-GLAZ", True)
    root = api.ref("ModelGetEntities", model)
    for name, east in (("W-East", 8.0), ("W-West", 0.0)):
        centre = 3.125 if case == "shift" and east else 3.0
        x = east + 0.03 if case == "outside" and east else east
        group = entities.group(api, root, name, (x, centre, 1.1), AXES)
        api.call("DrawingElementSetLayer", entities.drawing(api, group), layer)
        vertices = [(-0.8, 0.0, 0.0), (0.8, 0.0, 0.0), (0.8, 0.0, 1.2), (-0.8, 0.0, 1.2)]
        if case == "trapezoid" and east:
            vertices[2] = (0.55, 0.0, 1.2)
        loop = (0, 1, 2, 3) if east else (3, 2, 1, 0)
        mesh.fill(api, entities.items(api, group), vertices, faces=[(loop,)])

    # Add the room last, in a different local coordinate system.
    layer = scene._layer(api, model, "A-ROOM", True)
    room = entities.group(api, root, "Office", (8.0, 0.0, 0.0), AXES)
    api.call("DrawingElementSetLayer", entities.drawing(api, room), layer)
    points = [(x, y, z) for z in (0, 3) for x, y in ((0, 0), (6, 0), (6, 8), (0, 8))]
    loops = [(3, 2, 1, 0), (4, 5, 6, 7), *((i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4))]
    mesh.fill(api, entities.items(api, room), points, faces=[(loop,) for loop in loops])


def main():
    api = API(host.verified()[0])
    try:
        for case in ("office", "outside", "shift", "trapezoid"):
            with api.model() as model:
                draw(api, model, case)
                api.save(model, Path.cwd() / (case + ".skp"))
    finally:
        api.close()


if __name__ == "__main__":
    main()
