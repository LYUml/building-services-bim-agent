"""Independent IFC aperture inventory and negative geometric controls."""

from types import SimpleNamespace

import pytest

from bsa import work_area, workspace
from bsa.model_adapters.ifc.optical_scope import observe
from bsa.source_refs import file_hash
from bsa.system_design.room_selection import check, require_scope


SOURCE = workspace.ROOT / "examples/routing-site/office.ifc"


@pytest.fixture
def case():
    ifc = pytest.importorskip("ifcopenshell")
    pytest.importorskip("manifold3d")
    with work_area.scratch() as folder:
        yield SimpleNamespace(model=ifc.open(str(SOURCE)), guid=ifc.guid.new, path=folder / "optical.ifc")


def _bind(path, report):
    site = dict(model_sha256=file_hash(path))
    config = dict(binding=dict(spaces=[dict(guid=item["guid"]) for item in report["spaces"]]))
    require_scope(report, site, config)
    return site, config


def test_observed_prisms_are_not_evidence_of_physical_walls(case):
    before = file_hash(SOURCE)
    report = observe(SOURCE)
    site, config = _bind(SOURCE, report)
    assert report["source_sha256"] == file_hash(SOURCE) == before
    assert report["whole_file_signals"] == [] and len(report["spaces"]) == 3
    assert report["wall_count"] == 0 and not report["physical_opacity_verified"]
    assert {v["entity"] for v in report["spaces"]} == {"IfcSpace"}
    assert all(v["native_volume_m3"] > 0 and v["triangles"] for v in report["spaces"])
    assert {"optical_scope.py", "ifc_space_surfaces.py", "solid_clash.py"} <= report["methods"].keys()
    with pytest.raises(ValueError, match="Room lighting selection"):
        check(dict(method="fewest_fixtures", max_combinations=1, source="Missing boundary"), {}, site)
    with pytest.raises(ValueError, match="different IFC spaces"):
        require_scope(report, dict(model_sha256="other"), config)
    config["binding"]["spaces"].pop()
    with pytest.raises(ValueError, match="different IFC spaces"):
        require_scope(report, site, config)


@pytest.mark.parametrize("entity", [
    "IfcOpeningElement", "IfcOpeningStandardCase", "IfcWindow", "IfcDoor", "IfcVirtualElement",
    "IfcCurtainWall", "IfcPlate", "IfcWall", "IfcMaterial", "IfcSurfaceStyleShading",
    "IfcPropertySingleValue", "IfcWindowType", "IfcArbitraryProfileDefWithVoids",
    "IfcIndexedPolygonalFaceWithVoids", "IfcBooleanResult", "IfcBuildingElementProxy",
])
def test_native_records_can_contradict_a_simplified_light_box(case, entity):
    native = case.model
    if entity == "IfcMaterial":
        item = native.create_entity(entity, Name="Clear Glass")
    elif entity == "IfcSurfaceStyleShading":
        white = native.create_entity("IfcColourRgb", Red=1., Green=1., Blue=1.)
        item = native.create_entity(entity, SurfaceColour=white, Transparency=.65)
    elif entity == "IfcPropertySingleValue":
        item = native.create_entity(entity, Name="Visible Light Transmittance",
                                    NominalValue=native.create_entity("IfcReal", .5))
    elif entity == "IfcBooleanResult":
        block = native.by_type("IfcSpace")[0].Representation.Representations[0].Items[0]
        item = native.create_entity(entity, Operator="DIFFERENCE", FirstOperand=block, SecondOperand=block)
    elif entity == "IfcIndexedPolygonalFaceWithVoids":
        item = native.create_entity(entity, CoordIndex=[1, 2, 3, 4], InnerCoordIndices=[[5, 6, 7, 8]])
    elif entity == "IfcArbitraryProfileDefWithVoids":
        item = native.create_entity(entity, ProfileType="AREA")
    else:
        item = native.create_entity(entity, GlobalId=case.guid())
        if entity == "IfcPlate":
            item.PredefinedType = "CURTAIN_PANEL"
        if entity == "IfcWall":
            item.Name = "Glass partition"
        if entity == "IfcBuildingElementProxy":
            item.ObjectType = "DoubleGlazingPartition"
    native.write(str(case.path))
    report = observe(case.path)
    first = next(v for v in report["whole_file_signals"] if v["step"] == item.id())
    assert first["entity"] == entity and first["guid"] == getattr(item, "GlobalId", None)
    with pytest.raises(ValueError, match=entity):
        _bind(case.path, report)


@pytest.mark.parametrize("defect", ["open", "missing", "duplicate"])
def test_unknown_or_unsupported_space_geometry_blocks_composition(case, defect):
    space, another = case.model.by_type("IfcSpace")[:2]
    if defect == "open":
        shell = space.Representation.Representations[0].Items[0]
        shell.Faces = shell.Faces[:-1]
    elif defect == "missing":
        space.Representation = None
    else:
        space.GlobalId = another.GlobalId
    case.model.write(str(case.path))
    with pytest.raises(ValueError, match="closed IFC room geometry"):
        observe(case.path)
