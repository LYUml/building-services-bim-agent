"""Native OpenNURBS geometry and object references survive 3DM file boundaries."""

from uuid import uuid4

import pytest
from bsa.model_adapters import read_model
from bsa.observed_air import review
from bsa.readback.codec import dump_json, load_json
from bsa.readback.quality import inventory

from bsa import model_exchange, workspace

r = pytest.importorskip("rhino3dm")
pytest.importorskip("shapely")
EXAMPLE = workspace.ROOT / "examples/model-readback"
FRAME = "office-local"


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    return tmp_path


def _read(path):
    return read_model("rhino", path, frame=FRAME)


def _save(doc, path):
    assert doc.Write(str(path), 8)
    return path


def _export(project, source=EXAMPLE / "model.json"):
    args = dict(adapter="exchange", target="rhino", frame=FRAME, brief=EXAMPLE / "duties.json")
    dest = project / "run"
    assert model_exchange.run(source, dest, **args)["conversion"]["status"] == "preserved"
    assert model_exchange.verify(source, dest, **args)["conversion"]["air"] == "pass"
    return dest / "model.3dm"


def test_oriented_extrusions_and_measured_terminals(project):
    path = _export(project)
    doc = r.File3dm.Read(str(path))
    assert doc.ArchiveVersion == 80 and doc.Settings.ModelUnitSystem == r.UnitSystem.Meters
    obs = _read(path)
    assert inventory(obs.model)["reciprocal_pairs"] == 6
    assert obs.evidence["swept_envelopes_checked"] == 3
    for uid in ("trunk", "north", "south"):
        env = doc.Objects.FindId(obs.native[uid]["body"]).Geometry
        assert isinstance(env, r.Extrusion) and env.IsSolid
    endpoint = doc.Objects.FindId(obs.native["terminal-south"]["ports"]["neck"])
    assert endpoint.Attributes.GetUserString("BSA.peer") == obs.native["south"]["ports"]["out"]
    assert endpoint.Geometry.Translate(r.Vector3d(0.02, 0, 0))
    updated = _read(_save(doc, project / "moved.3dm"))
    assert review(updated.model, load_json(EXAMPLE / "duties.json"))["status"] == "fail"
    assert updated.native["room-a"]["geometric_area_m2"] == 48
    with pytest.raises(ValueError, match="frame"):
        read_model("rhino", path, frame="wrong")


@pytest.mark.parametrize(
    "action", ["owner", "axis", "lost", "wrong", "body", "port", "profile", "units", "extra", "count"]
)
def test_no_stale_or_mixed_evidence(project, action):
    path = _export(project)
    doc = r.File3dm.Read(str(path))
    item = _read(path).native["trunk"]
    port = doc.Objects.FindId(item["ports"]["in"])
    if action == "owner":
        doc.Objects.Delete(item["id"])
    elif action == "axis":
        doc.Objects.Delete(item["axis"])
    elif action == "lost":
        doc.Objects.Delete(item["ports"]["out"])
    elif action == "wrong":
        assert port.Attributes.SetUserString("BSA.peer", str(uuid4()))
    elif action in ("port", "body"):
        obj = port if action == "port" else doc.Objects.FindId(item["body"])
        assert obj.Geometry.Translate(r.Vector3d(0, 0.01, 0))
    elif action == "profile":
        doc.Strings["BSA:Profile"] = "invalid"
    elif action == "units":
        doc.Settings.ModelUnitSystem = r.UnitSystem.Yards
    elif action == "count":
        assert doc.Objects.FindId(item["id"]).Attributes.SetUserString("BSA.port_count", "2.0")
    else:
        assert port.Attributes.SetUserString("BSA.evidence", "unknown")
    edited = _save(doc, project / "changed.3dm")
    with pytest.raises(ValueError):
        _read(edited)


def test_hole_preserves_ring_order_and_winding(project):
    model = load_json(EXAMPLE / "model.json")
    space = model["spaces"][0]
    outer = space["loops_m"][0]
    hole = [[1, 1, 0], [2, 1, 0], [2, 2, 0], [1, 2, 0], [1, 1, 0]]
    space.update(loops_m=[hole, outer[::-1]], area_m2=47)
    source = project / "with-shaft.json"
    dump_json(source, model)
    path = _export(project, source)
    obs = _read(path)
    assert obs.model.spaces == read_model("exchange", source, frame=FRAME).model.spaces
    assert obs.native["room-a"]["geometric_area_m2"] == 47
    doc = r.File3dm.Read(str(path))
    room = doc.Objects.FindId(obs.native["room-a"]["id"]).Geometry
    assert room.IsSolid and room.ProfileCount == 2


def _external(layer="A-ROOM", units=r.UnitSystem.Millimeters):
    doc = r.File3dm()
    doc.Settings.ModelUnitSystem = units
    a = r.ObjectAttributes()
    level = r.Layer()
    level.Name = layer
    a.LayerIndex = doc.Layers.Add(level)
    return doc, a


def _outline(x, width, z=2000):
    return r.PolylineCurve(
        [r.Point3d(x + dx, y, z) for dx, y in ((0, 0), (width, 0), (width, 4000), (0, 4000), (0, 0))]
    )


def test_external_room_layers_in_mm_and_reexport(project):
    doc, attr = _external()
    plane = r.Plane(r.Point3d(0, 0, 2000), r.Vector3d(1, 0, 0), r.Vector3d(0, 1, 0))
    room = r.Extrusion.CreateWithPlane(_outline(0, 5000), plane, 3000, True)
    doc.Objects.AddExtrusion(room, attr)
    doc.Objects.AddCurve(_outline(5000, 4000), attr)
    path = _save(doc, project / "external.3dm")
    obs = _read(path)
    assert not obs.model.elements and obs.evidence["length_scale_m"] == 0.001
    assert [s.height_m for s in obs.model.spaces] == [3, None]
    assert [s.loops_m[0][0] for s in obs.model.spaces] == [(0, 0, 2), (5, 0, 2)]
    assert [v["geometric_area_m2"] for v in obs.native.values()] == [20, 16]
    args = dict(adapter="rhino", target="dxf", frame=FRAME)
    assert model_exchange.run(path, project / "dxf", **args)["conversion"]["status"] == "preserved"
    assert model_exchange.verify(path, project / "dxf", **args)["counts"]["spaces"] == 2


@pytest.mark.parametrize("kind", ["open", "ambiguous", "arc", "other", "void"])
def test_reject_unsupported_external_geometry(project, kind):
    doc, attr = _external({"other": "A-WALL", "void": "A-VOID"}.get(kind, "A-ROOM"))
    if kind == "open":
        doc.Objects.AddLine(r.Point3d(0, 0, 0), r.Point3d(1, 1, 1), attr)
    elif kind == "arc":
        doc.Objects.AddCurve(r.ArcCurve.CreateFromCircle(r.Circle(35)), attr)
    else:
        doc.Objects.AddCurve(_outline(0, 5000), attr)
        if kind == "ambiguous":
            doc.Objects.AddCurve(_outline(1000, 4500), attr)
    path = _save(doc, project / "wrong.3dm")
    with pytest.raises(ValueError):
        _read(path)
