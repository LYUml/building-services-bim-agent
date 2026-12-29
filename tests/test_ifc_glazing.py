"""Actual IFC4 plane geometry, spatial containment and independent edits."""

import pytest
from bsa.model_adapters import Host, ifc, read_model
from bsa.readback.comparison import compare
from bsa.readback.glazing import locate

from bsa import readback, workspace

ios = pytest.importorskip("ifcopenshell")
DEMO = workspace.ROOT / "examples/model-readback/glazed-office.json"


@pytest.fixture
def example(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    path = tmp_path / "model.ifc"
    source = readback.read(DEMO)
    ifc.write(source, path, host=Host())
    return source, ios.open(path), path


def _reopen(path):
    return read_model("ifc", path, frame="office-local")


def test_ifc4_bounds_are_real_geometry(example):
    from ifcopenshell import geom, ifcopenshell_wrapper, validate
    from ifcopenshell.util.shape import get_area, get_vertices

    source, native, path = example
    log = validate.json_logger()
    validate.validate(native, log, express_rules=True)
    assert not log.statements, log.statements[:1]
    items = native.by_type("IfcAnnotation")
    assert len(items) == 2 and not native.by_type("IfcWindow")
    result = _reopen(path)
    assert result.evidence["measured_glazing_faces"] == 2
    assert compare(source, result.model, precision=ifc.PRECISION)["status"] == "preserved"
    settings = geom.settings()
    settings.set("dimensionality", ifcopenshell_wrapper.CURVES_SURFACES_AND_SOLIDS)
    settings.set("use-world-coords", True)
    for item in items:
        mesh = geom.create_shape(settings, item)
        assert get_area(mesh.geometry) == pytest.approx(1.92)
        expected = locate(source)["room-a"][item.Name]["polygon_m"]
        assert {tuple(p) for p in get_vertices(mesh.geometry).round(6)} == {
            tuple(round(v, 6) for v in p) for p in expected
        }
        (rel,) = item.ContainedInStructure
        assert rel.RelatingStructure.is_a("IfcSpace")
        assert item.ObjectPlacement.PlacementRelTo == rel.RelatingStructure.ObjectPlacement


def test_ifc_external_space_and_plane_transform(example):
    source, native, path = example
    (room,) = native.by_type("IfcSpace")
    for rel in list(native.by_type("IfcRelDefinesByProperties")):
        native.remove(rel)
    for obj in native.by_type("IfcAnnotation"):
        obj.ObjectType = "A-GLAZ"
    pane = next(o for o in native.by_type("IfcAnnotation") if o.Name == "W-East")
    patch = pane.Representation.Representations[0].Items[0].Elements[0]
    patch.BasisSurface.Position.Location.Coordinates = (0.125, 0.0, 0.0)
    native.write(str(path))
    obs = _reopen(path)
    assert not obs.evidence["exchange_profile"]
    assert {p.space_uid for p in obs.model.glazing} == {room.GlobalId}
    east = next(p for p in obs.model.glazing if p.uid == "W-East")
    assert east.sill_center_m == pytest.approx((8, 3.125, 1.1))


@pytest.mark.parametrize(
    "fault", ["name", "type", "missing", "spatial", "coordinate", "support", "edge", "tilt"]
)
def test_ifc_planes_must_match_identity_and_fit_one_room(example, fault):
    _, native, path = example
    first, other = native.by_type("IfcAnnotation")
    patch = first.Representation.Representations[0].Items[0].Elements[0]
    if fault == "name":
        first.Name = other.Name
    elif fault == "type":
        first.ObjectType = "Decoration"
    elif fault == "missing":
        native.remove(first)
    elif fault == "spatial":
        first.ContainedInStructure[0].RelatingStructure = native.by_type("IfcBuilding")[0]
    elif fault == "coordinate":
        first.ObjectPlacement.PlacementRelTo = native.by_type("IfcBuilding")[0].ObjectPlacement
    elif fault == "support":
        patch.BasisSurface.Position.Location.Coordinates = (0.0, 0.0, 0.02)
    elif fault == "edge":
        patch.OuterBoundary.Points = patch.OuterBoundary.Points[:-1]
    else:
        patch.OuterBoundary.Points[2].Coordinates = (1.3, 1.2)
    native.write(str(path))
    with pytest.raises(ValueError, match="IFC|vertical rectangle"):
        _reopen(path)
