"""IFC scope selection must retain competing floors, ties and holds."""

from copy import deepcopy

import pytest
import shapely as sh

from bsa.split_system import room_scope, storey_choice


def model():
    rooms = {}
    floors = {}
    elements = []
    for i, (level, area, ident) in enumerate(
        [(-3, 200, "Z"), (0, 60, "W"), (3, 80, "C"), (6, 80, "A")]
    ):
        floor = f"F{i}"
        floors[floor] = dict(
            guid=ident,
            name="Repeated name",
            z_m=level,
            basis="ObjectPlacement",
            entrance=i == 1,
            building_guid="Building",
        )
        for j, (label, width) in enumerate([("OFFICE", area), ("Plant", 110)]):
            guid = f"space{i}{j}"
            poly = sh.box(j * 500, 0, j * 500 + width, 1)
            rooms[guid] = dict(
                floor=floor,
                storey="Repeated name",
                number="123",
                label=label,
                id=guid,
                section_m2=width,
            )
            elements.append(dict(guid=guid, wkt=poly.wkt, category="area"))
    cfg = dict(
        storey=dict(rule="largest_selected_area"),
        source="Programme",
        match="full",
        uses={"office": "Desk"},
        exclude={"Plant": "Outside this office task"},
    )
    brief = dict(ifc=dict(scope=cfg), kinds=dict(Desk={}))
    data = dict(
        ifc_sha256="abc",
        brief_sha256="xyz",
        building_guid="Building",
        storey_evidence=floors,
        rooms=rooms,
        elements=elements,
        pending=[],
    )
    return data, brief


def test_select_whole_storey_by_recomputed_area_and_level_then_identity():
    data, brief = model()
    offices, report = room_scope.classify(data, brief)
    assert not report["issues"]
    assert offices == {"space20": "Desk"}
    assert sorted(report["rooms"]) == ["space20", "space21"]
    study = report["selection"]
    assert study["chosen"] == "F2"
    assert study["floors"]["F0"]["area_m2"] is None
    assert study["floors"]["F1"]["area_m2"] == 60
    assert study["floors"]["F3"]["area_m2"] == 80
    data["storey_evidence"]["F3"]["z_m"] = 3
    assert room_scope.classify(data, brief)[0] == {"space30": "Desk"}
    body = " ".join(
        [
            storey_choice.TITLE,
            storey_choice.note(study),
            *[" ".join(r) for r in storey_choice.lines(study)],
        ]
    )
    storey_choice.verify(body, study)
    with pytest.raises(ValueError, match="selection"):
        storey_choice.verify(body.replace("80.000000", "79.000000", 1), study)


@pytest.mark.parametrize(
    "fault,expected",
    [
        ("absent", "entrance_review"),
        ("multiple", "entrance_review"),
        ("conflict", "entrance_review"),
        ("mixed", "storey_elevation_review"),
        ("elevation", "storey_elevation_review"),
        ("program", "storey_use"),
        ("parent", "storey_parent"),
        ("area", "storey_area"),
        ("section", "section_review"),
        ("overlap", "overlapping_rooms"),
        ("other", "no_storey_rooms"),
        ("missing", "unknown_room_storey"),
        ("empty", "missing_storeys"),
        ("identity", "ambiguous_storey_identity"),
        ("pending", "geometry_pending"),
    ],
)
def test_never_discard_an_unresolved_competitor(fault, expected):
    data, brief = model()
    levels = data["storey_evidence"]
    if fault == "absent":
        levels["F1"]["entrance"] = None
    if fault == "multiple":
        levels["F2"]["entrance"] = True
    if fault == "conflict":
        brief["ifc"]["scope"]["storey"]["entrance_guid"] = "C"
    if fault == "mixed":
        levels["F3"]["basis"] = "Elevation"
    if fault == "elevation":
        levels["F3"]["z_m"] = None
    if fault == "program":
        data["rooms"]["space31"]["label"] = "?"
    if fault == "parent":
        levels["F3"]["building_guid"] = "Other"
    if fault == "area":
        data["area_review"] = {"space30": {}}
    if fault == "section":
        data["rooms"]["space30"]["section_m2"] -= 1
    if fault == "overlap":
        data["rooms"]["copy"] = deepcopy(data["rooms"]["space30"])
        data["elements"].append(dict(data["elements"][-2], guid="copy"))
    if fault == "other":
        levels["F4"] = dict(levels["F3"], guid="T")
    if fault == "missing":
        data["rooms"]["space30"]["floor"] = "F4"
    if fault == "empty":
        levels.clear()
    if fault == "identity":
        levels["F3"]["guid"] = "C"
    if fault == "pending":
        data["pending"] = [dict(reason="unknown")]
    selected, report = room_scope.classify(data, brief)
    assert expected in [i["code"] for i in report["issues"]]
    assert not selected and report["selection"]["chosen"] is None


def test_explicit_access_guid_with_documented_project_authority():
    data, brief = model()
    for row in data["storey_evidence"].values():
        row["entrance"] = None
    policy = brief["ifc"]["scope"]["storey"]
    policy["entrance_guid"] = "A"
    offices, report = room_scope.classify(data, brief)
    assert offices == {"space30": "Desk"}
    assert report["selection"]["authority"] == "brief"
    policy["force"] = "F1"
    with pytest.raises(ValueError, match="rule"):
        room_scope.classify(data, brief)
