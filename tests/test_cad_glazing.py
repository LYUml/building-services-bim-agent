"""Check the native host references, edits and independent CAD survey layers."""

from uuid import uuid4

import pytest
from bsa.model_adapters import Host, dxf, read_model, rhino
from bsa.model_adapters.dxf.tags import APP, read_tags
from bsa.readback.comparison import compare

from bsa import readback, workspace

pytest.importorskip("shapely")
DEMO = workspace.ROOT / "examples/model-readback/glazed-office.json"
FRAME = "office-local"
BASE = [(0, 0), (8000, 0), (8000, 6000), (0, 6000)]
EAST = [(8000, 2200, 3100), (8000, 3800, 3100), (8000, 3800, 4300), (8000, 2200, 4300)]


@pytest.fixture
def project(monkeypatch, tmp_path):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    return tmp_path


def _external(what, src):
    if what == "dxf":
        z = pytest.importorskip("ezdxf")
        doc = z.new("R2018", units=z.units.MM)
        doc.layers.new("A-ROOM")
        doc.layers.new("A-GLAZ")
        m = doc.modelspace()
        pane = m.add_3dface(EAST, dxfattribs=dict(layer="A-GLAZ"))
        m.add_lwpolyline(BASE, close=True, dxfattribs=dict(layer="A-ROOM", elevation=2000, thickness=3000))
        doc.saveas(src)
        return "W-Dxf" + pane.dxf.handle
    r = pytest.importorskip("rhino3dm")
    doc = r.File3dm()
    doc.Settings.ModelUnitSystem = r.UnitSystem.Millimeters

    def layer(name):
        layer = r.Layer()
        layer.Name = name
        a = r.ObjectAttributes()
        a.LayerIndex = doc.Layers.Add(layer)
        return a

    a = layer("A-GLAZ")
    a.Name = "W-East"
    mesh = r.Mesh()
    for p in EAST:
        mesh.Vertices.Add(*p)
    mesh.Faces.AddFace(0, 1, 2, 3)
    doc.Objects.AddMesh(mesh, a)
    floor = r.PolylineCurve([r.Point3d(x, y, 2000) for x, y in [*BASE, BASE[0]]])
    plane = r.Plane(r.Point3d(0, 0, 2000), r.Vector3d(1, 0, 0), r.Vector3d(0, 1, 0))
    doc.Objects.AddExtrusion(r.Extrusion.CreateWithPlane(floor, plane, 3000, True), layer("A-ROOM"))
    assert doc.Write(str(src), 8)
    return "W-East"


@pytest.mark.parametrize("adapter,suffix", [("dxf", ".dxf"), ("rhino", ".3dm")])
def test_measure_untagged_cad_survey_in_mm(project, adapter, suffix):
    src = project / ("survey" + suffix)
    uid = _external(adapter, src)
    result = read_model(adapter, src, frame=FRAME)
    (pane,) = result.model.glazing
    (room,) = result.model.spaces
    assert pane.uid == uid and pane.space_uid == room.uid
    assert room.loops_m[0][0][2] == 2
    assert pane.sill_center_m == pytest.approx((8, 3, 3.1))
    assert pane.area_m2 == pytest.approx(1.92)
    assert result.evidence["measured_glazing_faces"] == 1


def _dxf(path, edit, saved, obs):
    ezdxf = pytest.importorskip("ezdxf")
    doc = ezdxf.readfile(path)
    face = doc.entitydb[obs.native["W-East"]["handle"]]
    assert face.dxftype() == "3DFACE" and face.dxf.layer == "A-GLAZ"
    assert read_tags(face)["room"] == obs.native["room-a"]["rings"][0]
    if edit == "owner":
        handle = next(v for v in face.get_xdata(APP) if v.code == 1005)
        tags = [(v.code, face.dxf.handle if v == handle else v.value) for v in face.get_xdata(APP)]
        face.set_xdata(APP, tags)
    elif edit == "missing":
        doc.modelspace().delete_entity(face)
    elif edit == "shift":
        face.translate(0, 125, 0)
    else:
        face.translate(5, 0, 0)
    doc.saveas(saved)


def _rhino(path, edit, saved, obs):
    r = pytest.importorskip("rhino3dm")
    doc = r.File3dm.Read(str(path))
    item = doc.Objects.FindId(obs.native["W-East"]["id"])
    assert isinstance(item.Geometry, r.Mesh) and item.Geometry.Vertices.UseDoublePrecisionVertices
    assert item.Attributes.GetUserString("BSA.owner") == obs.native["room-a"]["id"]
    if edit == "owner":
        assert item.Attributes.SetUserString("BSA.owner", str(uuid4()))
    elif edit == "missing":
        doc.Objects.Delete(obs.native["W-East"]["id"])
    elif edit == "shift":
        assert item.Geometry.Translate(r.Vector3d(0, 0.125, 0))
    else:
        assert item.Geometry.Translate(r.Vector3d(0.005, 0, 0))
    assert doc.Write(str(saved), 8)


@pytest.mark.parametrize(
    "adapter,module,library,suffix,alter",
    [("dxf", dxf, "ezdxf", ".dxf", _dxf), ("rhino", rhino, "rhino3dm", ".3dm", _rhino)],
)
@pytest.mark.parametrize("edit", ["shift", "owner", "missing", "outside"])
def test_tagged_panes_have_native_room_references(project, adapter, module, library, suffix, alter, edit):
    pytest.importorskip(library)
    src = project / ("original" + suffix)
    obj = readback.read(DEMO)
    module.write(obj, src, host=Host())
    obs = read_model(adapter, src, frame=FRAME)
    assert compare(obj, obs.model, precision=module.PRECISION)["status"] == "preserved"
    saved = project / ("edit" + suffix)
    alter(src, edit, saved, obs)
    if edit == "shift":
        reread = read_model(adapter, saved, frame=FRAME)
        east = next(p for p in reread.model.glazing if p.uid == "W-East")
        assert east.sill_center_m == pytest.approx((8, 3.125, 1.1))
        diff = compare(obj, reread.model, precision=module.PRECISION)
        assert diff["status"] == "changed" and len(diff["differences"]) == 1
        assert diff["differences"][0]["field"] == "sill_center_m"
    else:
        with pytest.raises(ValueError, match="owner|host|unexpected|vertical rectangle"):
            read_model(adapter, saved, frame=FRAME)
