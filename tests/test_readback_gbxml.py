"""ClosedShell geometry, analytical omissions, replay and XML dispatch."""

from xml.etree import ElementTree as ET

import pytest
from bsa.model_adapters import read_model
from bsa.model_adapters.catalogue import detect
from bsa.readback.codec import dump_json, load_json

from bsa import model_conversion, model_exchange, workspace

pytest.importorskip("shapely")
pytest.importorskip("defusedxml")
NS = "{http://www.gbxml.org/schema}"
DEMO = workspace.ROOT / "examples/model-readback"
FRAME = "office-local"


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    return tmp_path


def _save(path, source=DEMO / "model.json"):
    opts = dict(frame=FRAME, brief=DEMO / "duties.json", adapter="exchange", target="gbxml")
    assert model_exchange.run(source, path, **opts)["conversion"]["status"] == "spaces_only"
    assert model_exchange.verify(source, path, **opts)["conversion"]["air"] == "not_applicable"
    return path / "model.gbxml"


def _read(path):
    return read_model("gbxml", path, frame=FRAME)


def test_signed_faces_units_and_room_projection(project):
    path = _save(project / "shell")
    report = load_json(path.parent / "comparison.json")
    assert report["omitted"] == dict(ports=12, elements=7)
    assert report["rooms"][0]["volume_m3"] == 144
    assert not report["simulation_executed"] and not report["design_accepted"]
    assert report["terminal_locations"]["counts"] == {"located": 2}
    xml = ET.parse(path)
    root = xml.getroot()
    assert root.tag == NS + "gbXML" and root.get("version") == "6.01"
    assert len(list(root.iter(NS + "PolyLoop"))) == 6
    assert not any(
        list(root.iter(NS + x)) for x in ("Surface", "Zone", "Construction", "Schedule", "AirLoop")
    )
    room = _read(path).model.spaces[0]
    assert (room.uid, room.name, room.number) == ("room-a", "Synthetic office", "101")
    assert room.height_m == 3
    with pytest.raises(ValueError, match="frame"):
        read_model("gbxml", path, frame="elsewhere")
    xml.write(project / "case.XML", encoding="utf-16", xml_declaration=True)
    assert detect(project / "case.XML") == "gbxml"
    assert _read(project / "case.XML").model.spaces == (room,)


def test_caps_keep_an_actual_internal_void(project):
    model = load_json(DEMO / "model.json")
    space = model["spaces"][0]
    space["loops_m"].insert(0, [[3, 4, 0], [4, 4, 0], [4, 5.75, 0], [3, 5.75, 0]])
    space["area_m2"] -= 1.75
    source = project / "shaft.json"
    dump_json(source, model)
    path = _save(project / "room", source)
    observed = _read(path)
    assert len(observed.model.spaces[0].loops_m) == 2
    data = observed.native["room-a"]
    assert data["faces"] == 24 and data["measured_volume_m3"] == 138.75
    assert load_json(path.parent / "comparison.json")["rooms"][0]["holes"] == 1


def test_external_shell_units_and_declared_quantity_conflict(project):
    xml = ET.parse(_save(project / "input"))
    root = xml.getroot()
    del root.attrib["id"]
    root.set("lengthUnit", "Feet")
    root.find(".//" + NS + "ShellGeometry").set("unit", "Millimeters")
    for item in root.iter(NS + "Coordinate"):
        item.text = str(float(item.text) * 1000)
    room = root.find(".//" + NS + "Space")
    room.find(NS + "Area").set("unit", "SquareCentimeters")
    room.find(NS + "Area").text = "480000"
    room.find(NS + "Volume").text = "200"
    external = project / "external.xml"
    xml.write(external)
    obs = _read(external)
    assert obs.evidence["quantity_conflicts"] == 1
    assert obs.native["Space-1"]["quantity_discrepancies"] == ["volume"]
    assert obs.native["Space-1"]["measured_volume_m3"] == 144
    assert obs.native["Space-1"]["declared_volume_m3"] == 200
    assert obs.model.spaces[0].height_m == 3
    assert obs.model.spaces[0].number is None


