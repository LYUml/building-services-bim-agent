"""One Rhino quad per net pane. Tagged mesh owners are room extrusion UUIDs."""

from ...readback import Glazing
from ...readback.glazing import locate
from .attributes import coords, tag

LAYER = "A-GLAZ"
COUNT = "BSA:NetGlassFaces"


def write(r, doc, model, owners, attrs):
    if not model.glazing:
        return
    doc.Strings[COUNT] = str(len(model.glazing))
    for room, group in locate(model).items():
        for uid, item in group.items():
            mesh = r.Mesh()
            mesh.Vertices.UseDoublePrecisionVertices = True
            for p in item["polygon_m"]:
                mesh.Vertices.AddPoint3d(*p)
            mesh.Faces.AddFace(0, 1, 2, 3)
            mesh.Normals.ComputeNormals()
            if not mesh.IsValid:
                raise ValueError("Invalid Rhino net glass quadrilateral")
            info = tag(attrs(LAYER, uid), "glazing", None, uid=uid, owner=owners[room])
            doc.Objects.AddMesh(mesh, info)


def _corners(r, obj, scale):
    mesh = obj.Geometry
    if (
        not isinstance(mesh, r.Mesh)
        or not mesh.IsValid
        or len(mesh.Faces) != 1
        or len(mesh.Vertices) != 4
        or set(mesh.Faces[0]) != set(range(4))
    ):
        raise ValueError("A-GLAZ expects one intact 3DM quadrilateral per mesh")
    return [coords(mesh.Vertices.Point3dAt(i), scale) for i in mesh.Faces[0]]


def read(r, doc, rows, spaces, native, scale, *, tagged):
    expected = doc.Strings[COUNT]
    if tagged and (expected or "0") != str(len(rows)) or not tagged and expected:
        raise ValueError("Missing or unexpected 3DM glazing")
    owners = {native[s.uid]["id"]: s.uid for s in spaces}
    result = []
    for guid, (obj, fields) in rows.items():
        room = None
        if tagged:
            if set(fields) != {"uid", "owner"} or fields["owner"] not in owners:
                raise ValueError("Unknown 3DM net glass owner")
            room = owners[fields["owner"]]
            uid = fields["uid"]
        else:
            uid = obj.Attributes.Name
        pane = Glazing.measured(uid, _corners(r, obj, scale), spaces, space_uid=room)
        result.append(pane)
        native[pane.uid] = dict(
            kind="glazing", id=guid, space_uid=pane.space_uid, measured_net_m2=pane.area_m2
        )
    return tuple(result)
