"""Exercise real SDK data, coordinate transforms and thermal handoff replay."""

from csv import DictReader
from importlib.util import find_spec
from math import cos, radians, sin
from shutil import copytree

import pytest
from bsa.model_adapters import read_model
from bsa.model_adapters.catalogue import detect
from bsa.model_adapters.osm import extraction
from bsa.readback.codec import dump_json, load_json
from bsa.readback.room_walls import check_opening
from bsa.source_refs import file_hash

from bsa import envelope_review, model_conversion, work_area, workspace

FRAME = "office-local"
UID = "skp-room-74.75.72"
DEMO = workspace.ROOT / "examples/model-readback"


@pytest.fixture(scope="module")
def sdk():
    if find_spec("openstudio") is None:
        pytest.skip("Optional OpenStudio SDK")
    import openstudio

    return openstudio


@pytest.fixture(scope="module")
def project(sdk):
    with work_area.scratch() as root, pytest.MonkeyPatch.context() as host:
        host.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


def xml_example(root):
    opts = dict(
        targets=["gbxml"], frame=FRAME, rooms=[UID], target_options=DEMO / "office-pair-envelope.json"
    )
    assert model_conversion.run(DEMO / "office-pair.json", root, **opts)["complete"]
    return root / "gbxml/model.xml"


@pytest.fixture(scope="module")
def example(project):
    xml = xml_example(project / "transfer")
    folder = project / "review"
    created = envelope_review.run(xml, folder, frame=FRAME)
    return xml, folder, created


def _placed(sdk, model):
    points = [sdk.Point3d(x, y, 0) for x, y in [(0, 0), (0, 4), (6, 4), (6, 0)]]
    room = sdk.model.Space.fromFloorPrint(points, 3, model).get()
    room.setName("Studio")
    face = next(
        f for f in room.surfaces() if f.surfaceType() == "Wall" and all(p.y() == 0 for p in f.vertices())
    )
    corners = [sdk.Point3d(x, 0, z) for x, z in ((2, 1), (4, 1), (4, 2), (2, 2))]
    pane = sdk.model.SubSurface(corners, model)
    assert pane.setSurface(face)
    assert pane.setSubSurfaceType("FixedWindow")
    pane.setName("A-GLAZ/Test glass")
    room.setXOrigin(11)
    room.setYOrigin(7)
    room.setZOrigin(3)
    room.setDirectionofRelativeNorth(90)
    zone = sdk.model.ThermalZone(model)
    assert room.setThermalZone(zone)
    return room, pane, zone


def test_general_osm_uses_true_site_coordinates_and_physical_counts(project, sdk):
    m = sdk.model.Model()
    m.getBuilding().setNorthAxis(30)
    source = project / "site.osm"
    s, p, z = _placed(sdk, m)
    z.setMultiplier(4)
    s.setFloorArea(25)
    s.setVolume(75)
    second, ordinary, _ = _placed(sdk, m)
    ordinary.setName("Window without net glass")
    second.setZOrigin(6)
    assert m.save(str(source), False)
    # A companion workflow is neither input nor executable.
    companion = project / "site"
    companion.mkdir()
    (companion / "workflow.osw").write_text("unused")
    assert detect(source) == "openstudio"
    status = read_model("openstudio", source, frame="site")
    assert status.evidence["openings"] == 2 and status.evidence["quantity_conflicts"] == 1
    assert len(status.model.spaces) == 2 and len(status.model.glazing) == 1
    window = status.model.glazing[0]
    # (3,0) after clockwise 90 degrees in the space, then clockwise 30 degrees about site origin.
    c, t = cos(radians(30)), sin(radians(30))
    assert window.uid == "Test glass" and window.area_m2 == pytest.approx(2)
    assert window.sill_center_m == pytest.approx((11 * c + 4 * t, 4 * c - 11 * t, 4), abs=1e-8)
    row = status.native[window.space_uid]
    assert row["multiplier"] == 4
    assert row["quantity_discrepancies"] == ["area", "volume"]
    assert row["measured_area_m2"] == pytest.approx(24) and row["measured_volume_m3"] == pytest.approx(72)
    assert row["sdk_area_m2"] == 25 and row["sdk_volume_m3"] == 75
    assert any("multipliers" in text for text in status.limitations)
    assert (companion / "workflow.osw").read_text() == "unused"


def test_openings_require_the_actual_patch():
    host = [(0, 0, 0), (5, 0, 0), (5, 0, 3), (0, 0, 3)]
    pane = [(1, 0, 1), (3, 0, 1), (3, 0, 2), (1, 0, 2)]
    check_opening(host, pane)
    for wrong in (list(reversed(pane)), [(x, 1, z) for x, y, z in pane], [(x - 1, 0, z) for x, y, z in pane]):
        with pytest.raises(ValueError):
            check_opening(host, wrong)


def test_declared_clear_pane_rejects_frame_multiplication_and_rehosting(sdk):
    for field in ("frame", "multiplier", "parent"):
        model = sdk.model.Model()
        room, w, _ = _placed(sdk, model)
        if field == "multiplier":
            assert w.setMultiplier(3)
        elif field == "frame":
            assert w.setWindowPropertyFrameAndDivider(sdk.model.WindowPropertyFrameAndDivider(model))
        else:
            sibling = next(
                face
                for face in room.surfaces()
                if face.surfaceType() == "Wall" and all(p.y() == 4 for p in face.vertices())
            )
            assert w.setSurface(sibling)
        with pytest.raises(ValueError, match="unframed|host wall"):
            extraction.inspect(model, FRAME, dict(warnings=[]))


