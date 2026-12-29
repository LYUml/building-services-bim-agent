"""Controlled edits of a disposable synthetic file, called with Blender in a test."""

from pathlib import Path


def main():
    import json

    import bmesh
    import bpy

    root = Path.cwd()
    bpy.ops.wm.open_mainfile(filepath=str(root / "model.blend"), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    objs = {x.get("bsa_uid"): x for x in scene.objects if x.get("bsa_uid")}
    room = objs["room-a"]
    eval_obj = room.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = eval_obj.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    volume = abs(bm.calc_volume())
    bm.free()
    eval_obj.to_mesh_clear()
    (root / "volume.json").write_text(json.dumps(volume), encoding="utf8")
    # The peer reference remains intact while the geometry moves.
    terminal = objs["terminal-south"]
    terminal.location.x += 0.02
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "moved.blend"))
    terminal.location.x -= 0.02
    body = next(obj for obj in objs["trunk"].children if obj["bsa_kind"] == "envelope")
    body.data.vertices[0].co.y += 0.05
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "mesh.blend"))
    bpy.ops.wm.read_factory_settings(use_empty=False)
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "untagged.blend"))


if __name__ == "__main__":
    main()
