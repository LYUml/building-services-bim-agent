"""Independent room recognition, transfer of measured shafts and explicit losses."""

import importlib.util
import shutil
from dataclasses import replace

import pytest
from bsa.model_adapters import read_model
from bsa.model_adapters.moosas.rooms import source_room
from bsa.readback import read
from bsa.readback.codec import dump_json, load_json
from bsa.readback.locations import locate_terminals

from bsa import model_exchange, workspace

EXAMPLE = workspace.ROOT / "examples/model-readback"
FRAME = "office-local"
MOOSAS = pytest.mark.skipif(
    not all(importlib.util.find_spec(n) for n in ("networkx", "scipy", "shapely", "defusedxml")),
    reason="Requires the rooms extra",
)


@MOOSAS
@pytest.mark.parametrize("offset", (0.0011, 0.004, 0.008))
def test_short_survey_returns_survive_native_xml(offset):
    from bsa.model_adapters import Host, moosas

    from bsa import readback, work_area

    # A small transverse step between two longer parallel walls.
    ring = ((0, 0, 2.9), (4, 0, 2.9), (4, 3, 2.9), (1, 3, 2.9), (1, 3 + offset, 2.9), (0, 3 + offset, 2.9))
    space = readback.Space(uid="r", number="1", loops_m=(ring,), height_m=2.6, area_m2=12 + offset)
    model = readback.Model(frame="local", elements=(), spaces=(space,))
    with work_area.scratch() as root, pytest.MonkeyPatch.context() as patch:
        patch.setenv("BSA_PROJECT_ROOT", str(root))
        path = root / "model.moosas.json"
        moosas.write(model, path, host=Host())
        saved = read_model("moosas", path, frame=model.frame)
        metrics = moosas.compare(model, saved)
        assert metrics["status"] == "spaces_only"
        assert metrics["rooms"][0]["boundary_error_m"] < 1e-8
        assert metrics["rooms"][0]["footprint_difference_m2"] < 1e-8


def test_point_assignment_requires_unambiguous_geometry():
    geom = pytest.importorskip("shapely.geometry")
    data = read(EXAMPLE / "model.json")
    outline = geom.Polygon([(0, 0), (8, 0), (8, 6), (0, 6)], holes=[[(3, 0.5), (5, 0.5), (5, 1.5), (3, 1.5)]])
    zone = (outline, 0.0, 3.0)

    def count(rooms):
        return locate_terminals(data, rooms, boundary_m=0.001)["counts"]

    assert count({"r": zone}) == {"located": 1, "outside": 1}
    assert count({"a": zone, "b": zone}) == {"ambiguous": 1, "outside": 1}
    assert count({"a": (outline, 3.0, 3.0)}) == {"outside": 2}
    assert count({"r": (geom.box(0, 0, 4, 6), 0.0, 3.0)}) == {"ambiguous": 2}


@pytest.mark.parametrize("field", ["height", "area", "tilt", "empty"])
def test_missing_and_contradictory_room_inputs(field):
    pytest.importorskip("shapely")
    room = read(EXAMPLE / "model.json").spaces[0]
    changed = {
        "height": dict(height_m=None),
        "area": dict(area_m2=49.0),
        "tilt": dict(loops_m=(((0, 0, 0.1), *room.loops_m[0][1:]),)),
        "empty": dict(loops_m=()),
    }[field]
    with pytest.raises(ValueError):
        source_room(1, replace(room, **changed))


@MOOSAS
def test_native_xml_bundle_replay_and_room_shaft(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    data = load_json(EXAMPLE / "model.json")
    space = data["spaces"][0]
    space.pop("area_m2")
    space["loops_m"].append([[3, 0.5, 0], [5, 0.5, 0], [5, 1.5, 0], [3, 1.5, 0]])
    source = tmp_path / "office.json"
    dump_json(source, data)
    root = tmp_path / "moosas"
    options = dict(adapter="exchange", target="moosas", frame=FRAME, brief=EXAMPLE / "duties.json")
    result = model_exchange.run(source, root, **options)
    assert result["air"] == "pass" and result["conversion"]["air"] == "not_applicable"
    assert result["conversion"]["status"] == "spaces_only"
    assert not list(root.rglob("probe.json")) and not list(root.rglob("worker.log"))
    assert model_exchange.verify(source, root, **options)["replayed"]
    diff = load_json(root / "comparison.json")
    assert diff["omitted"] == {"elements": 7, "ports": 12}
    assert not diff["simulation_executed"] and not diff["design_accepted"]
    assert diff["terminal_locations"]["counts"] == {"located": 1, "outside": 1}
    assert diff["rooms"][0]["volume_m3"] == pytest.approx(138.0)
    bundle = read_model("moosas", root / "model.moosas.json", frame=FRAME)
    assert bundle.model.spaces[0].area_m2 == pytest.approx(46.0)
    assert bundle.native["room-a"]["area_basis"] == "derived_from_geometry"
    xml = root / "rooms/1/recognition/recognized.xml"
    raw = read_model("moosas", xml, frame=FRAME)
    assert raw.model.spaces[0].area_m2 == pytest.approx(48.0)
    assert not raw.model.elements and not raw.evidence["simulation_executed"]
    moved = tmp_path / "relocated"
    shutil.copytree(root, moved)
    assert model_exchange.verify(source, moved, **options)["replayed"]
    with (moved / "rooms/1/recognition/recognized.geo").open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(ValueError, match="Changed MOOSAS"):
        model_exchange.verify(source, moved, **options)
    with pytest.raises(ValueError, match="selected frame"):
        read_model("moosas", root / "model.moosas.json", frame="elsewhere")


@MOOSAS
def test_moosas_exchange_rejects_external_ids_and_dtd(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    path = tmp_path / "bad.moosas.json"
    dump_json(path, dict(schema="bsa.moosas-rooms/1", frame=FRAME, rooms=[{"id": "../other"}]))
    with pytest.raises(ValueError, match="room index"):
        read_model("moosas", path, frame=FRAME)
    xml = tmp_path / "raw.xml"
    xml.write_text("<!DOCTYPE model><model/>", encoding="utf8")
    xml.with_suffix(".geo").write_text("", encoding="utf8")
    with pytest.raises(ValueError, match="DTD"):
        read_model("moosas", xml, frame=FRAME)
