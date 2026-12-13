"""Controlled field-book regressions. No observation represents a commissioned site."""

from copy import deepcopy
from io import BytesIO
from itertools import combinations
import math

import pytest
from pypdf import PdfReader

from bsa.split_system import field, field_book


def example():
    zone = dict(key="Z001", floor="F12", wkt="POLYGON ((0 0, 4 0, 4 4, 0 4, 0 0))")
    svc = dict(
        rooms={"Z001": dict(air=dict(target_lps=145, fan_pa=30))},
        noise={
            "L1": dict(
                receivers=[
                    dict(
                        id=f"w{i:02d}",
                        xyz=[i, 1, 2],
                        sum_dba=41.56,
                        centre_dba=37.17,
                        upper_dba=41.56,
                    )
                    for i in range(19)
                ]
            )
        },
    )
    units = {
        k + "001": dict(uid="uid-" + k, xyz=[1.30 if k == "S" else 2.7, 1.36, 2.5])
        for k in "SRUO"
    }
    receipt = dict(items=units, services=dict(items=units))
    original = field.template(
        [zone],
        receipt,
        svc,
        {k: "d" * 64 for k in ("Model", "Brief", "Revit", "Readback", "Services")},
    )
    return zone, receipt, svc, original


def render(zone, receipt, service, measurements, review):
    pytest.importorskip("reportlab")
    data, n = field_book.render(
        "demo", [zone], receipt, measurements, service, review, "f" * 64
    )
    reader = PdfReader(BytesIO(data))
    assert len(reader.pages) == n == 3
    pages = [" ".join(p.extract_text().split()) for p in reader.pages]
    assert all("f" * 64 in p and "d" * 64 in p for p in pages)
    return pages


def test_original_blank_stays_blank_and_pages_include_every_receiver():
    z, r, s, t = example()
    before = deepcopy(t)
    review = field.assess(t, t, s, 55)
    pages = render(z, r, s, t, review)
    assert t == before and all("FIELD CHECK REVIEW" in p for p in pages)
    assert "uid-S" in pages[0] and "uid-R" in pages[0]
    assert "12 D 1.1" in pages[0] and "incomplete" in pages[0]
    assert "37.17 41.56 ________ 55.0 Open" in pages[1]
    assert "w18" in pages[2] and "w18" not in pages[1]
    assert all(" ".join(pages).count(k) == 1 for k in t["windows"])


def test_imbalance_static_drafts_and_sound_fail_even_when_each_flow_is_in_tolerance():
    z, r, s, t = example()
    d = deepcopy(t)
    u = d["rooms"]["Z001"]
    u.update(
        supply_lps=158, return_lps=132, static_pa=37, control_c=24, drain_test_ok=False
    )
    for i, p in enumerate(u["traverse"]):
        p.update(speed_ms=0.35 if i < 3 else 0.15, temperature_c=24)
    d["windows"]["w18"]["dba"] = 55.01
    review = field.assess(t, d, s, 55)
    assert "Z001 imbalance" in review["failed"]
    assert (
        "Z001 supply" not in review["failed"] and "Z001 return" not in review["failed"]
    )
    review["air_log"] = dict(
        channels={},
        simultaneous=dict(
            flow={"Z001": dict(above_limit=1, samples=3)},
            cooling={"Z001": dict(below_limit=2, samples=3)},
        ),
    )
    rooms, _, window = render(z, r, s, d, review)
    for text in (
        "FIELD CHECK FAIL",
        "26.00 L/s Limit 14.50 L/s FAIL",
        "Static FAIL",
        "Drain test No",
        "Cooling traverse 75.0% FAIL",
        "Flow 1 of 3 Distribution 2 of 3",
    ):
        assert text in rooms
    assert rooms.count("0.350 -1.60 Out") == 3
    assert "55.01 55.0 High" in window


def test_good_average_never_hides_an_outlying_observation():
    z, r, s, t = example()
    d = deepcopy(t)
    u = d["rooms"]["Z001"]
    u.update(supply_lps=145, control_c=24)
    u["traverse"][0].update(speed_ms=0.2, temperature_c=24)
    d["windows"]["w01"]["dba"] = 54.2
    review = field.assess(t, d, s, 55)
    review["air_log"] = dict(
        channels={
            "Z001/supply_lps": dict(minimum=116, maximum=174),
            "Z001/1/speed_ms": dict(minimum=0.05, maximum=0.35),
            "window/w01/dba": dict(minimum=42, maximum=56),
        }
    )
    room, windows, _ = render(z, r, s, d, review)
    assert "Supply Flag" in room
    assert "0.200 -0.40 Flag" in room
    assert "54.20 55.0 Flag" in windows


def test_mismatched_equipment_and_duplicate_station_never_produce_a_book():
    z, r, s, t = example()
    review = field.assess(t, t, s, 55)
    r["items"]["R001"]["uid"] = "other"
    with pytest.raises(ValueError, match="identity"):
        render(z, r, s, t, review)
    r["items"]["R001"]["uid"] = "uid-R"
    receivers = s["noise"]["L1"]["receivers"]
    receivers.append(receivers[0])
    with pytest.raises(ValueError, match="duplicated"):
        render(z, r, s, t, review)


def test_close_supply_and_traverse_points_stay_visible():
    pts = [(117.2, 124.6), (118, 126), (117.2, 124.6), (118, 144), (144, 161)]
    tags = list(field_book.symbols(pts))
    assert min(math.dist(a, b) for a, b in combinations(tags, 2)) >= 18
    for i, p in enumerate(tags):
        assert all(math.dist(p, v) >= 12 for j, v in enumerate(pts) if i != j)
