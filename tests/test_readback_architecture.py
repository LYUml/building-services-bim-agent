"""Survey cut geometry must survive a real reopen without becoming thermal rooms."""

import json
import math
import os
from dataclasses import replace

import pytest
from bsa.model_adapters import ADAPTERS, Host, read_model
from bsa.readback import ArchitecturalPart, Model, Space
from bsa.readback.codec import load_json
from bsa.readback.comparison import compare
from bsa.readback.footprints import polygon
from bsa.readback.quality import inventory

from bsa import model_plan, readback, work_area, workspace

FRAME = "floor-survey"


def ring(x, y, w, d, z=2.9):
    u, v = math.cos(0.23), math.sin(0.23)
    return tuple(
        (a * u - b * v + 3, a * v + b * u - 8, z) for a, b in ((x, y), (x + w, y), (x + w, y + d), (x, y + d))
    )


def part(uid, original, kind, h, *rings):
    return ArchitecturalPart(uid=uid, source_uid=original, kind=kind, loops_m=rings, height_m=h)


SAMPLE = Model(
    frame=FRAME,
    elements=(),
    spaces=(
        Space(uid="space", number="3B", name="Lounge", loops_m=(ring(0, 0, 6, 4),), height_m=2.6, area_m2=24),
    ),
    architecture=(
        part("A1", "W1", "wall", 2.6, ring(0, -0.2, 2, 0.2)),
        part("A2", "W1", "wall", 0.5, ring(2, -0.2, 1, 0.2, 5.0)),
        part("A3", "W1", "wall", 2.6, ring(3, -0.2, 3, 0.2)),
        part("A4", "D1", "door_opening", 2.1, ring(2, -0.2, 1, 0.2)),
        part("A5", "G1", "window_opening", 1.4, ring(2, 4, 1, 0.2, 3.6)),
        part("A6", "P3", "column", 2.6, ring(-0.6, 0, 0.6, 0.6), ring(-0.45, 0.15, 0.3, 0.3)[::-1]),
        part("A7", "R4", "railing", 1.0, ring(6, -0.4, 0.05, 4.5)),
        part("A8", "T2", "stair_zone", 2.5, ring(6.3, 0, 1.5, 3.7)),
    ),
)


@pytest.fixture
def job(monkeypatch):
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


def saved(job, name):
    a = ADAPTERS[name]
    for dep in a.modules:
        pytest.importorskip(dep)
    path = job / ("model" + a.extension)
    a.write(SAMPLE, path, host=Host())
    return path


def test_identity_and_horizontal_geometry_contract():
    a = SAMPLE.architecture[0]
    assert readback.from_document(readback.to_document(SAMPLE)) == SAMPLE
    assert "architecture" not in readback.to_document(replace(SAMPLE, architecture=()))
    assert inventory(SAMPLE)["architecture"]["wall"] == 3
    assert inventory(SAMPLE)["spaces"] == 1
    with pytest.raises(ValueError, match="object uid"):
        replace(SAMPLE, architecture=(replace(a, uid="space"),))
    with pytest.raises(ValueError):
        ArchitecturalPart.from_profile(SAMPLE.spaces[0], kind="wall", source_uid="W")
    tilted = (*a.loops_m[0][:-1], (0, 0, 0))
    for changes in [
        dict(kind="wall-panel"),
        dict(loops_m=()),
        dict(source_uid=""),
        dict(height_m=0),
        dict(loops_m=(tilted,)),
    ]:
        with pytest.raises(ValueError):
            replace(a, **changes)
    for change in [
        dict(source_uid="W2"),
        dict(kind="column"),
        dict(height_m=1.26),
        dict(loops_m=(a.loops_m[0][:-1],)),
    ]:
        report = compare(
            SAMPLE, replace(SAMPLE, architecture=(replace(a, **change), *SAMPLE.architecture[1:]))
        )
        assert {r["field"] for r in report["differences"]} == change.keys()


