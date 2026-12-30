"""Independently alter separate copies using the host API, without the map exporter."""

import ctypes as c
from pathlib import Path

from bsa.model_adapters.sketchup import entities as ent
from bsa.model_adapters.sketchup import host, scene
from bsa.model_adapters.sketchup.native import API


def edit(api, document, change):
    root = api.ref("ModelGetEntities", document)
    layers = {scene.tag_name(api, g): g for g in api.collect(root, "Entities", "Groups")}
    parent = layers["13 BSA Workplane"]
    cells = api.collect(ent.items(api, parent), "Entities", "Groups")
    g = cells[0]
    if change == "relocated":
        pos, basis = ent.placement(api, g)
        ent.place(api, g, (pos[0] + 0.04, *pos[1:]), basis)
    elif change == "changed":
        data = ent.record(api, g, dictionary_name=b"BSA.Analysis")
        data["readings"]["illuminance_lux"] += 1
        ent.tag(api, g, data, dictionary_name=b"BSA.Analysis")
    elif change == "repainted":

        def face(cell):
            return api.collect(ent.items(api, cell), "Entities", "Faces")[0]

        other = api.ref("FaceGetFrontMaterial", face(cells[-1]))
        api.call("FaceSetBackMaterial", face(g), other)
    elif change == "hidden":
        api.call("DrawingElementSetHidden", ent.drawing(api, g), c.c_bool(True))
    elif change == "label":
        body = ent.items(api, layers["14 BSA Value scale"])
        ref = api.collect(body, "Entities", "Texts")[0]
        api.call("TextSetString", ref, b"Changed")
    elif change == "angle":
        camera = api.ref("ModelGetCamera", document)
        api.call("CameraSetPerspective", camera, c.c_bool(True))
    else:
        raise ValueError("Unknown native test")


def main():
    directory = Path.cwd()
    api = API(host.verified()[0])
    try:
        for change in ("relocated", "changed", "repainted", "hidden", "label", "angle"):
            with api.model(directory / "original.skp") as model:
                edit(api, model, change)
                api.save(model, directory / (change + ".skp"))
    finally:
        api.close()


if __name__ == "__main__":
    main()
