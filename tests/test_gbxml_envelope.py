"""Opt-in envelope geometry must survive reopening, independent of the declaration files."""

import json
import shutil
from copy import deepcopy
from math import cos, sin
from xml.etree import ElementTree as ET

import pytest
from bsa.model_adapters import ADAPTERS, read_model
from bsa.model_adapters.catalogue import detect, formats
from bsa.model_adapters.gbxml.profile import ENVELOPE, PROFILE, q
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

from bsa import model_conversion, workspace

DEMO = workspace.ROOT / "examples/model-readback"
PAIR = DEMO / "office-pair.json"
DOC = DEMO / "office-pair-envelope.json"
ROOM = "skp-room-74.75.72"
FRAME = "office-local"
OPTS = dict(frame=FRAME, rooms=[ROOM], target_options=DOC, targets=["gbxml", "exchange"])


@pytest.fixture(autouse=True)
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))


def test_projection_replays_and_does_not_leak_into_default(tmp_path):
    initial = formats()["formats"]["gbxml"]
    assert initial["target_options"] == dict(
        schema="bsa.gbxml-envelope/1", net_glazing=True, filename="model.xml"
    )
    assert not initial["net_glazing"] and initial["filename"] == "model.gbxml"
    out = tmp_path / "native"
    report = model_conversion.run(PAIR, out, **OPTS)
    assert report["complete"] and not report["design_accepted"]
    assert report["target_options"] == dict(
        file="target-options.json", sha256=file_hash(DOC), configured=["gbxml"]
    )
    assert load_json(DOC) == load_json(out / "target-options.json")
    assert report["targets"]["exchange"]["status"] == "preserved"
    info = report["targets"]["gbxml"]
    assert info["status"] == "spaces_only" and info["file"] == "gbxml/model.xml" and not info.get("omitted")
    path = out / info["file"]
    assert detect(path) == "gbxml"
    sample = read_model("gbxml", path, frame=FRAME)
    assert sample.evidence["exchange_profile"] == ENVELOPE and sample.evidence["version"] == "7.03"
    assert sample.native[ROOM]["envelope"] == load_json(DOC)["targets"]["gbxml"]
    assert sample.native[ROOM]["glazing"] == 2 and sample.native[ROOM]["measured_volume_m3"] == pytest.approx(
        144
    )
    assert sum(x.area_m2 for x in sample.model.glazing) == pytest.approx(3.84)
    result = load_json(out / "gbxml/comparison.json")
    assert result["envelope"]["surfaces"] == 6
    assert result["envelope"]["opaque"]["floor"]["layer_resistance_m2k_w"] == pytest.approx(
        0.05 / 0.03 + 0.2 / 1.95
    )
    assert result["envelope"]["opaque"]["exterior_wall"]["areal_heat_capacity_j_m2k"] == pytest.approx(336000)
    moved = shutil.copytree(out, tmp_path / "moved")
    assert model_conversion.verify(PAIR, moved, **OPTS)["replayed"]
    with pytest.raises(ValueError):
        model_conversion.verify(PAIR, moved, **(OPTS | dict(target_options=None)))
    legacy = tmp_path / "legacy"
    status = model_conversion.run(path, legacy, targets=["gbxml"], frame=FRAME)
    assert status["targets"]["gbxml"]["omitted"]["glazing"] == 2
    assert (
        read_model("gbxml", legacy / "gbxml/model.gbxml", frame=FRAME).evidence["exchange_profile"] == PROFILE
    )
    assert not ADAPTERS["gbxml"].net_glazing