def test_import_replay_rechecks_real_file_and_makes_no_changes(example, project):
    xml, folder, report = example

    def snapshot(p):
        return {x.name: (file_hash(x), x.stat().st_mtime_ns) for x in p.iterdir()}

    before = snapshot(folder)
    assert len(before) == 9 and not report["simulation_executed"] and not report["design_accepted"]
    replay = envelope_review.verify(xml, folder, frame=FRAME)
    assert replay == dict(report, replayed=True) and before == snapshot(folder)
    assert replay["translator"] == dict(
        sdk="3.11.0", schema_version="7.03", translator="GbXMLReverseTranslator", errors=[], warnings=[]
    )
    assert report["quantities"]["opaque_wall_m2"] == pytest.approx(80.16)

    def table(name):
        with (folder / name).open(encoding="utf-8-sig", newline="") as f:
            return list(DictReader(f))

    assert len(table("faces.csv")) == 6
    assert {p["mark"]: float(p["azimuth_deg"]) for p in table("windows.csv")} == {
        "W-East_74_75": 0,
        "W-West_74_75": 180,
    }
    assert [float(m["thickness_m"]) for m in table("layers.csv") if m["role"] == "floor"] == [0.05, 0.2]
    opts = dict(targets=["gbxml", "exchange"], frame=FRAME, target_options=DEMO / "office-pair-envelope.json")
    dst = project / "return"
    assert model_conversion.run(folder / "model.osm", dst, **opts)["complete"]
    assert file_hash(dst / "gbxml/model.xml") == file_hash(xml)


def test_shells_fail_before_output(project):
    root = project / "shell"
    result = model_conversion.run(DEMO / "office-pair.json", root, targets=["gbxml"], frame=FRAME)
    assert result["complete"]
    with pytest.raises(ValueError, match="7.03"):
        envelope_review.run(root / "gbxml/model.gbxml", project / "none", frame=FRAME)
    assert not (project / "none").exists()


def test_semantic_glass_edit_breaks_replay_even_if_valid_osm(example, project, sdk):
    xml, folder, _ = example
    copied = copytree(folder, project / "edited")
    path = copied / "model.osm"
    model = sdk.model.Model.load(str(path)).get()
    assert model.getSimpleGlazings()[0].setUFactor(3.1)
    assert model.save(str(path), True)
    with pytest.raises(ValueError, match="u_factor_w_m2k"):
        envelope_review.verify(xml, copied, frame=FRAME)
    with pytest.raises(ValueError, match="frame"):
        read_model("openstudio", path, frame="another-frame")


def test_different_surface_or_provenance_rejected_on_reopen(example, project, sdk):
    _, folder, _ = example
    path = folder / "model.osm"
    for kind in ("source", "slab", "volume", "rotation"):
        m = sdk.model.Model.load(str(path)).get()
        if kind == "source":
            m.getStandardOpaqueMaterials()[0].additionalProperties().resetFeature("BSASource")
        if kind == "slab":
            f = next(f for f in m.getSurfaces() if f.surfaceType() == "Floor")
            assert f.setOutsideBoundaryCondition("Outdoors")
        if kind == "volume":
            assert m.getSpaces()[0].setVolume(999)
        if kind == "rotation":
            m.getBuilding().setNorthAxis(10)
        with pytest.raises(ValueError):
            extraction.inspect(m, FRAME, dict(warnings=[]))


def test_extra_native_settings_outside_geometry_are_not_accepted(example, project, sdk):
    xml, folder, _ = example
    copied = copytree(folder, project / "unexpected")
    path = copied / "model.osm"
    model = sdk.model.Model.load(str(path)).get()
    sdk.model.ScheduleConstant(model).setValue(0.8)
    assert model.save(str(path), True)
    with pytest.raises(ValueError, match="OSM records"):
        envelope_review.verify(xml, copied, frame=FRAME)


def test_modified_table_fails_read_only_replay(example, project):
    xml, folder, _ = example
    copied = copytree(folder, project / "changed-table")
    (copied / "layers.csv").write_text("altered")
    with pytest.raises(ValueError, match="layers.csv"):
        envelope_review.verify(xml, copied, frame=FRAME)
    assert (copied / "layers.csv").read_text() == "altered"


def test_independent_optical_values_room_number_and_unicode(project):
    data = load_json(DEMO / "office-pair.json")
    data["spaces"][0].update(number="101", name="Studio, north & south")
    assert data["spaces"][0]["uid"] == UID
    spec = load_json(DEMO / "office-pair-envelope.json")
    spec["targets"]["gbxml"]["windows"]["W-East_74_75"].update(
        visible_transmittance=0.401, opening_type="FixedWindow", source="=fixture"
    )
    spec["targets"]["gbxml"]["basis"] = "Synthetic envelope. \u7a97\u6237"
    src = project / "mixed.json"
    config = project / "pane.json"
    dump_json(src, data)
    dump_json(config, spec)
    out = project / "mixed-xml"
    opts = dict(targets=["gbxml"], frame=FRAME, rooms=[UID], target_options=config)
    assert model_conversion.run(src, out, **opts)["complete"]
    dst = project / "mixed-osm"
    envelope_review.run(out / "gbxml/model.xml", dst, frame=FRAME)
    row = load_json(dst / "quality.json")["native"][UID]
    assert row["envelope"] == spec["targets"]["gbxml"]
    assert load_json(dst / "reopened.json")["spaces"][0]["number"] == "101"
    assert "'=fixture" in (dst / "windows.csv").read_text(encoding="utf-8-sig")