@pytest.mark.parametrize(
    "problem",
    [
        "wall",
        "building",
        "balanced",
        "flip",
        "extra",
        "volume",
        "units",
        "coordinate",
        "open",
        "missing",
        "misplaced",
        "area",
        "version",
    ],
)
def test_incomplete_or_contradictory_shell(project, problem):
    xml = ET.parse(_save(project / "sample"))
    root = xml.getroot()
    geometry = root.find(".//" + NS + "ShellGeometry")
    faces = geometry.find(NS + "ClosedShell")
    if problem == "building":
        root.find(".//" + NS + "Building/" + NS + "Area").text = "290"
    elif problem == "wall":
        faces.remove(faces[2])
    elif problem == "balanced":
        faces[2] = faces[4]
    elif problem == "flip":
        faces[0][:] = list(reversed(faces[0]))
    elif problem == "extra":
        faces.append(faces[5])
    elif problem == "volume":
        root.find(".//" + NS + "Volume").text = "243"
    elif problem == "units":
        geometry.set("unit", "Furlongs")
    elif problem == "coordinate":
        faces[-1][0][0].text = "nan"
    elif problem == "open":
        faces[-1].remove(faces[-1][-1])
    elif problem == "missing":
        geometry.remove(faces)
    elif problem == "misplaced":
        faces[-1][-1][1].text = "1.2"
    elif problem == "area":
        root.find(".//" + NS + "Space/" + NS + "Area").text = "420"
    elif problem == "version":
        root.set("version", "other")
    out = project / "bad.xml"
    xml.write(out)
    with pytest.raises(ValueError):
        _read(out)


@pytest.mark.parametrize("problem", ["dtd", "unknown", "truncated"])
def test_dispatch_rejects_unknown_and_entity_expansion(project, problem):
    source = project / "other.xml"
    source.write_text("<model/>")
    assert detect(source) == "moosas"
    source.write_text(
        {
            "dtd": '<!DOCTYPE model [<!ENTITY test "x">]><model>&test;</model>',
            "unknown": "<data/>",
            "truncated": "<",
        }[problem]
    )
    with pytest.raises(ValueError):
        detect(source)


def _step(path):
    # 4x2 m floor, left side 3m high, right 4m. One wall is split at a mid-height joint.
    faces = [
        [(0, 0, 0), (0, 2, 0), (4, 2, 0), (4, 0, 0)],
        [(0, 0, 3), (2, 0, 3), (2, 2, 3), (0, 2, 3)],
        [(2, 0, 4), (4, 0, 4), (4, 2, 4), (2, 2, 4)],
        [(2, 2, 3), (2, 0, 3), (2, 0, 4), (2, 2, 4)],
        [(4, 0, 0), (4, 2, 0), (4, 2, 1.75), (4, 0, 1.75)],
        [(4, 0, 1.75), (4, 2, 1.75), (4, 2, 4), (4, 0, 4)],
        [(0, 2, 0), (0, 0, 0), (0, 0, 3), (0, 2, 3)],
        [(0, 0, 0), (4, 0, 0), (4, 0, 4), (2, 0, 4), (2, 0, 3), (0, 0, 3)],
        [(4, 2, 0), (0, 2, 0), (0, 2, 3), (2, 2, 3), (2, 2, 4), (4, 2, 4)],
    ]
    root = ET.Element("gbXML", xmlns=NS[1:-1], lengthUnit="Meters", version="0.37")
    campus = ET.SubElement(root, "Campus", id="site")
    building = ET.SubElement(campus, "Building", id="a")
    space = ET.SubElement(building, "Space", id="room")
    shell = ET.SubElement(ET.SubElement(space, "ShellGeometry", id="geometry"), "ClosedShell")
    for loop in faces:
        face = ET.SubElement(shell, "PolyLoop")
        for position in loop:
            point = ET.SubElement(face, "CartesianPoint")
            for x in position:
                ET.SubElement(point, "Coordinate").text = str(x)
    ET.ElementTree(root).write(path)


def test_stepped_ceiling_is_not_a_prism(project):
    path = project / "step.xml"
    _step(path)
    observation = _read(path)
    room = observation.model.spaces[0]
    assert room.height_m is None and room.area_m2 == 8
    assert observation.native[room.uid]["measured_volume_m3"] == 28
    assert observation.evidence["stepped_ceilings"] == 1
    report = model_conversion.run(path, project / "result", frame=FRAME, targets=["gbxml", "dxf", "exchange"])
    assert not report["complete"]
    assert report["targets"]["gbxml"]["status"] == "failed"
    assert report["targets"]["dxf"]["status"] == "preserved"
    assert report["targets"]["exchange"]["status"] == "preserved"
