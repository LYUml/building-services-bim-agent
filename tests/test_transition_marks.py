from copy import deepcopy

import pytest

from bsa.plant import transition_marks


def connection(face, peer, position, diameter, direction):
    result = []
    for own, other, sign in ((face, peer, direction), (peer, face, -direction)):
        result.append(
            dict(
                id=own[1],
                system="S1",
                system_id=4,
                classification="SupplyAir",
                system_type="Supply",
                system_type_id=99,
                domain="DomainHvac",
                connector_type="End",
                physically_connected=True,
                shape="Round",
                diameter_mm=diameter,
                origin_m=position,
                normal=[sign, 0, 0],
                references=[
                    dict(
                        owner_unique_id=other[0],
                        connector_id=other[1],
                        reciprocal_reference=True,
                        api_connected_to=True,
                        domain="DomainHvac",
                        connector_type="End",
                        origin_m=position,
                        separation_m=0.0,
                    )
                ],
            )
        )
    return result


@pytest.fixture
def model():
    a, branch = connection(("tr", 1), ("tee", 3), [3, 1, 2], 300, -1)
    b, start = connection(("tr", 2), ("duct", 0), [3.2, 1, 2], 250, 1)
    return dict(
        link_instances=[],
        elements=[
            dict(
                unique_id="tr",
                id=4,
                role="DuctFitting",
                native_class="FamilyInstance",
                part_type="Transition",
                pinned=False,
                grouped=False,
                mark=None,
                connectors=[a, b],
            ),
            dict(
                unique_id="tee",
                id=7,
                role="DuctFitting",
                mark="J-5",
                connectors=[branch],
            ),
            dict(
                unique_id="duct",
                id=9,
                role="DuctCurves",
                mark="B-03",
                connectors=[start],
            ),
        ],
    )


def test_parent_and_two_observed_neighbours(model):
    initial = deepcopy(model)
    result = transition_marks.inspect(model)
    assert not result["pending"]
    changes = result["proposals"]
    (entry,) = changes
    assert entry["mark"] == "J-5-T3"
    assert [r["mark"] for r in entry["peers"]] == ["J-5", "B-03"]
    assert [r["section_mm"] for r in entry["peers"]] == [[300], [250]]
    revised = transition_marks.expected(model, changes)
    assert model == initial
    revised = deepcopy(revised)
    revised["elements"][0]["connectors"].reverse()
    revised["elements"].reverse()
    transition_marks.verify(revised, changes)
    assert transition_marks.inspect(revised) == dict(proposals=[], pending=[])


def test_rectangular_and_two_ducts(model):
    fitting, parent, duct = model["elements"]
    parent["role"] = "DuctCurves"
    for e in (fitting, parent, duct):
        for p in e["connectors"]:
            p.update(
                shape="Rectangular",
                width_mm=p.pop("diameter_mm"),
                height_mm=200,
                width_axis=[0, 1, 0],
            )
    (row,) = transition_marks.inspect(model)["proposals"]
    assert row["mark"] == "B-03-T0"
    duct["connectors"][0]["width_axis"] = [0, 0, 1]
    assert not transition_marks.inspect(model)["proposals"]


@pytest.mark.parametrize(
    "problem",
    [
        "no type",
        "bend",
        "zero length",
        "unchanged",
        "system",
        "pinned",
        "grouped",
        "incomplete",
        "duplicate",
        "occupied",
        "reference",
        "wrong size",
        "axis",
        "other service",
        "links",
        "third",
    ],
)
def test_withhold_unproven_transition(model, problem):
    fitting, tee, duct = model["elements"]
    a, b = fitting["connectors"]
    peer = duct["connectors"][0]
    if problem == "no type":
        del fitting["part_type"]
    elif problem == "bend":
        fitting["part_type"] = "Elbow"
    elif problem == "zero length":
        b["origin_m"][0] = a["origin_m"][0]
    elif problem == "unchanged":
        b["diameter_mm"] = peer["diameter_mm"] = 300
    elif problem == "system":
        a["system_id"] = 9
    elif problem in ("pinned", "grouped"):
        fitting[problem] = True
    elif problem == "incomplete":
        peer["references"] = []
    elif problem == "duplicate":
        duct["mark"] = tee["mark"].lower()
    elif problem == "occupied":
        duct["mark"] = "j-5-T3"
    elif problem == "reference":
        a["references"][0]["api_connected_to"] = False
    elif problem == "wrong size":
        peer["diameter_mm"] = 160
    elif problem == "axis":
        peer["normal"] = [1, 0, 0]
    elif problem == "other service":
        peer["classification"] = "ExhaustAir"
    elif problem == "links":
        model["link_instances"] = ["external"]
    elif problem == "third":
        fitting["connectors"].append(dict(a, id=4))
    result = transition_marks.inspect(model)
    assert not result["proposals"]
    assert result["pending"][0]["uid"] == "tr"


@pytest.mark.parametrize(
    "fault", ["stale", "remark", "crossed", "duplicate", "geometry"]
)
def test_wrong_reopen_is_never_accepted(model, fault):
    proposals = transition_marks.inspect(model)["proposals"]
    copy = transition_marks.expected(model, proposals)
    fitting, tee, duct = copy["elements"]
    if fault == "stale":
        fitting["mark"] = None
    if fault == "remark":
        duct["mark"] = "OTHER"
    if fault == "crossed":
        tee["connectors"][0]["references"][0]["connector_id"] = 2
    if fault == "duplicate":
        tee["mark"] = fitting["mark"].lower()
    if fault == "geometry":
        fitting["connectors"][0]["origin_m"] = [4, 0, 1]
    with pytest.raises(ValueError):
        transition_marks.verify(copy, proposals)
