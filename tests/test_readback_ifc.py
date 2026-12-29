"""Save, reopen and independently inspect native IFC products and connection evidence."""

import math

import pytest
from bsa.model_adapters import read_model
from bsa.model_adapters.ifc import write
from bsa.observed_air import review
from bsa.readback import from_document, read
from bsa.readback.codec import load_json
from bsa.readback.quality import inventory

from bsa import model_exchange, workspace

ifc = pytest.importorskip("ifcopenshell")
EXAMPLE = workspace.ROOT / "examples/model-readback"
MODEL = EXAMPLE / "model.json"
BRIEF = EXAMPLE / "duties.json"
FRAME = "office-local"


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    return tmp_path


def saved(project, data=None):
    path = project / "saved.ifc"
    write(from_document(data) if data else read(MODEL), path, host=None)
    return path


def observation(path):
    return read_model("ifc", path, frame=FRAME)


def test_replay_native_ifc4_and_express(project):
    import ifcopenshell.geom
    import ifcopenshell.util.shape as shape
    import ifcopenshell.validate as checks

    root = project / "run"
    args = dict(adapter="exchange", target="ifc", frame=FRAME, brief=BRIEF)
    result = model_exchange.run(MODEL, root, **args)
    assert result["conversion"]["status"] == "preserved"
    assert model_exchange.verify(MODEL, root, **args)["conversion"]["air"] == "pass"
    path = root / "model.ifc"
    data = observation(path)
    assert data.evidence["swept_envelopes_checked"] == 3
    assert data.native["trunk"]["ports"].keys() == {"in", "out"}
    model = ifc.open(path)
    assert model.schema == "IFC4"
    log = checks.json_logger()
    checks.validate(model, log, express_rules=True)
    assert not log.statements
    assert len(model.by_type("IfcRelConnectsPorts")) == 6
    assert len(model.by_type("IfcRelNests")) == 7
    settings = ifcopenshell.geom.settings()
    room = ifcopenshell.geom.create_shape(settings, model.by_type("IfcSpace")[0])
    assert shape.get_volume(room.geometry) == pytest.approx(144)
    duct = ifcopenshell.geom.create_shape(settings, model.by_guid(data.native["trunk"]["global_id"]))
    assert shape.get_volume(duct.geometry) == pytest.approx(math.pi * 0.15**2 * 2.8, rel=0.01)
    next_run = project / "json"
    result = model_exchange.run(path, next_run, adapter="ifc", target="exchange", frame=FRAME, brief=BRIEF)
    assert result["conversion"]["air"] == "pass"


def test_altered_placement_and_flow_do_not_pass(project):
    path = saved(project)
    obs = observation(path)
    model = ifc.open(path)
    p = model.by_guid(obs.native["terminal-south"]["ports"]["neck"])
    p.ObjectPlacement.RelativePlacement.Location.Coordinates = (0.01, 0.0, 0.0)
    model.write(str(path))
    result = review(observation(path).model, load_json(BRIEF))
    assert result["status"] == "fail"
    prop = next(x for x in model.by_type("IfcPropertySingleValue") if x.Name == "VolumetricFlowRate")
    prop.NominalValue = model.createIfcVolumetricFlowRateMeasure(0.432)
    model.write(str(path))
    with pytest.raises(ValueError, match="conflicts"):
        observation(path)


@pytest.mark.parametrize("edit", ["section", "axis", "body", "connection", "owner", "frame", "identity"])
def test_reject_conflicting_native_fields(project, edit):
    path = saved(project)
    model = ifc.open(path)
    if edit == "section":
        model.by_type("IfcCircleProfileDef")[0].Radius = 0.01
    if edit == "axis":
        segment = model.by_type("IfcDuctSegment")[0]
        line = next(r for r in segment.Representation.Representations if r.RepresentationIdentifier == "Axis")
        line.Items[0].Points[0].Coordinates = (1.0, 0.0, 0.0)
    if edit == "body":
        model.by_type("IfcExtrudedAreaSolid")[0].Depth = 11.0
    if edit == "connection":
        link = model.by_type("IfcRelConnectsPorts")[0]
        model.createIfcRelConnectsPorts(
            ifc.guid.new(), None, None, None, link.RelatingPort, link.RelatedPort, None
        )
    if edit == "owner":
        model.remove(model.by_type("IfcRelNests")[0])
    if edit == "frame":
        prop = next(p for p in model.by_type("IfcPropertySingleValue") if p.Name == "Frame")
        prop.NominalValue = model.createIfcText("elsewhere")
    if edit == "identity":
        model.by_type("IfcDistributionPort")[0].Name = "renamed"
    model.write(str(path))
    with pytest.raises(ValueError):
        observation(path)


