"""Check the reopened Blender scene, renderable triangles and material colours."""

from math import dist

from ....readback import result_fields
from ... import result_layout as layout
from ..inspection import validate_transform, world
from . import view


def _properties(owner):
    return {key[4:]: v for key, v in owner.items() if key.startswith("bsa.")}


def _visible(item):
    validate_transform(item)
    if (
        item.parent
        or item.hide_viewport
        or item.hide_render
        or not item.visible_get()
        or len(item.users_collection) != 1
    ):
        raise ValueError("Hidden, shared or nested workplane object")


def _colour(obj):
    from mathutils import Color

    if len(obj.material_slots) != 1 or not obj.material_slots[0].material:
        raise ValueError("Expected one material per workplane face")
    material = obj.material_slots[0].material
    rgba = material.diffuse_color
    rgb = [round(c * 255) for c in Color(rgba[:3]).from_scene_linear_to_srgb()]
    if (
        material.animation_data
        or material.library
        or any(not 0 <= c <= 255 for c in rgb)
        or dist(view.colour(rgb), rgba) > 2e-6
        or dist(obj.color, rgba) > 2e-6
    ):
        raise ValueError("Changed colour on a workplane object")
    return rgb


def _mesh(obj, *, marker=False):
    if obj.type != "MESH" or obj.display_type in ("WIRE", "BOUNDS"):
        raise ValueError("Expected a visible Blender result mesh")
    mesh = obj.data
    mesh.calc_loop_triangles()
    if (
        not mesh.polygons
        or any(p.hide or p.material_index for p in mesh.polygons)
        or any(e.is_loose for e in mesh.edges)
        or any(p.hide for p in mesh.vertices)
        or set(k for p in mesh.polygons for k in p.vertices) != set(range(len(mesh.vertices)))
    ):
        raise ValueError("Invalid face visibility, material or vertex coverage")
    xyz = [world(obj, 1.0, p.co) for p in mesh.vertices]
    colour = _colour(obj)
    if marker:
        (face,) = mesh.polygons
        return dict(loops_m=[[xyz[i] for i in face.vertices]], rgb=colour)
    return dict(faces=[[xyz[i] for i in p.vertices] for p in mesh.loop_triangles], rgb=colour)


def _camera(scene, z):
    obj = scene.camera
    scaling = scene.render
    shade = scene.display.shading
    if (
        scaling.engine != "BLENDER_WORKBENCH"
        or scaling.resolution_percentage != 100
        or (scaling.resolution_x, scaling.resolution_y) != view.SIZE
        or scaling.pixel_aspect_x != scaling.pixel_aspect_y
        or scaling.use_border
        or scaling.film_transparent
        or scene.view_settings.view_transform != "Standard"
        or scene.view_settings.exposure != 0
        or scene.view_settings.gamma != 1
        or shade.light != "FLAT"
        or shade.color_type != "MATERIAL"
        or shade.show_shadows
        or shade.show_xray
        or shade.show_cavity
        or shade.show_specular_highlight
    ):
        raise ValueError("Unexpected Blender workplane shading or aspect")
    cam = obj.data
    pos = world(obj, 1.0)
    if (
        cam.type != "ORTHO"
        or cam.shift_x
        or cam.shift_y
        or not cam.clip_start < pos[2] - z < cam.clip_end
        or cam.sensor_fit != "AUTO"
        or any(obj.rotation_euler)
    ):
        raise ValueError("Expected an orthographic Blender plan camera")
    return dict(position=pos, target=[pos[0], pos[1], z], up=[0, 1, 0], height_m=cam.ortho_scale)


def _legend(scene, groups, camera):
    plan = dict(camera=camera, key={}, panes={}, labels=[])
    for name, key in ((view.KEY, "key"), (view.PANES, "panes")):
        for obj in groups[name].objects:
            _visible(obj)
            if name == view.KEY and obj == scene.camera:
                continue
            if name == view.KEY and obj.type == "FONT":
                data = obj.data
                if (
                    _colour(obj) != layout.INK
                    or any(obj.rotation_euler)
                    or data.align_x != "LEFT"
                    or data.align_y != "CENTER"
                    or abs(data.size - view.text_size(camera)) > 1e-5
                ):
                    raise ValueError("Changed workplane label")
                plan["labels"].append((data.body, world(obj, 1.0)))
                continue
            uid = obj["bsa_marker"]
            if uid in plan[key]:
                raise ValueError("Duplicate workplane marker")
            plan[key][uid] = _mesh(obj, marker=True)
    return plan


def extract(scene):
    groups = scene.collection.children
    if scene.unit_settings.scale_length != 1.0 or any(
        name not in groups or groups[name].hide_viewport or groups[name].hide_render or groups[name].children
        for name in view.CATEGORIES
    ):
        raise ValueError("Missing or hidden Blender workplane collection")
    overlays = {obj for name in view.CATEGORIES for obj in groups[name].objects}
    if {obj for obj in scene.objects if not obj.get("bsa_kind")} != overlays or scene.camera not in set(
        groups[view.KEY].objects
    ):
        raise ValueError("Unexpected scene content or unassigned plan camera")
    field = result_fields.field(_properties(groups[view.DATA]))
    rows = []
    ids = {}
    for obj in groups[view.DATA].objects:
        _visible(obj)
        values = result_fields.cell(_properties(obj), field)
        key = values["sensor"]
        if key in ids or obj.name != layout.cell_name(values, field):
            raise ValueError("Repeated or renamed Blender sensor")
        ids[key] = obj.name
        rows.append(dict(**values, **_mesh(obj)))
    camera = _camera(scene, field["z_m"])
    return dict(field=field, cells=rows, ids=ids, plan=_legend(scene, groups, camera))
