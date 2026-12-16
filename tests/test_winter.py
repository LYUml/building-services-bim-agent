"""Pinned chart points, room limits, revision reasons and readback qualification."""

from copy import deepcopy
import math

import pytest

from bsa.roomair import design, capacity
from bsa.split_system import rating, winter


def brief():
    return dict(
        split={"low_tap_reach": True},
        references={"units_sha256": rating.UK, "units": "UK"},
        loads=dict(margin=1.1, heat_c=23, cold_c=-7),
        devices=[
            ["FDXM25F9", "RXM25R9", 2350, 1810, 3200, 145],
            ["FDXM35F9", "RXM35R9", 3320, 2260, 4000, 145],
            ["FDXM50F9", "RXM50R", 4890, 3330, 5800, 263],
            ["FDXM60F9", "RXM60R", 5860, 4110, 7000, 267],
        ],
    )


def load(w):
    return dict(heating_w=w, cooling_w=2613, sensible_w=1800, latent_w=813)


@pytest.mark.parametrize(
    "chart,low,mid,reference",
    [
        ("4D133740", 1300, 1820, 3200),
        ("4D133725", 1630, 2275, 4000),
        ("3D110080C", 2360, 3302, 5800),
        ("3D110081C", 2970, 4151, 7000),
    ],
)
def test_net_chart_axes(chart, low, mid, reference):
    assert winter.net(chart, 25, -15) == low
    assert winter.net(chart, 23, -7) == mid
    assert winter.net(chart, 20, 6) == reference
    for db in winter.INDOOR_DB:
        values = [winter.net(chart, db, t) for t in winter.OUTDOOR_WB]
        assert all(x < y for x, y in zip(values, values[1:]))
    for db, wb in ((19.99, -7), (25.1, -7), (23, -15.1), (20, 6.01)):
        assert winter.net(chart, db, wb) is None


def test_reselect_with_margin_and_keep_annual_nominals():
    b = brief()
    prior = deepcopy(b)
    duty = load(2397)
    assert capacity.select(capacity.targets(duty, 1.1), b["devices"])[0] == "FDXM35F9"
    assert design.choose(duty, b) == b["devices"][2]
    assert b == prior
    q = capacity.diagnose(duty, b)
    previous = q["alternatives"][1]
    assert previous["minimum_identical_pairs"] == 2
    assert previous["shortfall_w"] == pytest.approx({"heating_w": 361.7})
    assert previous["winter_basis"] == "saturation_bound"
    assert previous["nominal_heating_w"] == 4000
    assert q["minimum_pairs"] == 1
    assert "361.7 W" in winter.shortfall(
        b, {}, dict(indoor="FDXM35F9", outdoor="RXM35R9"), duty
    )
    b["devices"] = b["devices"][:2]
    with pytest.raises(ValueError, match="No paired unit"):
        design.choose(duty, b)
    assert capacity.diagnose(duty, b)["minimum_pairs"] == 2


def test_operating_point_parent_selection_and_explicit_wet_bulb():
    b = brief()
    b["loads"]["margin"] = 1
    circuit = dict(key="Z009", zone_key="Z003")
    assert design.choose(load(2275), b, circuit) == b["devices"][1]
    assert (
        design.choose(load(math.nextafter(2275, math.inf)), b, circuit)
        == b["devices"][2]
    )
    assert (
        design.choose(load(2270), dict(b, _preheat={"Z003": 23.9}), circuit)
        == b["devices"][2]
    )
    assert (
        design.choose(load(2270), dict(b, _room_heat_c={"Z003": 24}), circuit)
        == b["devices"][2]
    )
    assert (
        design.choose(load(2270), dict(b, _room_heat_c={"Z009": 24}), circuit)
        == b["devices"][1]
    )
    b["split"]["winter_duty"] = dict(source="Study", basis="assumption", wet_bulb_c=-9)
    assert design.choose(load(2200), b, circuit) == b["devices"][2]


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        {"source": ""},
        {"source": 1},
        {"basis": "measured"},
        {"wet_bulb_c": -6.9},
        {"wet_bulb_c": float("nan")},
        {"wet_bulb_c": True},
        {"net_w": 4000},
    ],
)
def test_require_coincident_input(bad):
    b = brief()
    b["split"]["winter_duty"] = (
        bad
        if not bad
        else dict(dict(basis="project", source="Weather table", wet_bulb_c=-8), **bad)
    )
    with pytest.raises(ValueError, match="wet bulb"):
        winter.validate(b)


@pytest.mark.parametrize("index", range(6))
def test_validate_foreign_duty_or_mixed_products(index):
    b = brief()
    b["devices"][1][index] = "OTHER" if index < 2 else b["devices"][1][index] + 1
    with pytest.raises(ValueError, match="cited winter"):
        design.choose(load(2397), b)


def actual():
    b = brief()
    t = dict(
        **load(2397),
        key="Z009",
        zone_key="Z003",
        indoor="FDXM50F9",
        outdoor="RXM50R",
        q_lps=263,
    )
    service = dict(
        rooms=dict(
            Z009=dict(
                outdoor="RXM50R",
                zone_key="Z003",
                refrigerant=dict(liquid_m=3.1, gas_m=3.2, lift_m=-0.4),
            )
        )
    )
    return [t], service, b


def test_readback_rejection_report_and_changed_decisions():
    rows, s, b = actual()
    study = winter.study(rows, s, b)
    q = study["circuits"]["Z009"]
    assert q["net_w"] == 3302
    assert q["headroom_w"] == pytest.approx(665.3)
    assert q["lift_m"] == -0.4
    assert q["status"] == "review" and not study["installation_verified"]
    assert study["outdoor_wb_c"] is None
    assert q["rejected"][0]["chart"] == "4D133725"
    assert q["rejected"][0]["deficit_w"] == pytest.approx(361.7)
    assert q["chart"] == "3D110080C" and len(study["sources"]) == 2
    lines = []
    winter.pages(
        study,
        lambda *a: lines.extend(a),
        lambda y, x, t, *a: lines.extend(t),
        lambda x, y, t, *a: lines.append(t),
        None,
        None,
    )
    body = "\n".join(lines)
    winter.verify_report(body, study)
    for word in ("3D110080C", "3302.0", "3.20", "361.7", "Review only", "unknown"):
        with pytest.raises(ValueError, match="Winter duty"):
            winter.verify_report(body.replace(word, "edited"), study)
    for edit in (dict(indoor="FDXM35F9"), dict(q_lps=145), dict(zone_key="Z004")):
        with pytest.raises(ValueError):
            winter.study([dict(rows[0], **edit)], s, b)
    with pytest.raises(ValueError):
        winter.study(rows + rows, s, b)


def test_outside_chart_and_uncited_products_remain_pending():
    rows, s, b = actual()
    rows[0].update(indoor="FDXM35F9", outdoor="RXM35R9", q_lps=145)
    s["rooms"]["Z009"]["outdoor"] = "RXM35R9"
    b["loads"]["cold_c"] = -16
    study = winter.study(rows, s, b)
    q = study["circuits"]["Z009"]
    assert q["net_w"] is None and "Outside" in q["reason"]
    b["loads"]["cold_c"] = -7
    b["references"]["units_sha256"] = "unverified"
    q = winter.study(rows, s, b)["circuits"]["Z009"]
    assert "No pinned pair" in q["reason"] and q["limit_w"] is None
    assert "headroom_w" not in q and q["status"] == "review"
