"""Protect the complete ordered path across native storeys and rotated faces."""

from copy import deepcopy

import pytest

from bsa import air_supply_route as route
from test_air_floor_duties import branch

UP = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
DOWN = [[1, 0, 0], [0, -1, 0], [0, 0, -1]]
TURNED = [[0, 1, 0], [1, 0, 0], [0, 0, -1]]


def full():
    order, old, new = branch()
    order["supply_path"] = dict(equipment=dict(uid="11", port=0), passages=[])
    for frame, peak in ((old, 55), (new, 65)):
        rows = frame["elements"]
        rows[6]["part_type"] = "Pants"
        back = deepcopy(rows[8]["ports"][1])
        back.update(id=0, direction="Out", peers=[[8, 1]])
        rows.append(
            dict(
                id=11,
                uid="11",
                category="OST_MechanicalEquipment",
                ports=[back],
                flow_l_s=None,
            )
        )
        for e in rows:
            e["type_id"] = 200
            for p in e["ports"]:
                inbound = p["direction"] == "In"
                if e["id"] == 6:
                    duty = {0: peak - 15, 1: 15, 2: peak}[p["id"]]
                elif e["id"] in (7, 10):
                    duty = 15
                elif e["id"] in (8, 11):
                    duty = peak
                else:
                    duty = peak - 15
                p.update(
                    connected=True,
                    flow_l_s=duty,
                    axes=deepcopy(DOWN if inbound else UP),
                )
        rows[8]["ports"][1].update(shape="Rectangular", size_mm=[350, 200], axes=TURNED)
        back.update(shape="Rectangular", size_mm=[200, 350])
    return order, old, new


def compare(order, old, new):
    return route.compare(order, old, new, list(range(5)), 50)


def test_branch_and_equipment_do_not_have_equal_duties():
    order, old, new = full()
    check = compare(order, old, new)
    s = check["summary"]
    assert s["before_l_s"] == 55 and s["after_l_s"] == 65
    assert s["ducts"] == 4 and s["junctions"] == 1 and s["connections"] == 8
    assert s["interchanged_axes"] == 1
    assert check["system"] is None


@pytest.mark.parametrize("defect", ("id", "uid", "port"))
def test_duplicate_native_identity_off_the_supply_path_is_rejected(defect):
    order, old, new = full()
    extra = dict(id=99, uid="99", ports=[dict(id=0)])
    if defect == "port":
        extra["ports"].append(dict(id=0))
    else:
        extra[defect] = new["elements"][0][defect]
    new["elements"].append(extra)
    with pytest.raises(ValueError, match="Duplicate native identity"):
        compare(order, old, new)


@pytest.mark.parametrize(
    "fields",
    [
        {"size_mm": [350, 200]},
        {"axes": DOWN},
        {"axes": [[0, 1, 0], [-1, 0, 0], [0, 0, 1]]},
        {"axes": [[0, 1, 0], [0, 1, 0], [0, 0, 1]]},
        {"axes": []},
        {"shape": "Oval"},
        {"xyz_mm": [1100, 0, 1111]},
        {"connected": False},
        {"direction": "In"},
        {"system_type": "ExhaustAir"},
        {"peers": []},
        {"flow_l_s": 64},
        {"flow_l_s": 0},
    ],
)
def test_source_peer_cannot_pass_by_sorted_size_or_positive_duty(fields):
    o, a, b = full()
    b["elements"][-1]["ports"][0].update(fields)
    with pytest.raises(ValueError):
        compare(o, a, b)


@pytest.mark.parametrize(
    "defect",
    [
        "wrong_device",
        "missing_link",
        "bypass",
        "wrong_port",
        "blocked",
        "unknown_accessory",
        "lost_declaration",
        "stale_parameter",
        "wrong_type",
    ],
)
def test_no_implicit_flow_through_equipment_or_wrong_ports(defect):
    o, a, b = full()
    x = b["elements"]
    if defect == "wrong_device":
        o["supply_path"]["equipment"]["uid"] = "6"
    elif defect == "wrong_port":
        o["supply_path"]["equipment"]["port"] = 1
    elif defect == "missing_link":
        x[5]["ports"][0]["peers"] = []
    elif defect == "bypass":
        x[6]["ports"][1]["flow_l_s"] = 18
        x[7]["ports"][0]["flow_l_s"] = 18
    elif defect == "blocked":
        x[1]["ports"][1]["flow_l_s"] = 0
    elif defect == "unknown_accessory":
        x[5]["category"] = "OST_DuctAccessory"
    elif defect == "lost_declaration":
        o["supply_path"]["passages"] = [dict(uid="another", inlet=3, outlet=4)]
    elif defect == "stale_parameter":
        x[8]["flow_l_s"] = 55
    else:
        x[8]["type_id"] += 1
    with pytest.raises(ValueError):
        compare(o, a, b)


def test_redistribution_rejected_even_if_every_new_junction_balances():
    o, a, b = full()
    x = b["elements"]
    x[7]["ports"][0]["flow_l_s"] = 17
    x[6]["ports"][1]["flow_l_s"] = 17
    x[6]["ports"][2]["flow_l_s"] = 67
    for k in (8, -1):
        for p in x[k]["ports"]:
            p["flow_l_s"] = 67
    x[8]["flow_l_s"] = 67
    with pytest.raises(ValueError, match="redistribution"):
        compare(o, a, b)


def test_zero_on_observed_source_branch_can_be_repaired_but_not_reissued():
    o, a, b = full()
    for e in a["elements"]:
        k = e["id"]
        for p in e["ports"]:
            if k not in (7, 10) and (k != 6 or p["id"] != 1):
                p["flow_l_s"] -= 40
        if k in (0, 1, 3, 5, 8):
            e["flow_l_s"] -= 40
    assert compare(o, a, b)["summary"]["before_l_s"] == 15
    with pytest.raises(ValueError, match="Invalid flow"):
        compare(o, a, a)


def test_sheet_notes_update_both_ends_and_keep_their_native_identity():
    from bsa.air_floor_notes import section, capture
    from test_air_floor_duties import audit

    o, a, b = branch(0)
    record = audit(o, a, b)
    work = dict(groups=[dict(sheet="Duties")])
    assert "boundary" in section(work, o, record)["lines"]
    record["upstream"] = compare(*full())
    record["upstream"]["system"] = dict(
        well_connected=True, multiple_networks=False, critical_pa=254.32
    )
    block = work["duty_block"] = section(work, o, record)
    assert "40.00 to 50.00 L/s" in block["lines"]["terminal"]["text"]
    assert "55.00 to 65.00 L/s" in block["lines"]["source"]["text"]
    assert "254.32 Pa" in block["lines"]["pressure"]["text"]
    assert block["lines"]["zeros"]["text"].endswith("1 duct    /    1 terminal")
    rows = [dict(uid=k, text=r["text"]) for k, r in block["lines"].items()]
    sheets = [dict(number="Duties", duty_notes=rows)]
    prior = deepcopy(capture(sheets, work, {}))
    rows[0]["uid"] = "replaced"
    with pytest.raises(ValueError, match="Replaced"):
        capture(sheets, work, prior)
    rows.pop(0)
    with pytest.raises(ValueError):
        capture(sheets, work, {})
