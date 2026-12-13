"""Blind screening controls and analytical bounds, independent of trial outcomes."""

import math
from pathlib import Path
import runpy

import pytest
import shapely as sh

from bsa.split_system import layout, sound

ROOT = Path(__file__).resolve().parents[1]
check = runpy.run_path(str(ROOT / "benchmarks/split-system/verify.py"))[
    "check_projection"
]
classify = runpy.run_path(str(ROOT / "benchmarks/operating/operating_cases.py"))[
    "typology"
]


def test_extent_and_distinct_reflection_free_points():
    window = dict(kind="WINDOW", id="W", p=sh.box(-2, 0, 2, 0.2), z=1, h=2)
    window["wkt"] = window["p"].wkt
    units = {
        "A": dict(xyz=[-2, -2, 2], cooling_lwa=60),
        "B": dict(xyz=[2, -2, 2], cooling_lwa=60),
    }
    cfg = dict(whole_window=True, directivity=2, far_field_m=1, window_dba=47)
    windows = sound.survey_windows({"L": [window]}, "L", cfg)
    result = sound.review(units, windows, cfg)
    entry = result["receivers"][0]
    assert result["status"] == "fail"
    assert entry["nearest_xyz"] == {"A": [-2, 0, 2], "B": [2, 0, 2]}
    assert entry["centre_dba"] < 47 < entry["upper_dba"] == pytest.approx(49)
    assert entry["sample_dba"] == pytest.approx(49 + 10 * math.log10(0.6))
    b = dict(split=cfg)
    emitters = {k: dict(xyz=v["xyz"], power=60) for k, v in units.items()}
    check(entry, window, emitters, b)
    entry["sample_dba"] = entry["upper_dba"]
    with pytest.raises(ValueError, match="common receiver"):
        check(entry, window, emitters, b)
    entry["nearest_xyz"]["A"][2] = 4
    with pytest.raises(ValueError, match="nearest"):
        check(entry, window, emitters, b)


def test_rotated_window_in_other_storey_and_legacy():
    p = sh.Polygon([(1, 0), (2, 1), (3, 0), (2, -1)])
    e = dict(id="W", kind="WINDOW", z=4, h=1, p=p, wkt=p.wkt)
    floors = {"L": [e]}
    old = sound.survey_windows(floors, "L", {})
    assert old == [dict(id="W", xyz=[2, 0, 4.5])]
    cfg = dict(whole_window=True, all_storeys=True)
    projected = sound.receiver_field(sound.survey_windows(floors, "L", cfg), cfg)
    assert projected([2, 0, 0])[0].tolist() == [2, 0, 4]
    assert projected([0, 1, 8])[0].tolist() == [1, 0, 5]
    with pytest.raises(ValueError, match="boolean"):
        sound.survey_windows(floors, "L", dict(whole_window="false"))


def test_low_flow_weight_and_bound():
    assert layout.row_score(1, 1, 1, 2) == 77
    assert layout.row_score(1, 1, 1, 2, 0) == 62
    assert layout.row_score(0.9, 0.8, 1.5, 4, 0.5) == pytest.approx(
        13.5 + 16 + 7.5 + 10 + 9
    )


def test_source_labels_do_not_infer_a_house_from_one_level():
    def dwelling(n, f):
        return dict(
            entity_type="area",
            unit_usage="RESIDENTIAL",
            floor_id=str(f),
            apartment_id=str(n),
            unit_id=str(n),
        )

    single = [dwelling(0, 0) for _ in range(6)]
    assert classify(single) == "single"
    assert classify(single + [dwelling(1, 0)]) is None
    assert classify([dict(single[0], apartment_id="")]) is None
    assert (
        classify(single + [dict(entity_type="area", unit_usage="COMMERCIAL")])
        == "mixed"
    )
    stack = [dwelling(i, i // 2) for i in range(16)]
    assert classify(stack * 14) == "stack" and classify(stack[:-1] * 14) is None
