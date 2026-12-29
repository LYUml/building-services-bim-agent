"""Change native group placements and create an independent untagged A-ROOM solid."""

from pathlib import Path

from bsa.model_adapters.sketchup import entities, host, mesh, scene
from bsa.model_adapters.sketchup.native import API


def groups(api, body):
    return api.collect(body, "Entities", "Groups")


def edit(api, root, name):
    for g in groups(api, root):
        data = entities.record(api, g)
        if name == "moved" and data["uid"] == "terminal-south":
            pos, basis = entities.placement(api, g)
            entities.place(api, g, (pos[0] + 0.05, *pos[1:]), basis)
            return
        if data["uid"] == "trunk":
            for child in groups(api, entities.items(api, g)):
                tag = entities.record(api, child)
                if name == "broken" and tag["kind"] == "port":
                    entities.tag(api, child, dict(tag, peer_pid=123456789))
                    return
                if name == "solid" and tag["kind"] == "envelope":
                    entities.place(api, child, (0, 0.05, 0))
                    return
                if name == "scaled" and tag["kind"] == "axis":
                    entities.place(api, child, entities.ZERO, ((2.0, 0.0, 0.0), *entities.IDENTITY[1:]))
                    return
    raise AssertionError("Missing expected object")


def independent(api, model):
    layer = scene._layer(api, model, "A-ROOM", True)
    root = api.ref("ModelGetEntities", model)
    group = entities.group(
        api, root, "Studio", (9.0, -2.0, 0.75), ((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
    )
    api.call("DrawingElementSetLayer", entities.drawing(api, group), layer)
    points = [(x, y, z) for z in (0, 3) for x, y in ((0, 0), (6, 0), (6, 4), (0, 4))]
    faces = [
        ((3, 2, 1, 0),),
        ((4, 5, 6, 7),),
        *(((i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4),) for i in range(4)),
    ]
    mesh.fill(api, entities.items(api, group), points, faces=faces)
    entities.group(api, root, "No engineering tag")


def main():
    directory = Path.cwd()
    api = API(host.verified()[0])
    try:
        for name in ("moved", "broken", "solid", "scaled"):
            with api.model(directory / "model.skp") as model:
                edit(api, api.ref("ModelGetEntities", model), name)
                api.save(model, directory / (name + ".skp"))
        with api.model() as model:
            independent(api, model)
            api.save(model, directory / "raw.skp")
    finally:
        api.close()


if __name__ == "__main__":
    main()
