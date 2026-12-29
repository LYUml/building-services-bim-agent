"""Create an ordinary metric Blender survey and edit the independent BSA file."""

from pathlib import Path

import bpy

root = Path.cwd()


def save(name):
    assert "FINISHED" in bpy.ops.wm.save_as_mainfile(filepath=str(root / name), copy=True, compress=True)


def mesh(collection, name, location, vertices, faces):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    collection.objects.link(obj)
    obj.location = location
    return obj


def group(name):
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def raw():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    room = group("A-ROOM")
    vertices = [(x, y, z) for z in (-1.5, 1.5) for x, y in [(-4, -3), (4, -3), (4, 3), (-4, 3)]]
    sides = [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)]
    mesh(room, "room-a", (4, 3, 1.5), vertices, [(3, 2, 1, 0), (4, 5, 6, 7), *sides])
    glass = group("A-GLAZ")
    corners = [(0, -0.8, 0), (0, 0.8, 0), (0, 0.8, 1.2), (0, -0.8, 1.2)]
    east = mesh(glass, "W-East", (8, 3, 1.1), corners, [(0, 1, 2, 3)])
    mesh(glass, "W-West", (0, 3, 1.1), corners, [(3, 2, 1, 0)])
    save("survey.blend")
    east.data.vertices[2].co.x = 0.02
    save("invalid.blend")
    east.data.vertices[2].co.x = 0
    east.scale.y = 2
    save("scaled.blend")


def edit():
    source = root / "model.blend"
    assert "FINISHED" in bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
    obj = next(o for o in bpy.context.scene.objects if o.get("bsa_uid") == "W-East")
    assert obj.parent["bsa_uid"] == "room-a"
    assert len(obj.data.vertices) == 4 and len(obj.data.polygons) == 1
    obj.location.y += 0.125
    save("moved.blend")
    obj.parent = None
    save("orphan.blend")
    bpy.data.objects.remove(obj, do_unlink=True)
    save("missing.blend")


if __name__ == "__main__":
    if (root / "model.blend").is_file():
        edit()
    raw()