def test_oblique_walls_labels_and_order(tmp_path):
    doc = load_json(PAIR)
    spec = load_json(DOC)
    panel = spec["targets"]["gbxml"]["windows"]["W-West_74_75"]
    panel.update(
        opening_type="FixedWindow",
        visible_transmittance=0.34,
        u_factor_w_m2k=3.1,
        source="Glass & opaque <study>",
    )

    def turn(p):
        x, y, z = p
        p[:] = [x * cos(0.4) - y * sin(0.4), x * sin(0.4) + y * cos(0.4), z]

    for room in doc["spaces"]:
        room["name"] = "A & B <office>"
        for loop in room["loops_m"]:
            loop.reverse()
            for pt in loop:
                turn(pt)
    doc["glazing"].reverse()
    for pane in doc["glazing"]:
        turn(pane["sill_center_m"])
    src = tmp_path / "skew.json"
    config = tmp_path / "declared.json"
    dump_json(src, doc)
    dump_json(config, spec)
    out = tmp_path / "set"
    kw = OPTS | dict(target_options=config)
    info = model_conversion.run(src, out, **kw)
    assert info["complete"], info["targets"]
    result = read_model("gbxml", out / "gbxml/model.xml", frame=FRAME)
    assert result.native[ROOM]["envelope"] == spec["targets"]["gbxml"]
    assert result.model.spaces[0].name == "A & B <office>"
    assert model_conversion.verify(src, out, **kw)["replayed"]


@pytest.mark.parametrize(
    "edit",
    [
        lambda r: r.update(command="do not execute"),
        lambda r: r.update(schema="other"),
        lambda r: r.update(frame="elsewhere"),
        lambda r: r.update(targets={}),
        lambda r: r["targets"].update(ifc={}),
        lambda r: r["targets"].update(exchange={}),
        lambda r: r["targets"].update(gbxml=None),
        lambda r: r["targets"]["gbxml"].update(basis=" "),
        lambda r: r["targets"]["gbxml"].update(basis="line\nline"),
        lambda r: r["targets"]["gbxml"].update(north="-Y"),
        lambda r: r["targets"]["gbxml"].update(space_uid="wrong-room"),
        lambda r: r["targets"]["gbxml"].update(scope="mid_floor"),
        lambda r: r["targets"]["gbxml"].update(ground_elevation_m=0),
        lambda r: r["targets"]["gbxml"]["opaque_constructions"].pop("roof"),
        lambda r: r["targets"]["gbxml"]["opaque_constructions"]["roof"].update(source=""),
        lambda r: r["targets"]["gbxml"]["opaque_constructions"]["floor"]["layers"][0].update(thickness_m=0),
        lambda r: r["targets"]["gbxml"]["windows"].pop("W-East_74_75"),
        lambda r: r["targets"]["gbxml"]["windows"]["W-East_74_75"].update(width_m=1.9),
        lambda r: r["targets"]["gbxml"]["windows"]["W-East_74_75"].update(opening_type="Door"),
        lambda r: r["targets"]["gbxml"]["windows"]["W-East_74_75"].update(u_factor_w_m2k=False),
        lambda r: r["targets"]["gbxml"]["windows"]["W-East_74_75"].update(visible_transmittance=1.01),
        lambda r: r["targets"]["gbxml"]["windows"]["W-East_74_75"].update(solar_heat_gain_coefficient=0),
    ],
)
def test_declarations_fail_before_creating_any_output(edit, tmp_path):
    data = load_json(DOC)
    edit(data)
    options = tmp_path / "options.json"
    dump_json(options, data)
    out = tmp_path / "none"
    with pytest.raises(ValueError):
        model_conversion.run(PAIR, out, **(OPTS | dict(target_options=options)))
    assert not out.exists()


def test_duplicate_keys_missing_or_unselected_inputs(tmp_path):
    path = tmp_path / "opts.json"
    path.write_text('{"frame":"one","frame":"two"}')
    for kw in (
        dict(target_options=path),
        dict(rooms=None),
        dict(target_options=tmp_path),
        dict(targets=["exchange"]),
    ):
        with pytest.raises(ValueError):
            model_conversion.run(PAIR, tmp_path / "none", **(OPTS | kw))
        assert not (tmp_path / "none").exists()


@pytest.fixture
def built(tmp_path):
    out = tmp_path / "out"
    assert model_conversion.run(PAIR, out, **OPTS)["complete"]
    return out / "gbxml/model.xml"


