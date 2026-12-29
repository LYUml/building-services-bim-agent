"""Editable CAD coordinates, native handles and the limited untagged room profile."""

import ezdxf
import pytest
from bsa.model_adapters import read_model
from bsa.model_adapters.dxf.tags import APP, read_tags
from bsa.observed_air import review
from bsa.readback.codec import load_json
from bsa.readback.quality import inventory

from bsa import model_exchange, workspace

EXAMPLE = workspace.ROOT / "examples/model-readback"
FRAME = "office-local"


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    return tmp_path


def _read(path):
    return read_model("dxf", path, frame=FRAME)


def _export(project):
    args = dict(adapter="exchange", target="dxf", frame=FRAME, brief=EXAMPLE / "duties.json")
    source = EXAMPLE / "model.json"
    out = project / "new"
    report = model_exchange.run(source, out, **args)
    assert report["conversion"]["status"] == "preserved"
    assert model_exchange.verify(source, out, **args)["conversion"]["air"] == "pass"
    path = out / "model.dxf"
    return path, ezdxf.readfile(path)


def test_dxf_stores_actual_axes_peers_and_room_height(project):
    path, doc = _export(project)
    result = _read(path)
    assert doc.units == ezdxf.units.MM
    assert len(doc.modelspace().query("POLYLINE")) == 3
    assert len(doc.modelspace().query("LWPOLYLINE")) == 1
    assert doc.modelspace().query("LWPOLYLINE").first.dxf.thickness == 3000
    assert inventory(result.model)["reciprocal_pairs"] == 6
    endpoint = doc.entitydb[result.native["terminal-south"]["ports"]["neck"]]
    assert read_tags(endpoint)["peer"] == result.native["south"]["ports"]["out"]
    endpoint.dxf.location = (4020, 1000, 2600)
    doc.saveas(project / "moved.dxf")
    changed = _read(project / "moved.dxf")
    assert review(changed.model, load_json(EXAMPLE / "duties.json"))["status"] == "fail"


@pytest.mark.parametrize("action", ["remove", "orphan", "duplicate", "units", "peer", "frame"])
def test_dxf_contradictions(project, action):
    path, doc = _export(project)
    item = _read(path).native["trunk"]
    entity = doc.entitydb[item["ports"]["in"]]
    if action == "remove":
        doc.modelspace().delete_entity(entity)
    elif action == "orphan":
        doc.modelspace().delete_entity(doc.entitydb[item["handle"]])
    elif action == "duplicate":
        doc.modelspace().add_entity(doc.entitydb[item["axis"]].copy())
    elif action == "units":
        doc.units = 0
    elif action == "peer":
        entity.set_xdata(APP, [(1000, "kind"), (1070, 1)])
    else:
        with pytest.raises(ValueError, match="frame"):
            read_model("dxf", path, frame="wrong")
        return
    doc.saveas(project / "edited.dxf")
    with pytest.raises(ValueError):
        _read(project / "edited.dxf")


def _external(units):
    doc = ezdxf.new("R2018", units=units)
    doc.layers.new("A-ROOM")
    return doc


@pytest.mark.parametrize("units,scale", [(ezdxf.units.M, 1.0), (ezdxf.units.MM, 1000.0)])
def test_explicit_room_layer_and_extrusion(project, units, scale):
    pytest.importorskip("shapely")
    doc = _external(units)
    m = doc.modelspace()
    for index in range(2):
        x = index * 4 * scale
        m.add_lwpolyline(
            [(x, 0), (x + 4 * scale, 0), (x + 4 * scale, 5 * scale), (x, 5 * scale)],
            close=True,
            dxfattribs=dict(layer="A-ROOM", elevation=5 * scale, thickness=3 * scale if not index else 0),
        )
    m.add_text("Ceiling 123", dxfattribs=dict(layer="A-ROOM"))
    doc.saveas(project / "rooms.dxf")
    obs = _read(project / "rooms.dxf")
    assert not obs.model.elements
    assert [s.height_m for s in obs.model.spaces] == [3, None]
    assert obs.model.spaces[0].loops_m[0][1] == (4, 0, 5)
    assert obs.evidence["ignored_entities"] == 1
    assert next(iter(obs.native.values()))["geometric_area_m2"] == 20


@pytest.mark.parametrize("mode", ["open", "nested", "arc", "void", "unknown_layer"])
def test_ambiguous_room_extraction(project, mode):
    pytest.importorskip("shapely")
    doc = _external(ezdxf.units.M)
    m = doc.modelspace()
    line = m.add_lwpolyline(
        [(0, 0), (5, 0), (5, 5), (0, 5)],
        close=mode != "open",
        dxfattribs={"layer": "0" if mode == "unknown_layer" else "A-ROOM"},
    )
    if mode == "arc":
        line[0] = (0, 0, 0, 0, 0.2)
    if mode in ("nested", "void"):
        m.add_lwpolyline(
            [(1, 1), (3, 1), (3, 3), (1, 3)],
            close=True,
            dxfattribs={"layer": "A-ROOM" if mode == "nested" else "A-VOID"},
        )
    doc.saveas(project / "rooms.dxf")
    with pytest.raises(ValueError):
        _read(project / "rooms.dxf")
