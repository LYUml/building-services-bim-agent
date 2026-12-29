"""Nominal speeds come from one observed, connected section, never a design brief."""

import math

import pytest
from bsa.readback import from_document
from bsa.readback.codec import load_json

from bsa import inlet_sections, workspace


@pytest.fixture
def case():
    model = load_json(workspace.ROOT / "examples/model-readback/model.json")
    elements = {e["uid"]: e for e in model["elements"]}
    trunk = elements["trunk"]
    inlet = next(p for p in trunk["ports"] if p["id"] == "in")
    return model, trunk, inlet, elements["unit"]["ports"][0]


def _calculate(case):
    return inlet_sections.calculate(from_document(case[0]))


def test_inlet_velocity_in_si_and_no_design_flow_substitution(case):
    model, trunk, inlet, peer = case
    trunk.update(flow_l_s=1000)
    inlet.update(assigned_l_s=102)
    result = _calculate(case)
    assert result["computed"] == 3 and result["withheld"] == {} and not result["design_accepted"]
    row = result["rows"][0]
    assert row["uid"] == "trunk" and row["peer"] == ("unit", "out")
    assert row["flow_l_s"] == 100 and row["velocity_m_s"] == pytest.approx(0.1 / (math.pi * 0.15**2))
    inlet.update(shape="rectangular", size_m=[0.4, 0.2])
    peer.update(shape="rectangular", size_m=[0.4, 0.2])
    row = _calculate(case)["rows"][0]
    assert row["area_m2"] == pytest.approx(0.08)
    assert row["velocity_m_s"] == pytest.approx(1.25)
    inlet.update(flow_l_s=0)
    row = _calculate(case)["rows"][0]
    assert row["velocity_m_s"] == 0 and row["peer_flow_l_s"] == 100


def test_interior_station_never_overrides_endpoint(case):
    model, trunk, inlet, peer = case
    side = dict(inlet, id="tap", origin_m=[2, 3, 2.6], flow_l_s=400, connected=False, peers=[])
    trunk["ports"].insert(0, side)
    trunk["axis_m"].reverse()
    row = _calculate(case)["rows"][0]
    assert row["port_count"] == 3 and row["flow_l_s"] == 100 and row["port"] == "in"
    side["origin_m"] = inlet["origin_m"]
    assert _calculate(case)["withheld"] == {"endpoints": 1}


@pytest.mark.parametrize(
    "owner,change,reason",
    [
        (2, {"shape": "oval", "size_m": [0.3, 0.2]}, "section"),
        (2, {"size_m": [1e300]}, "section"),
        (2, {"size_m": [1e-300]}, "section"),
        (2, {"flow_l_s": None}, "flow"),
        (2, {"flow_l_s": -18}, "flow"),
        (2, {"direction": "both"}, "direction"),
        (2, {"peers": [], "connected": False}, "connection"),
        (3, {"peers": [], "connected": False}, "connection"),
        (3, {"direction": None}, "direction"),
        (3, {"normal": None}, "joint"),
        (3, {"service": "exhaust_air"}, "service"),
        (3, {"origin_m": [1, 3.002, 2.6]}, "joint"),
        (3, {"size_m": [0.2]}, "joint"),
    ],
)
def test_missing_or_conflicting_inlet_is_withheld(case, owner, change, reason):
    before = _calculate(case)
    case[owner].update(change)
    result = _calculate(case)
    assert result["computed"] == 2 and result["withheld"] == {reason: 1}
    assert result["rows"][0]["velocity_m_s"] is None
    changes = {"status": "preserved"}
    inlet_sections.compare(before, result, changes)
    assert changes == dict(status="changed", same_inlet_sections=False)


def test_changed_inlet_conclusion_affects_conversion_status(case):
    before = _calculate(case)
    changes = dict(status="preserved")
    inlet_sections.compare(before, _calculate(case), changes)
    assert changes == dict(status="preserved", same_inlet_sections=True)
    case[2]["flow_l_s"] += 1
    inlet_sections.compare(before, _calculate(case), changes)
    assert changes["status"] == "changed"
    inlet_sections.compare(before, None, changes)
    assert not changes["same_inlet_sections"]
