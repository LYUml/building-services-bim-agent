"""Auditable transfer and typed fixture decisions on synthetic rooms."""

from copy import deepcopy

import ifcopenshell
from ifcopenshell.guid import new
import pytest
import shapely as sh

from bsa.roomair import exhaust
from bsa.split_system import ifc_exhaust


def policy():
    return dict(
        basis="brief",
        source="Synthetic exercise",
        extract_labels=["toilet"],
        makeup_priority=["corridor", "vestibule"],
        protected_guids=[],
        per_fixture_lps=10,
        per_compartment_lps=8,
        max_free_height_m=0.15,
        transfer_ms=1.25,
    )


def fixture():
    def item(k, category, kind, x, y, w, h):
        return dict(
            id=k,
            guid=k,
            category=category,
            kind=kind,
            unit="",
            z=0,
            h=2.1 if category == "opening" else 2.8,
            p=sh.box(x, y, x + w, y + h),
        )

    rooms = [
        item("A", "area", "toilet", 0, 0, 2, 2),
        item("B", "area", "corridor", 0, 2.2, 2, 3),
        item("C", "area", "vestibule", 2.2, 0, 5, 2),
    ]
    doors = [
        item("ab", "opening", "DOOR", 0.5, 1.98, 1, 0.24),
        item("ac", "opening", "DOOR", 1.98, 0.5, 0.24, 1),
    ]
    scope = {
        "rooms": {
            v["guid"]: dict(
                status="excluded",
                evidence={"LongName": v["kind"]},
                number=v["guid"],
                id=v["id"],
                floor="level",
                section_m2=v["p"].area,
            )
            for v in rooms
        }
    }
    return rooms + doors, scope


def test_credit_and_selection():
    duty = exhaust.exhaust_duty([(2, 10), (1, 5)], 0.8)
    assert duty == {"extract_lps": 25, "transfer_lps": 20, "direct_lps": 5}
    with pytest.raises(ValueError):
        exhaust.exhaust_duty([(1, 10)], 1.01)
    with pytest.raises(ValueError):
        exhaust.exhaust_duty([], 1)
    candidates = [
        dict(guid=guid, section_m2=area, use=use)
        for guid, area, use in [
            ("a", 4, "first"),
            ("d", 6, "first"),
            ("b", 6, "first"),
            ("c", 10, "other"),
        ]
    ]
    assert exhaust.adjacent_source(candidates, ["first", "other"])["guid"] == "b"
    assert exhaust.adjacent_source(candidates, ["other", "first"])["guid"] == "c"
    assert exhaust.adjacent_source(candidates, ["missing"]) is None


def test_priority_requires_real_door_before_area():
    scene, scope = fixture()
    settings = policy()
    chosen = exhaust.design(scene, scope, {}, settings)
    pair = chosen["pairs"]["A"]
    assert pair["donor"] == "B"
    assert pair["quantity_basis"] == "one_compartment"
    assert pair["transfer"]["door"] == "ab"
    assert pair["transfer"]["required_free_cm2"] == 64
    assert (
        pair["transfer"]["approval_required"]
        and not pair["transfer"]["existing_free_area_credited"]
    )
    assert chosen["makeup_lps"] == {"B": 8}
    assert chosen["unused_sources"] == ["C"]
    assert (
        exhaust.design(scene, scope, {}, settings, barriers=["ab"])["pairs"]["A"][
            "donor"
        ]
        == "C"
    )
    other = deepcopy(settings)
    other["protected_guids"] = ["B"]
    assert exhaust.design(scene, scope, {}, other)["pairs"]["A"]["donor"] == "C"
    scope["rooms"]["C"]["evidence"] = {"LongName": "corridor"}
    assert exhaust.design(scene, scope, {}, settings)["pairs"]["A"]["donor"] == "C"


@pytest.mark.parametrize(
    "fault", ["sealed", "wrong_level", "undersized", "protected", "corner", "overlap"]
)
def test_no_implicit_transfer_credit(fault):
    scene, scope = fixture()
    rule = policy()
    scene.pop()
    if fault == "sealed":
        scene.pop()
    elif fault == "wrong_level":
        scene[-1]["z"] = 4
    elif fault == "undersized":
        rule["max_free_height_m"] = 0.005
    elif fault == "protected":
        rule["protected_guids"] = ["ab"]
    elif fault == "corner":
        scene[-1]["p"] = sh.box(1.85, 1.98, 2.85, 2.22)
    elif fault == "overlap":
        scene[1]["p"] = sh.box(0, 1.9, 2, 5.2)
    with pytest.raises(ValueError, match="direct makeup"):
        exhaust.design(scene, scope, {}, rule)


