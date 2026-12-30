"""Read actual IFC4 placed analysis geometry and edit it independently of the writer."""

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.validate
import pytest
from bsa.model_adapters import catalogue, read_model
from bsa.model_adapters.ifc import PRECISION, maps, properties
from bsa.readback.comparison import compare
from bsa.source_refs import file_hash
from test_result_grid import overcast, sample


@pytest.fixture(scope="module")
def workplane(tmp_path_factory):
    root = tmp_path_factory.mktemp("map")
    model, grid = overcast(sample(irregular=True))
    path = root / "office.ifc"
    maps.write(model, grid, path)
    return model, grid, path


def test_ifc4_shapes_units_styles_and_hole(workplane, monkeypatch):
    model, grid, path = workplane
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(path.parent))
    assert catalogue.formats()["formats"]["ifc"]["workplane"]
    original = file_hash(path)
    with pytest.raises(ValueError, match="new IFC"):
        maps.write(model, grid, path)
    observed = maps.reopen(model, grid, path)
    assert file_hash(path) == original == observed["evidence"]["model_sha256"]
    assert observed["evidence"]["geometry"]["area_m2"] == pytest.approx(45.91)
    assert observed["evidence"]["geometry"]["max_corner_error_m"] < 1e-12
    assert observed["evidence"]["tessellated_triangles"] >= 36
    assert len(observed["ids"]) == 16
    assert len(observed["grid"]["cells"][0]["loops_m"]) == 2
    assert observed["grid"]["cells"][0]["area_m2"] == pytest.approx(2.91)
    assert (
        compare(model, read_model("ifc", path, frame=model.frame).model, precision=PRECISION)["status"]
        == "preserved"
    )
    f = ifcopenshell.open(str(path))
    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(f, logger, express_rules=True)
    assert not logger.statements
    assert len(f.by_type("IfcAnnotation")) == 16 + len(model.glazing)
    assert not f.by_type("IfcBuildingElement")
    for sensor, guid in observed["ids"].items():
        item = f.by_guid(guid)
        assert item.Name == sensor and item.ObjectType == "BSA_SENSOR"
        assert item.ContainedInStructure[0].RelatingStructure.is_a("IfcSpace")
        attrs = properties.properties(item, "BSA_Reading")
        assert attrs["area_m2"].NominalValue.is_a() == "IfcAreaMeasure"
        assert attrs["x_m"].NominalValue.is_a() == "IfcLengthMeasure"
        assert attrs["units"].NominalValue.wrappedValue == "%"


@pytest.mark.parametrize(
    "mutation",
    [
        "moved",
        "hole",
        "paint",
        "tint",
        "unit",
        "owner",
        "sensor",
        "area",
        "reading",
        "identity",
        "approval",
        "metric",
        "missing",
    ],
)
def test_detect_actual_ifc_edits(mutation, workplane, monkeypatch):
    model, grid, path = workplane
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(path.parent))
    f = ifcopenshell.open(str(path))
    (group,) = f.by_type("IfcGroup")
    (relation,) = group.IsGroupedBy
    item = next(a for a in relation.RelatedObjects if a.Name == grid["cells"][0]["sensor"])
    attributes = properties.properties(item, "BSA_Reading")
    surface = item.Representation.Representations[0].Items[0]
    style = surface.StyledByItem[0].Styles[0].Styles[0]
    if mutation == "moved":
        item.ObjectPlacement.RelativePlacement.Location.Coordinates = (0.2, 0.6, 0.78)
    if mutation == "hole":
        # Remove one physical patch and leave all numeric properties unchanged.
        surface.Elements = surface.Elements[1:]
    if mutation == "paint":
        style.SurfaceColour.Red = 1.0
    if mutation == "tint":
        style.Transparency = 0.7
    if mutation == "unit":
        attributes["x_m"].Unit = next(u for u in f.by_type("IfcSIUnit") if u.Name == "METRE")
    if mutation == "owner":
        item.ContainedInStructure[0].RelatingStructure = f.by_type("IfcBuilding")[0]
    if mutation == "sensor":
        item.Name = "unknown"
    if mutation == "area":
        attributes["area_m2"].NominalValue.wrappedValue = 3.0
    if mutation == "reading":
        attributes["reading.illuminance_lux"].NominalValue.wrappedValue = 11.0
    if mutation == "identity":
        item.GlobalId = ifcopenshell.guid.new()
    if mutation == "approval":
        properties.properties(group, "BSA_Workplane")["design_accepted"].NominalValue.wrappedValue = True
    if mutation == "metric":
        attributes["metric"].NominalValue.wrappedValue = "direct-hours"
    if mutation == "missing":
        relation.RelatedObjects = relation.RelatedObjects[1:]
    damaged = path.with_name(mutation + ".ifc")
    f.write(str(damaged))
    with pytest.raises(ValueError):
        maps.reopen(model, grid, damaged)
