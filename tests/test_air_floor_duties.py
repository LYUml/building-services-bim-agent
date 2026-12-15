"""Read native duties on both sides of the declared supply handoff."""

from copy import deepcopy

import pytest

from bsa import air_floor_duties as flow
from test_air_floor_change import project


def branch(side=15):
    order, source = project()
    order["handoff"]["inlet"] = 1
    rows = source["elements"]
    for e in rows:
        for p in e["ports"]:
            p["direction"] = "In" if e["id"] == 0 or p["id"] == 1 else "Out"

    def port(key, way, x, other, end):
        return dict(
            id=key,
            system_type="SupplyAir",
            direction=way,
            xyz_mm=[x, 0, 1100],
            shape="Round",
            size_mm=[125],
            peers=[[other, end]],
        )

    def duct(k, q, *ports):
        rows.append(
            dict(
                id=k,
                uid=str(k),
                category="OST_DuctCurves",
                flow_l_s=q,
                ports=list(ports),
            )
        )

    rows[4]["ports"].append(port(1, "In", 750, 5, 0))
    duct(5, 40, port(0, "Out", 750, 4, 1), port(1, "In", 800, 6, 0))
    rows.append(
        dict(
            id=6,
            uid="6",
            category="OST_DuctFitting",
            part_type="Tee",
            flow_l_s=None,
            ports=[
                port(0, "Out", 800, 5, 1),
                port(1, "Out", 900, 7, 0),
                port(2, "In", 1000, 8, 0),
            ],
        )
    )
    duct(7, side, port(0, "In", 900, 6, 1), port(1, "Out", 910, 10, 0))
    duct(8, 40 + side, port(0, "Out", 1000, 6, 2), port(1, "In", 1100, 11, 0))
    rows.append(
        dict(
            id=10,
            uid="10",
            category="OST_DuctTerminal",
            flow_l_s=side,
            ports=[port(0, "In", 910, 7, 1)],
        )
    )
    after = deepcopy(source)
    for k in (0, 1, 3, 5, 8):
        after["elements"][k]["flow_l_s"] += 10
    return order, source, after


def audit(*args):
    return flow.readback(*args, list(range(5)), revised=True)


def test_traces_across_declared_passage_to_storey_boundary():
    request, old, new = branch()
    flow.preflight(request, old, list(range(5)))
    result = audit(request, old, new)
    assert result["status"] == "pass" and not result["whole_system_accepted"]
    assert result["path"] == [0, 1, 2, 3, 4, 5, 6, 8]
    assert result["boundary"] == dict(
        member=8, port=1, peer=[11, 0], reason="outside_observation"
    )
    assert {r["member"]: r["expected_l_s"] for r in result["duties"]} == {
        0: 50,
        1: 50,
        3: 50,
        5: 50,
        8: 65,
    }
    assert result["junctions"][0]["residual_l_s"] == 0
    new["elements"].reverse()
    assert audit(request, old, new)["status"] == "pass"
    del request["handoff"]["inlet"]
    result = audit(request, old, new)
    assert result["boundary"]["reason"] == "handoff"
    assert result["status"] == "fail"


@pytest.mark.parametrize("missing", [0, None])
def test_existing_missing_or_zero_flow_remains_unverified(missing):
    order, before, after = branch(0)
    for sample in before, after:
        sample["elements"][7]["flow_l_s"] = missing
    result = audit(order, before, after)
    assert [e["member"] for e in result["unverified_existing"]] == [7, 10]
    assert result["status"] == "pass" and result["scheduled"] == 7
    s = flow.summary(result, "digest")
    assert s["checked_ducts"] == 4 and s["existing_unverified"] == 2
    assert s["existing_zero_terminals"] == 1 and s["existing_zero_ducts"] == (
        missing == 0
    )
    assert s["whole_system_accepted"] is False and s["junctions_pending"] == (
        missing is None
    )
    assert result["junctions"][0]["status"] == (
        "pending" if missing is None else "pass"
    )
    after["elements"][7]["flow_l_s"] = 5
    assert audit(order, before, after)["status"] == "fail"


@pytest.mark.parametrize(
    "member,duty", [(5, 0), (8, 55), (8, None), (7, 0), (7, 16), (9, 16), (0, 0)]
)
def test_no_unrelated_loss_or_stale_trunk(member, duty):
    order, a, b = branch()
    b["elements"][member]["flow_l_s"] = duty
    result = audit(order, a, b)
    assert result["status"] == "fail"
    assert b["elements"][member]["id"] in {r["member"] for r in result["failures"]}


def test_old_unbalanced_main_cannot_be_hidden_by_matching_flow_delta():
    order, a, b = branch()
    for sample in a, b:
        sample["elements"][8]["flow_l_s"] += 1.5
    result = audit(order, a, b)
    assert result["failures"] == [dict(member=6, reason="junction_balance")]


@pytest.mark.parametrize(
    "field,value",
    [
        ("direction", "In"),
        ("system_type", "ReturnAir"),
        ("xyz_mm", [700, 0, 1100]),
        ("peers", []),
        ("size_mm", [150]),
        ("peers", [[4, 1], [4, 1]]),
    ],
)
def test_physical_and_direction_evidence(field, value):
    order, a, b = branch()
    b["elements"][5]["ports"][0][field] = value
    with pytest.raises(ValueError):
        audit(order, a, b)


def test_ambiguous_inlets_and_duplicate_observations():
    order, a, b = branch()
    order["handoff"]["inlet"] = 0
    with pytest.raises(ValueError, match="handoff"):
        audit(order, a, b)
    order["handoff"]["inlet"] = 1
    b["elements"][6]["ports"][1]["direction"] = "In"
    with pytest.raises(ValueError, match="Ambiguous"):
        audit(order, a, b)
    b["elements"].append(deepcopy(b["elements"][0]))
    with pytest.raises(ValueError, match="Duplicate"):
        audit(order, a, b)
