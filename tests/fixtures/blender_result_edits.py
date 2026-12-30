"""Alter a native scene directly with bpy in an isolated test process."""

from pathlib import Path

import bpy


def edit(scene, name):
    item = scene.collection.children["13 BSA Workplane"].objects[0]
    if name == "moved":
        item.data.vertices[0].co.x += 0.02
    elif name == "repainted":
        item.data.materials[0].diffuse_color = (1.0, 1.0, 1.0, 1.0)
    elif name == "reading":
        item["bsa.reading.illuminance_lux"] += 0.1
    elif name == "hidden":
        item.hide_render = True
    elif name == "view":
        scene.camera.data.ortho_scale *= 1.2
    elif name == "north":
        scene.collection.children["14 BSA Value scale"].objects["14 BSA Value scale North"].location.x += 0.05
    elif name == "lighting":
        scene.display.shading.light = "STUDIO"
    else:
        raise AssertionError(name)


def main():
    folder = Path.cwd()
    source = folder / "original.blend"
    for name in ("moved", "repainted", "reading", "hidden", "view", "north", "lighting"):
        bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
        assert Path(bpy.data.filepath).resolve() == source
        edit(bpy.context.scene, name)
        target = folder / (name + ".blend")
        assert not target.exists()
        bpy.ops.wm.save_as_mainfile(filepath=str(target), check_existing=True)


if __name__ == "__main__":
    main()