def test_two_compartments_debit_a_common_source():
    scene, scope = fixture()
    scene[2]["p"] = sh.box(0, 5.4, 2, 7.4)
    scene[4]["p"] = sh.box(0.5, 5.18, 1.5, 5.42)
    scope["rooms"]["C"].update(evidence={"LongName": "toilet"}, section_m2=4)
    fittings = {"A": [dict(guid="x", kind="TOILETPAN"), dict(guid="y", kind="URINAL")]}
    r = exhaust.design(scene, scope, fittings, policy())
    assert r["extract_lps"] == 28
    assert r["makeup_lps"] == {"B": 28}
    assert r["pairs"]["A"]["transfer"]["required_free_cm2"] == 160
    assert r["pairs"]["A"]["quantity_basis"] == "fixtures"
    scope["rooms"]["A"]["status"] = "selected"
    with pytest.raises(ValueError, match="scope"):
        exhaust.design(scene, scope, fittings, policy())


@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4"])
def test_fixture_type_and_containment(schema):
    f = ifcopenshell.file(schema=schema)
    level = f.create_entity("IfcBuildingStorey", GlobalId=new())
    room = f.create_entity("IfcSpace", GlobalId=new())
    f.create_entity(
        "IfcRelAggregates", GlobalId=new(), RelatingObject=level, RelatedObjects=[room]
    )

    def typed(kind):
        if schema == "IFC4":
            return f.create_entity(
                "IfcSanitaryTerminal", GlobalId=new(), PredefinedType=kind
            )
        fixture = f.create_entity("IfcFlowTerminal", GlobalId=new())
        family = f.create_entity(
            "IfcSanitaryTerminalType", GlobalId=new(), PredefinedType=kind
        )
        f.create_entity(
            "IfcRelDefinesByType",
            GlobalId=new(),
            RelatedObjects=[fixture],
            RelatingType=family,
        )
        return fixture

    objects = [typed(x) for x in ("TOILETPAN", "URINAL", "WASHHANDBASIN", "CISTERN")]
    group = f.create_entity(
        "IfcRelContainedInSpatialStructure",
        GlobalId=new(),
        RelatedElements=objects,
        RelatingStructure=room,
    )
    args = f, "F" + str(level.id()), [dict(category="area", guid=room.GlobalId)], 0
    mapped = ifc_exhaust.inventory(*args)
    assert set(t["guid"] for t in mapped[room.GlobalId]) == {
        o.GlobalId for o in objects[:2]
    }
    assert ifc_exhaust.inventory(f, "elsewhere", args[2], 0) == {}
    group.RelatingStructure = level
    with pytest.raises(ValueError, match="Missing WC space"):
        ifc_exhaust.inventory(*args)
    group.RelatingStructure = room
    group.RelatedElements = objects + [typed("NOTDEFINED")]
    with pytest.raises(ValueError, match="terminal function"):
        ifc_exhaust.inventory(*args)


@pytest.mark.parametrize("value", [None, {}, {"policy": {}, "default": 1}])
def test_invalid_survey_request(value):
    with pytest.raises(ValueError, match="separate exhaust policy"):
        ifc_exhaust.bind(None, {}, {}, value)


@pytest.mark.parametrize(
    "key", ["FireRating", "SmokeStop", "AcousticRating", "FireExit", "IsExternal"]
)
def test_do_not_assign_an_opening_to_a_protected_door(key):
    import ifcopenshell.api as api

    model = ifcopenshell.file(schema="IFC4")
    door = model.create_entity("IfcDoor", GlobalId=new())
    assert not ifc_exhaust.is_protected(door)
    props = api.run("pset.add_pset", model, product=door, name="Pset_DoorCommon")
    api.run(
        "pset.edit_pset",
        model,
        pset=props,
        properties={key: "Declared" if "Rating" in key else True},
    )
    assert ifc_exhaust.is_protected(door)


def test_fixture_body_and_rotated_space_must_agree():
    import ifcopenshell.api as api
    from ifcopenshell.geom import settings

    model = ifcopenshell.file(schema="IFC4")
    model.create_entity("IfcProject", GlobalId=new())
    api.run("unit.assign_unit", model)
    main = api.run("context.add_context", model, context_type="Model")
    body = api.run(
        "context.add_context",
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=main,
    )
    fixture = model.create_entity(
        "IfcSanitaryTerminal", GlobalId=new(), PredefinedType="URINAL"
    )
    rep = api.run(
        "geometry.add_wall_representation",
        model,
        context=body,
        length=0.8,
        thickness=0.4,
        height=0.6,
    )
    api.run(
        "geometry.assign_representation", model, product=fixture, representation=rep
    )
    room = model.create_entity("IfcSpace", GlobalId=new())
    spot = dict(p=sh.box(-0.5, 0, 0, 0.7), guid=room.GlobalId, z=0, h=2)
    opts = settings()
    opts.set("use-world-coords", True)
    assert ifc_exhaust.space_for(fixture, [spot], 90, opts) == (room.GlobalId, "body")
    model.create_entity(
        "IfcRelContainedInSpatialStructure",
        GlobalId=new(),
        RelatedElements=[fixture],
        RelatingStructure=room,
    )
    assert ifc_exhaust.space_for(fixture, [spot], 90, opts) == (
        room.GlobalId,
        "space_and_body",
    )
    for rows, angle in (
        ([spot], 0),
        ([spot, spot], 90),
        ([dict(spot, guid=new())], 90),
    ):
        with pytest.raises(ValueError, match="location and containment"):
            ifc_exhaust.space_for(fixture, rows, angle, opts)
