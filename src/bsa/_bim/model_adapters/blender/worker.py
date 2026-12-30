"""Trusted entry point for a disposable Blender process. Never run code from a model."""

import sys
from pathlib import Path


def main():
    # Only the installed BSA source tree contains the worker's imports.
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
    import bpy
    from bsa.readback import read
    from bsa.readback.codec import dump_json, load_json

    args = sys.argv[sys.argv.index("--") + 1 :]
    job = Path.cwd()
    target = job / "model.blend"
    if bpy.context.preferences.filepaths.use_scripts_auto_execute:
        raise ValueError("Disable automatic script execution in Blender")
    if args in (["write"], ["write-map"]):
        from bsa.model_adapters.blender.writer import create_scene

        bpy.ops.wm.read_factory_settings(use_empty=True)
        glass = job / "glazing.json"
        create_scene(read(job / "input.json"), panes=load_json(glass) if glass.exists() else {})
        if args == ["write-map"]:
            from bsa.model_adapters.blender.maps.writer import populate

            populate(bpy.context.scene, load_json(job / "grid.json"))
        status = bpy.ops.wm.save_as_mainfile(filepath=str(target), check_existing=True, compress=True)
        if "FINISHED" not in status or not target.is_file():
            raise ValueError("Blender did not save a model")
        result = dict(saved=True)
    elif args in (["read"], ["read-map"]):
        from bsa.model_adapters.blender.reader import read_scene

        status = bpy.ops.wm.open_mainfile(filepath=str(target), load_ui=False, use_scripts=False)
        if "FINISHED" not in status or Path(bpy.data.filepath).resolve() != target.resolve():
            raise ValueError("Blender did not reopen the selected model")
        if bpy.data.libraries or len(bpy.data.scenes) != 1:
            raise ValueError("Select one self-contained Blender exchange scene without linked libraries")
        bpy.context.view_layer.update()
        result = read_scene(bpy.context.scene)
        if args == ["read-map"]:
            from bsa.model_adapters.blender.maps.reader import extract

            result["map"] = extract(bpy.context.scene)
    else:
        raise ValueError("Unknown Blender operation")
    dump_json(job / "result.json", result)


if __name__ == "__main__":
    main()
