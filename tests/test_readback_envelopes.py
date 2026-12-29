"""Preserve declared allocations as native geometry, including arbitrary horizontal angles."""

import math
import os
from dataclasses import replace

import pytest
from bsa.model_adapters import ADAPTERS, Host, read_model
from bsa.readback import CoordinationBox, Element, Model, Port
from bsa.readback.comparison import compare
from bsa.readback.primitives import body_spec, straight

from bsa import readback, work_area

FRAME = "local-design"
BOX = CoordinationBox(
    kind="split_indoor",
    size_m=(0.9, 1.30, 0.44),
    x_axis=(math.cos(0.23), math.sin(0.23), 0.0),
    reference="TEST-INDOOR",
)
AT = (3.5, 5.8, 2.38)
PORT = Port(
    id="s",
    service="supply_air",
    normal=BOX.x_axis,
    direction="out",
    shape="round",
    size_m=(0.25,),
    origin_m=tuple(x + 0.45 * d for x, d in zip(AT, BOX.x_axis)),
)
UNIT = Element(uid="indoor", mark="U01", role="equipment", origin_m=AT, ports=(PORT,), box=BOX)
TERMINAL = Element(
    uid="supply",
    mark="S01",
    role="terminal",
    origin_m=(5.5, 6.8, 2.38),
    ports=(),
    box=replace(BOX, kind="terminal", size_m=(0.52, 0.52, 0.44), reference=None),
)
SAMPLE = Model(frame=FRAME, elements=(UNIT, TERMINAL))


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


def test_optional_box_schema_is_backward_compatible():
    import json

    from bsa.readback.codec import load_json

    from bsa import workspace

    check = pytest.importorskip("jsonschema")
    schema = load_json(workspace.ROOT / "contracts/model-readback-v1.json")
    check.validate(load_json(workspace.ROOT / "examples/model-readback/model.json"), schema)
    doc = json.loads(json.dumps(readback.to_document(SAMPLE)))
    check.validate(doc, schema)
    doc["elements"][0]["role"] = "terminal"
    with pytest.raises(check.ValidationError):
        check.validate(doc, schema)


def test_optional_dimensions_remain_explicit():
    blank = replace(UNIT, box=None)
    assert "box" not in readback.to_document(Model(frame=FRAME, elements=(blank,)))["elements"][0]
    assert body_spec(blank) is None and straight(UNIT) is None
    assert body_spec(UNIT).ends[0] == pytest.approx((3.5, 5.8, 2.16))
    assert readback.from_document(readback.to_document(SAMPLE)) == SAMPLE
    for wrong in (
        dict(x_axis=(1, 1, 0)),
        dict(x_axis=(0, 0, 1)),
        dict(size_m=(0.2, 0, 1)),
        dict(size_m=(1, 1, math.nan)),
        dict(kind="fan"),
        dict(reference=""),
    ):
        with pytest.raises(ValueError):
            replace(BOX, **wrong)
    for wrong in (
        dict(role="pipe"),
        dict(origin_m=None),
        dict(axis_m=(AT, PORT.origin_m)),
        dict(box=TERMINAL.box),
    ):
        with pytest.raises(ValueError):
            replace(UNIT, **wrong)
    doc = readback.to_document(SAMPLE)
    doc["elements"][0]["box"]["extra"] = 1
    with pytest.raises(ValueError):
        readback.from_document(doc)


def test_size_and_kind_and_removal_have_separate_differences():
    alternate = replace(UNIT, box=replace(BOX, size_m=(0.90, 1.28, 0.44), kind="equipment"))
    report = compare(SAMPLE, replace(SAMPLE, elements=(alternate, replace(TERMINAL, box=None))))
    assert report["status"] == "changed"
    assert {r["field"] for r in report["differences"]} == {"size_m", "kind", "box"}


@pytest.mark.parametrize("name", ("exchange", "dxf", "ifc", "rhino", "sketchup", "blender"))
def test_native_box_roundtrip(job, name):
    if name in ("sketchup", "blender") and os.getenv("BSA_TEST_" + name.upper()) != "1":
        pytest.skip("Explicit local host required")
    path = saved(job, name)
    obs = read_model(name, path, frame=FRAME)
    results = compare(SAMPLE, obs.model, precision=ADAPTERS[name].precision)
    assert results["differences"] == []
    if name in ("ifc", "rhino", "sketchup", "blender"):
        assert obs.evidence["swept_envelopes_checked"] == 2
    if name == "sketchup":
        assert obs.native["indoor"]["envelope"]["native_volume_m3"] == pytest.approx(math.prod(BOX.size_m))


def test_ifc_checked_body_class_and_properties(job):
    pytest.importorskip("ifcopenshell")
    import ifcopenshell.geom
    import ifcopenshell.util.shape
    import ifcopenshell.validate as checks

    path = saved(job, "ifc")
    m = ifcopenshell.open(path)
    log = checks.json_logger()
    checks.validate(m, log, express_rules=True)
    assert not log.statements
    (unit,) = m.by_type("IfcUnitaryEquipment")
    assert unit.PredefinedType == "SPLITSYSTEM" and unit.ObjectType == BOX.reference
    shape = ifcopenshell.geom.create_shape(ifcopenshell.geom.settings(), unit)
    assert ifcopenshell.util.shape.get_volume(shape.geometry) == pytest.approx(math.prod(BOX.size_m))
    solid = unit.Representation.Representations[0].Items[0]

    def check():
        changed = job / "changed.ifc"
        m.write(str(changed))
        with pytest.raises(ValueError, match="envelope"):
            read_model("ifc", changed, frame=FRAME)

    unit.ObjectType = "another"
    check()
    unit.ObjectType = BOX.reference
    solid.SweptArea.XDim = 0.89
    check()
    solid.SweptArea.XDim = BOX.size_m[0]
    solid.Position.Location.Coordinates = (0.02, 0.0, -0.22)
    check()
    unit.Representation = None
    check()


@pytest.mark.parametrize("change", ("move", "resize", "omit", "repeat", "reverse"))
def test_dxf_requires_exact_outline_and_depth(job, change):
    ezdxf = pytest.importorskip("ezdxf")
    path = saved(job, "dxf")
    doc = ezdxf.readfile(path)
    layout = doc.modelspace()
    body = layout.query('LWPOLYLINE[layer=="M-ENVELOPE"]')[0]
    if change == "move":
        body.translate(50, 0, 0)
    elif change == "resize":
        body.dxf.thickness += 1
    elif change == "omit":
        layout.delete_entity(body)
    elif change == "repeat":
        layout.add_entity(body.copy())
    else:
        body.set_points(list(reversed(body.get_points())))
    edited = job / "edited.dxf"
    doc.saveas(edited)
    with pytest.raises(ValueError):
        read_model("dxf", edited, frame=FRAME)


def test_rhino_rejects_a_translated_box(job):
    r = pytest.importorskip("rhino3dm")
    path = saved(job, "rhino")
    m = r.File3dm.Read(str(path))
    solid = next(p.Geometry for p in m.Objects if isinstance(p.Geometry, r.Extrusion))
    assert solid.Translate(r.Vector3d(0, 0, 0.001))
    edited = job / "edited.3dm"
    assert m.Write(str(edited), 8)
    with pytest.raises(ValueError, match="envelope"):
        read_model("rhino", edited, frame=FRAME)
