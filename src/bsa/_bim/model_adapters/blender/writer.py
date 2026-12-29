"""Build editable centreline meshes, port references, envelopes and room curves."""

from ...readback import SCHEMA, envelopes
from ...readback.primitives import transverse
from ...readback.sections import cross, delta, unit
from ...readback.sweep_mesh import envelope


def _fields(obj, record, *keys):
    for key in keys:
        value = getattr(record, key)
        if value is not None:
            obj["bsa_" + key] = value


def _mesh(name, vertices, edges, faces):
    import bpy

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, edges, faces)
    mesh.update()
    return mesh


class Scene:
    def __init__(self, model, *, panes):
        import bpy

        self.scene = bpy.context.scene
        self.scene.unit_settings.system = "METRIC"
        self.scene.unit_settings.scale_length = 1.0
        self.scene["bsa_frame"] = model.frame
        self.scene["bsa_profile"] = SCHEMA
        if model.architecture:
            self.scene["bsa_architecture_count"] = len(model.architecture)
        if panes:
            self.scene["bsa_glazing_count"] = sum(len(group) for group in panes.values())
        self.groups = {}
        self.ports = {}
        self.materials = {}
        for category, name, color in (
            ("element", "01  Components", (0.18, 0.26, 0.32, 1.0)),
            ("axis", "02  Centrelines", (0.10, 0.21, 0.29, 1.0)),
            ("envelope", "03  Coordination envelopes", (0.13, 0.51, 0.65, 1.0)),
            ("port", "04  Connectors", (0.95, 0.48, 0.10, 1.0)),
            ("space", "05  Spaces", (0.34, 0.66, 0.53, 0.12)),
            ("building", "09  Walls columns and railings", (0.74, 0.72, 0.66, 1.0)),
            ("reference", "10  Opening and stair extents", (0.48, 0.64, 0.76, 0.15)),
            ("unit", "06  Equipment envelopes", (0.12, 0.23, 0.38, 1.0)),
            ("terminal", "07  Terminal envelopes", (0.27, 0.59, 0.74, 1.0)),
            ("return", "08  Return terminal envelopes", (0.58, 0.31, 0.17, 1.0)),
            ("glazing", "11  Net glass", (0.12, 0.55, 0.82, 0.55)),
        ):
            if category == "glazing" and not panes:
                continue
            collection = bpy.data.collections.new(name)
            self.scene.collection.children.link(collection)
            self.groups[category] = collection
            material = bpy.data.materials.new(name)
            material.diffuse_color = color
            self.materials[category] = material

    def add(self, kind, label, location, *, data=None, parent=None, style=None):
        import bpy

        obj = bpy.data.objects.new(label, data)
        key = style or kind
        self.groups[key].objects.link(obj)
        obj["bsa_kind"] = kind
        if parent is not None:
            obj.parent = parent
        obj.location = location
        obj.color = self.materials[key].diffuse_color
        if data is not None:
            data.materials.append(self.materials[key])
        return obj

    def port(self, owner, uid, base, p):
        from mathutils import Matrix

        obj = self.add("port", owner.name + " / " + p.id, delta(p.origin_m or base, base), parent=owner)
        obj.empty_display_type = "ARROWS"
        obj.empty_display_size = 0.065
        _fields(obj, p, "id", "service", "system", "direction", "shape", "flow_l_s", "assigned_l_s")
        if p.size_m:
            obj["bsa_size_m"] = list(map(float, p.size_m))
        if p.connected is not None:
            obj["bsa_connected"] = p.connected
        for key in ("origin_m", "normal", "width_axis"):
            obj["bsa_has_" + key] = getattr(p, key) is not None
        if p.normal or p.width_axis:
            z = unit(p.normal) if p.normal else transverse(p.width_axis)
            x = unit(p.width_axis) if p.width_axis else transverse(z)
            y = unit(cross(z, x))
            obj.rotation_mode = "QUATERNION"
            obj.rotation_quaternion = Matrix((unit(cross(y, z)), y, z)).transposed().to_quaternion()
        self.ports[uid, p.id] = obj

    def element(self, e):
        base = (
            e.origin_m
            or next(iter(e.axis_m), None)
            or next((p.origin_m for p in e.ports if p.origin_m), (0.0, 0.0, 0.0))
        )
        label = e.mark or e.uid
        obj = self.add("element", label, base)
        obj.empty_display_type = "PLAIN_AXES"
        obj.empty_display_size = 0.12
        obj.show_name = e.mark is not None and e.role in ("terminal", "equipment")
        obj["bsa_has_origin_m"] = e.origin_m is not None
        _fields(obj, e, "uid", "role", "mark", "fitting", "length_m", "flow_l_s")
        for key, value in envelopes.properties(e.box).items():
            if value is not None:
                obj["bsa_" + key] = value
        if e.axis_m:
            vertices = [delta(p, base) for p in e.axis_m]
            mesh = _mesh(label + " axis", vertices, [(i, i + 1) for i in range(len(vertices) - 1)], [])
            line = self.add("axis", label + " axis", (0, 0, 0), data=mesh, parent=obj)
            line.show_in_front = True
        body = envelope(e, base)
        if body:
            mesh = _mesh(label + " envelope", body[0], [], body[1])
            self.add(
                "envelope", label + " envelope", (0, 0, 0), data=mesh, parent=obj, style=envelopes.category(e)
            )
        for p in e.ports:
            self.port(obj, e.uid, base, p)

    def space(self, s, part=None):
        import bpy

        label = part.uid if part else "Space " + (s.number or s.uid)
        curve = None
        base = (0.0, 0.0, 0.0)
        if s.loops_m:
            base = s.loops_m[0][0]
            curve = bpy.data.curves.new(label, "CURVE")
            curve.dimensions = "2D"
            curve.extrude = (s.height_m or 0.0) / 2
            curve.fill_mode = "BOTH"
            for loop in s.loops_m:
                spline = curve.splines.new("POLY")
                spline.points.add(len(loop) - 1)
                for pt, xyz in zip(spline.points, loop, strict=True):
                    x, y, z = delta(xyz, base)
                    if abs(z) > 1e-7:
                        raise ValueError("Blender floor rings need a common horizontal elevation")
                    pt.co = (x, y, 0.0, 1.0)
                spline.use_cyclic_u = True
            base = (base[0], base[1], base[2] + (s.height_m or 0) / 2)
        if part:
            style = "reference" if part.is_reference else "building"
            obj = self.add("architecture", label, base, data=curve, style=style)
            obj["bsa_part_kind"] = part.kind
            obj["bsa_source_uid"] = part.source_uid
            if part.is_reference:
                obj.display_type = "WIRE"
                obj.hide_render = True
        else:
            obj = self.add("space", label, base, data=curve)
            obj.display_type = "WIRE"
            obj.hide_render = True
        _fields(obj, s, "uid", "number", "name", "area_m2")
        if curve is None:
            _fields(obj, s, "height_m")
        return obj

    def glazing(self, room, openings):
        room.data.use_path = False
        for uid, item in openings.items():
            corners = item["polygon_m"]
            base = corners[0]
            mesh = _mesh(uid, [delta(p, base) for p in corners], [], [(0, 1, 2, 3)])
            obj = self.add("glazing", uid, delta(base, room.location), data=mesh, parent=room)
            obj["bsa_uid"] = uid


def create_scene(model, *, panes=None):
    import bpy

    panes = dict(panes or {})
    scene = Scene(model, panes=panes)
    for e in model.elements:
        scene.element(e)
    for e in model.elements:
        for p in e.ports:
            if p.peers:
                scene.ports[e.uid, p.id]["bsa_peer"] = scene.ports[p.peers[0]]
    for s in model.spaces:
        room = scene.space(s)
        if s.uid in panes:
            scene.glazing(room, panes.pop(s.uid))
    if panes:
        raise ValueError("Unknown Blender glazing host")
    for p in model.architecture:
        scene.space(p.profile(), p)
    bpy.context.view_layer.update()