def _change(text, value):
    text.text = value


def _reverse(node):
    loop = node.find(".//" + q("PolyLoop"))
    loop[:] = list(reversed(list(loop)))


def _detach(root):
    hosts = [s for s in root.iter(q("Surface")) if s.find(q("Opening")) is not None]
    pane = hosts[0].find(q("Opening"))
    hosts[0].remove(pane)
    hosts[1].append(pane)


@pytest.mark.parametrize(
    "edit",
    [
        lambda r: r.set("version", "6.01"),
        lambda r: r.set("areaUnit", "SquareFeet"),
        lambda r: r.append(deepcopy(next(r.iter(q("Zone"))))),
        lambda r: r.append(deepcopy(next(r.iter(q("Layer"))))),
        lambda r: r.append(ET.Element(q("Material"), id="unused")),
        lambda r: next(r.iter(q("Space"))).set("zoneIdRef", "other"),
        lambda r: next(r.iter(q("Surface"))).set("exposedToSun", "true"),
        lambda r: next(r.iter(q("Surface"))).set("constructionIdRef", "C-roof"),
        lambda r: next(r.iter(q("AdjacentSpaceId"))).set("spaceIdRef", "Space-2"),
        lambda r: next(r.iter(q("Opening"))).set("coordinatesAbsolute", "false"),
        lambda r: next(r.iter(q("Opening"))).set("windowTypeIdRef", "Glass-9"),
        lambda r: next(r.iter(q("Opening"))).append(ET.Element(q("RectangularGeometry"))),
        lambda r: next(r.iter(q("MaterialId"))).set("materialIdRef", "M-roof-1"),
        lambda r: next(r.iter(q("Thickness"))).set("unit", "Feet"),
        lambda r: next(r.iter(q("Absorptance"))).set("type", "ExtVisible"),
        lambda r: next(r.iter(q("Transmittance"))).set("surfaceType", "1"),
        lambda r: _change(next(r.iter(q("U-value"))), "1_5"),
        lambda r: _change(next(r.iter(q("Volume"))), "144.001"),
        lambda r: _change(next(r.iter(q("Opening"))).find(".//" + q("Coordinate")), "0"),
        lambda r: _reverse(next(r.iter(q("Surface")))),
        lambda r: _reverse(next(r.iter(q("Opening")))),
        _detach,
    ],
)
def test_inconsistent_native_data_fails_without_any_sidecar(built, edit):
    tree = ET.parse(built)
    edit(tree.getroot())
    tree.write(built, encoding="utf-8")
    with pytest.raises(ValueError):
        read_model("gbxml", built, frame=FRAME)


def test_valid_changed_property_is_measured_but_fails_original_contract(built):
    tree = ET.parse(built)
    next(tree.iter(q("SolarHeatGainCoeff"))).text = "0.47"
    tree.write(built, encoding="utf-8")
    reopened = read_model("gbxml", built, frame=FRAME)
    assert reopened.native[ROOM]["envelope"]["windows"]["W-East_74_75"]["solar_heat_gain_coefficient"] == 0.47
    doc = load_json(DOC)["targets"]["gbxml"]
    _, project = ADAPTERS["gbxml"].options.prepare(reopened.model, doc)
    with pytest.raises(ValueError, match="properties"):
        project(reopened.model, reopened)
    with pytest.raises(ValueError):
        model_conversion.verify(PAIR, built.parents[1], **OPTS)


def test_original_declarations_and_snapshot_both_bound(built, tmp_path):
    same_data = tmp_path / "other.json"
    same_data.write_text(json.dumps(load_json(DOC)))
    with pytest.raises(ValueError, match="conversion.json"):
        model_conversion.verify(PAIR, built.parents[1], **(OPTS | dict(target_options=same_data)))
    (built.parents[1] / "target-options.json").write_text("{}")
    with pytest.raises(ValueError, match="target-options.json"):
        model_conversion.verify(PAIR, built.parents[1], **OPTS)
