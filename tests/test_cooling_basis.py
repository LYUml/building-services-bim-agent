"""A near-rating comparison must never replace a UK selection or lower actual flow."""

import json
from pathlib import Path
import pytest
from bsa.split_system import rating


@pytest.fixture()
def brief():
    return json.loads(
        (Path(__file__).parents[1] / "benchmarks/exposure/brief.json").read_bytes()
    )


def outlet(brief, index=0):
    d = brief["devices"][index]
    return dict(
        key=f"Z{index + 1:03}",
        indoor=d[0],
        outdoor=d[1],
        q_lps=d[5],
        external_pa=20.0,
        balanced_pa=30.04,
    )


def test_net_capacity_and_fan_heat(brief):
    rooms = [outlet(brief, i) for i in range(4)]
    initial = json.dumps(brief)
    study = rating.estimate(rooms, brief)
    assert json.dumps(brief) == initial and study["sensitivity_only"]
    assert study["status"] == "review" and not study["verified_rating"]
    points = list(study["rooms"].values())
    assert [r["net_w"] for r in points] == [2400, 3400, 5000, 6000]
    assert [r["net_sensible_w"] for r in points] == [2000, 2420, 3560, 4440]
    assert [r["page"] for r in points] == [29, 33, 47, 53]
    for r, t in zip(points, rooms, strict=True):
        assert r["flow_lps"] == t["q_lps"]
        assert abs(r["flow_lps"] - r["table_m3_min"] * 1000 / 60) < 0.5
    q = points[0]
    assert not q["original_in_range"] and q["variant_in_range"]
    assert q["fan_heat_w"] == pytest.approx(30.624)
    assert q["gross_w"] == pytest.approx(2430.624)
    assert q["gross_shr"] == pytest.approx(2030.624 / 2430.624)
    assert q["original_m3_s_w"] == pytest.approx(0.145 / 2350)


@pytest.mark.parametrize("changed", ["catalogue", "flow", "pair", "duty"])
def test_reject_mixed_test_conditions(brief, changed):
    rows = [outlet(brief), outlet(brief, 1)]
    if changed == "catalogue":
        brief["references"]["units_sha256"] = "wrong"
    elif changed == "flow":
        rows[1]["q_lps"] = 133
    elif changed == "pair":
        rows[1]["outdoor"] = "RXM35R"
    else:
        brief["devices"][1][3] += 1
    result = rating.estimate(rows, brief)
    assert result["status"] == "review" and result["reason"] and not result["rooms"]


@pytest.mark.parametrize("efficiency", [0, -0.1, 1.001, float("nan")])
def test_no_unphysical_efficiency(brief, efficiency):
    brief["simulation"]["fan_efficiency"] = efficiency
    with pytest.raises(ValueError, match="efficiency"):
        rating.estimate([outlet(brief)], brief)


def test_expanded_models_differ_only_in_capacity_and_shr(brief, tmp_path):
    study = rating.estimate([outlet(brief)], brief)
    base = (
        "Fan:OnOff,Z001 fan,,0.45,95.04,0.145,0.9,1;\n"
        "Coil:Cooling:DX:SingleSpeed,Z001 coil,,2350,0.7702128,3,0.145;\n"
        "Timestep,4;\n"
    )
    variant = base.replace("2350,0.7702128", "2430.624,0.8354332")
    for name, text in (("base", base), ("near_rating", variant)):
        d = tmp_path / name
        d.mkdir()
        (d / "model.idf").write_text(text, encoding="ascii")
    rating.check_pair(tmp_path, study)
    for source, replacement in [
        ("Timestep,4", "Timestep,6"),
        ("95.04", "97"),
        ("0.8354332", "0.8"),
        ("3,0.145", "4,0.145"),
    ]:
        (tmp_path / "near_rating/model.idf").write_text(
            variant.replace(source, replacement), encoding="ascii"
        )
        with pytest.raises(ValueError):
            rating.check_pair(tmp_path, study)
    for name, text in (("base", base), ("near_rating", variant)):
        (tmp_path / name / "model.idf").write_text(
            text.replace("0.9,1;", "0.9,0;"), encoding="ascii"
        )
    with pytest.raises(ValueError, match="heat basis"):
        rating.check_pair(tmp_path, study)