def test_rectangular_body_and_void_preserved(project):
    import ifcopenshell.geom
    from ifcopenshell.util.shape import get_volume

    data = load_json(MODEL)
    for element in data["elements"]:
        for p in element["ports"]:
            p.update(shape="rectangular", size_m=[0.3, 0.2], width_axis=[0, 0, 1])
    space = data["spaces"][0]
    space["loops_m"].append([[1, 1, 0], [1, 2, 0], [2, 2, 0], [2, 1, 0]])
    space["area_m2"] = 47
    path = saved(project, data)
    obs = observation(path)
    assert len(obs.model.spaces[0].loops_m) == 2
    assert obs.evidence["swept_envelopes_checked"] == 3
    model = ifc.open(path)
    assert len(model.by_type("IfcRectangleProfileDef")) == 3
    shape = ifcopenshell.geom.create_shape(ifcopenshell.geom.settings(), model.by_type("IfcSpace")[0])
    assert get_volume(shape.geometry) == pytest.approx(141)
    assert review(obs.model, load_json(BRIEF))["status"] == "pass"


def test_avoid_inventing_connections_and_solids(project):
    data = load_json(MODEL)
    data["elements"][0]["ports"][0].update(peers=[], connected=False)
    with pytest.raises(ValueError, match="reciprocal"):
        saved(project, data)
    data = load_json(MODEL)
    data["elements"][1]["ports"][0]["size_m"] = [0.25]
    report = observation(saved(project, data))
    assert report.evidence["swept_envelopes_checked"] == 2
    assert review(report.model, load_json(BRIEF))["status"] == "fail"


@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4"])
def test_other_app_millimetres_and_missing_flow(project, schema):
    from ifcopenshell.guid import new

    model = ifc.file(schema=schema)
    org = model.create_entity("IfcOrganization", Name="Example")
    user = model.createIfcPersonAndOrganization(
        model.create_entity("IfcPerson", FamilyName="Example"), org, None
    )
    app = model.createIfcApplication(org, "1", "Fixture", "IFC")
    history = model.create_entity(
        "IfcOwnerHistory", OwningUser=user, OwningApplication=app, ChangeAction="ADDED", CreationDate=1
    )
    identity = model.create_entity(
        "IfcAxis2Placement3D", Location=model.createIfcCartesianPoint((0.0, 0.0, 0.0))
    )
    context = model.createIfcGeometricRepresentationContext(None, "Model", 3, 1e-5, identity, None)
    mm = model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Name="METRE", Prefix="MILLI")
    model.create_entity(
        "IfcProject",
        GlobalId=new(),
        OwnerHistory=history,
        Name="test",
        RepresentationContexts=[context],
        UnitsInContext=model.createIfcUnitAssignment([mm]),
    )
    device = model.create_entity("IfcFlowSegment", GlobalId=new(), OwnerHistory=history, Tag="app")
    pos = model.create_entity(
        "IfcAxis2Placement3D", Location=model.createIfcCartesianPoint((1230.0, 0.0, -450.0))
    )
    place = model.create_entity("IfcLocalPlacement", RelativePlacement=pos)
    port = model.create_entity(
        "IfcDistributionPort",
        GlobalId=new(),
        OwnerHistory=history,
        ObjectPlacement=place,
        FlowDirection="SOURCE",
    )
    if schema == "IFC4":
        model.createIfcRelNests(new(), None, None, None, device, [port])
    else:
        model.createIfcRelConnectsPortToElement(new(), history, None, None, port, device)
    path = project / "mm.ifc"
    model.write(str(path))
    result = observation(path)
    p = result.model.elements[0].ports[0]
    assert p.id == port.GlobalId and p.origin_m == pytest.approx((1.23, 0, -0.45))
    assert p.flow_l_s is None and p.normal is None and p.service is None and p.direction == "out"
    assert inventory(result.model)["open_ports"] == [(device.GlobalId, port.GlobalId)]


def test_external_faceted_closed_space(project):
    pytest.importorskip("manifold3d")
    pytest.importorskip("shapely")
    result = observation(workspace.ROOT / "docs/evidence/circular-network/selected.ifc")
    s = result.model.spaces[0]
    assert s.height_m > 0 and len(s.loops_m) == 1
    assert result.native[s.uid]["faceted_prism"]["volume_m3"] > 0
    assert not result.evidence["exchange_profile"]
    assert inventory(result.model)["reciprocal_pairs"] == 2


def test_bidirectional_relationships_count_once(project):
    result = observation(workspace.ROOT / "docs/evidence/water-ifc/run/water/model.ifc")
    assert result.evidence["paired_reverse_links"] > 0
    counts = inventory(result.model)
    assert (
        counts["reciprocal_pairs"] + result.evidence["paired_reverse_links"]
        == result.evidence["counts"]["relationships"]
    )
    assert not counts["invalid_references"]