def test_architectural_schema_distinct_from_room():
    js = pytest.importorskip("jsonschema")
    schema = load_json(workspace.ROOT / "contracts/model-readback-v1.json")
    doc = json.loads(json.dumps(readback.to_document(SAMPLE)))
    js.validate(doc, schema)
    doc["architecture"][0]["name"] = "Bed"
    with pytest.raises(js.ValidationError):
        js.validate(doc, schema)
    with pytest.raises(ValueError):
        readback.from_document(doc)


@pytest.mark.parametrize("name", ["exchange", "dxf", "rhino", "ifc", "sketchup", "blender"])
def test_native_horizontal_parts(job, name):
    if name in ("sketchup", "blender") and os.getenv("BSA_TEST_" + name.upper()) != "1":
        pytest.skip("Explicit local host required")
    path = saved(job, name)
    obs = read_model(name, path, frame=FRAME)
    assert compare(SAMPLE, obs.model, precision=ADAPTERS[name].precision)["differences"] == []
    if name == "sketchup":
        assert obs.evidence["architectural_volumes_checked"] == 8
        for p in SAMPLE.architecture:
            assert obs.native[p.uid]["native_volume_m3"] == pytest.approx(polygon(p)[0].area * p.height_m)


def test_geometry_only_projection_records_every_omission(job):
    from bsa.model_adapters import gbxml

    path = saved(job, "gbxml")
    obs = read_model("gbxml", path, frame=FRAME)
    result = gbxml.compare(SAMPLE, obs)
    assert result["status"] == "spaces_only"
    assert len(obs.model.spaces) == 1 and not obs.model.architecture
    assert result["omitted"] == dict(elements=0, ports=0, architecture=8)


def test_ifc_virtual_extents_and_hollow_post(job):
    pytest.importorskip("ifcopenshell")
    import ifcopenshell.geom
    import ifcopenshell.util.shape
    import ifcopenshell.validate as checks

    path = saved(job, "ifc")
    doc = ifcopenshell.open(path)
    log = checks.json_logger()
    checks.validate(doc, log, express_rules=True)
    assert not log.statements
    assert len(doc.by_type("IfcSpace")) == 1
    assert {i.Tag for i in doc.by_type("IfcVirtualElement")} == {"G1", "D1", "T2"}
    assert len(doc.by_type("IfcWall")) == 3 and len(doc.by_type("IfcRailing")) == 1
    (post,) = doc.by_type("IfcColumn")
    shape = ifcopenshell.geom.create_shape(ifcopenshell.geom.settings(), post)
    assert ifcopenshell.util.shape.get_volume(shape.geometry) == pytest.approx((0.6**2 - 0.3**2) * 2.6)
    post.Tag = "other"
    doc.write(str(path))
    with pytest.raises(ValueError, match="part identity"):
        read_model("ifc", path, frame=FRAME)


@pytest.mark.parametrize("name", ["dxf", "rhino", "ifc"])
def test_removed_native_part_fails_standalone_read(job, name):
    path = saved(job, name)
    if name == "dxf":
        import ezdxf

        doc = ezdxf.readfile(path)
        space = doc.modelspace()
        records = list(space.query('LWPOLYLINE[layer=="A-BUILDING"]'))
        assert len(records) == 6
        space.delete_entity(records[-2])  # inner ring of the post
        doc.saveas(path)
    elif name == "rhino":
        import rhino3dm

        doc = rhino3dm.File3dm.Read(str(path))
        target = next(o for o in doc.Objects if doc.Layers[o.Attributes.LayerIndex].Name == "A-REFERENCE")
        doc.Objects.Delete(target.Attributes.Id)
        assert doc.Write(str(path), 8)
    else:
        import ifcopenshell

        doc = ifcopenshell.open(path)
        doc.remove(doc.by_type("IfcRailing")[0])
        doc.write(str(path))
    with pytest.raises(ValueError, match="architectural"):
        read_model(name, path, frame=FRAME)


def test_only_intersections_are_cut_and_lower_rails_projected():
    visible = list(model_plan.cut.visible(SAMPLE))
    assert [p.uid for p in visible] == ["A1", "A3", "A4", "A5", "A6", "A7", "A8"]
    assert model_plan.cut.level(SAMPLE) == pytest.approx(4.1)
    assert {p.kind for p in visible if p.is_reference} == {"window_opening", "door_opening", "stair_zone"}
