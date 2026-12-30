"""Save the actual analysis faces and scalar custom properties, in project metres."""

from ... import result_layout as layout
from ..writer import _mesh
from . import view


def _configure(scene, camera):
    import bpy

    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x, scene.render.resolution_y = view.SIZE
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.render.film_transparent = False
    if not scene.world:
        scene.world = bpy.data.worlds.new(view.TITLE)
    scene.world.color = (1.0, 1.0, 1.0)
    view.shading(scene.display.shading)
    scene.display.render_aa = "16"
    scene.camera = camera
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.shading.type = "SOLID"
                view.shading(space.shading)
                space.overlay.show_overlays = False
                space.region_3d.view_perspective = "CAMERA"
                space.region_3d.view_camera_zoom = 10.0


def _properties(owner, record):
    for key, value in record.items():
        owner["bsa." + key] = value


def _surface(name, faces):
    coordinates = {}
    polygons = []
    for ring in faces:
        polygons.append([coordinates.setdefault(tuple(p), len(coordinates)) for p in ring])
    return _mesh(name, list(coordinates), [], polygons)


def populate(scene, record):
    import bpy

    materials = {}
    groups = {}
    for name in view.CATEGORIES:
        group = bpy.data.collections.new(name)
        scene.collection.children.link(group)
        groups[name] = group

    def add(where, name, data, *, colour=None, position=(0.0, 0.0, 0.0)):
        obj = bpy.data.objects.new(name, data)
        groups[where].objects.link(obj)
        obj.location = position
        if colour is not None:
            rgb = tuple(colour)
            if rgb not in materials:
                material = bpy.data.materials.new("BSA " + bytes(rgb).hex())
                material.diffuse_color = view.colour(rgb)
                materials[rgb] = material
            obj.color = materials[rgb].diffuse_color
            data.materials.append(materials[rgb])
        return obj

    _properties(groups[view.DATA], record["field"])
    for row in record["cells"]:
        name = layout.cell_name(row["values"], record["field"])
        mesh = _surface(name, row["facets"])
        obj = add(view.DATA, name, mesh, colour=row["rgb"])
        _properties(obj, row["values"])
    plan = record["plan"]
    for tag, items in [(view.KEY, plan["key"]), (view.PANES, plan["panes"])]:
        for key, row in items.items():
            name = tag + " " + key
            obj = add(tag, name, _surface(name, row["loops_m"]), colour=row["rgb"])
            obj["bsa_marker"] = key
    for i, (text, pos) in enumerate(plan["labels"]):
        name = f"Map label {i + 1}"
        data = bpy.data.curves.new(name, "FONT")
        data.body = text
        data.size = view.text_size(plan["camera"])
        data.align_x = "LEFT"
        data.align_y = "CENTER"
        add(view.KEY, name, data, colour=layout.INK, position=pos)
    camera = bpy.data.cameras.new(view.TITLE)
    camera.type = "ORTHO"
    camera.ortho_scale = plan["camera"]["height_m"]
    camera.clip_end = max(1000.0, 10.0 * camera.ortho_scale)
    obj = add(view.KEY, view.TITLE, camera, position=plan["camera"]["position"])
    _configure(scene, obj)
    bpy.context.view_layer.update()
