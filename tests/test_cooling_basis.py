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


def test_bypass_comes_from_the_exact_pair_not_the_first_table_on_the_page(brief):
    # EEDEN21B p.33 has two tables. 4D133724 covers the FCAG cassette.
    # The lower FDXM chart 4D133725 has AFR 8.7 and BF 0.17.
    charts = {
        (point[6], point[7], point[8]): (pair[0], point[5], point[9])
        for pair, point in rating.POINTS.items()
    }
    assert charts == {
        ("EEDEN21B", 29, "4D133740"): ("FDXM25F9", 8.7, 0.17),
        ("EEDEN21B", 33, "4D133725"): ("FDXM35F9", 8.7, 0.17),
        ("EEDEN21A", 47, "3D110080C"): ("FDXM50F9", 15.8, 0.11),
        ("EEDEN21A", 53, "3D110081C"): ("FDXM60F9", 16.0, 0.12),
    }
    row = outlet(brief, 1)
    assert not rating.estimate([row], brief)["rooms"]["Z002"]["coil_state"]["corrected"]
    # Synthetic high fan heat exercises the wet-coil branch only.
    row["balanced_pa"] = 100.0
    result = rating.estimate([row], brief)["rooms"]["Z002"]
    assert result["coil_state"]["bypass_factor"] == 0.17
    assert result["coil_state"]["corrected"]
    assert result["gross_shr"] == pytest.approx(0.6636159)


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


def test_supersaturated_sensitivity_is_rebuilt_from_a_wet_coil(brief):
    from bsa.split_system import coil_state

    selected = outlet(brief, 3)
    selected["balanced_pa"] = 39.13
    study = rating.estimate([selected], brief)
    row = study["rooms"]["Z004"]
    state = row["coil_state"]
    assert state["corrected"] and state["bypass_factor"] == 0.12
    assert row["selection_sensible_w"] == 4110 and row["net_sensible_w"] == 4440
    assert row["flow_lps"] == 267 and row["gross_w"] == pytest.approx(6061.7838)
    # Independent EnergyPlus 25.2 CalcCBF severe diagnostic. Its air constants
    # differ slightly from PsychroLib. No correction to the primary calculation.
    raw = state["transfer"]
    assert raw["kg_dry_s"] == pytest.approx(0.308852, abs=0.0001)
    assert raw["outlet_c"] == pytest.approx(12.40, abs=0.03)
    assert raw["dew_c"] == pytest.approx(12.79, abs=0.02)
    assert raw["dew_margin_k"] < -0.36
    assert state["base"]["dew_margin_k"] > 1
    applied = state["applied"]
    assert applied["shr"] == row["gross_shr"] == pytest.approx(0.6913, abs=0.0001)
    assert applied["dew_margin_k"] == pytest.approx(1.26, abs=0.01)
    assert applied["enthalpy_j_kg"] == raw["enthalpy_j_kg"]
    # Check the two balances independently of the root search.
    adp = state["adp_c"]
    assert adp == pytest.approx(11.575, abs=0.01)
    w_adp = coil_state.saturated(adp)
    assert applied["ratio_kg_kg"] == pytest.approx(
        0.12 * state["inlet_kg_kg"] + 0.88 * w_adp
    )
    h_adp = (1.006 * adp + (2501 + 1.86 * adp) * w_adp) * 1000
    assert row["gross_w"] == pytest.approx(
        0.88 * applied["kg_dry_s"] * (coil_state.INLET_H - h_adp)
    )
    assert not study["verified_rating"]
    (line,) = coil_state.rows(study)
    body = coil_state.TITLE + " " + " ".join(line)
    coil_state.verify(body, study)
    with pytest.raises(ValueError, match="correction report"):
        coil_state.verify(body.replace("0.12", "0.99"), study)


def test_no_bypass_repair_of_an_invalid_selection(brief):
    from bsa.split_system import coil_state

    raw = rating.estimate([outlet(brief, 3)], brief)["rooms"]["Z004"]
    point = dict(raw, gross_shr=raw["coil_state"]["transfer"]["shr"])
    for bf in (0, 1, -0.25, float("nan")):
        with pytest.raises(ValueError, match="bypass"):
            coil_state.screen(point, bf)
    with pytest.raises(ValueError, match="Selection coil"):
        coil_state.screen(dict(point, selection_sensible_w=4900), 0.12)
    with pytest.raises(ValueError, match="dew point"):
        coil_state.screen(point, 0.9)
    for i in range(3):
        state = next(iter(rating.estimate([outlet(brief, i)], brief)["rooms"].values()))
        assert not state["coil_state"]["corrected"]
        assert state["coil_state"]["transfer"]["shr"] == state["gross_shr"]


def test_si_inverse_psychrometrics():
    from bsa.field import physics as air

    t, w = 23.4, 0.0084
    h = air.GetMoistAirEnthalpy(t, w)
    assert air.GetTDryBulbFromEnthalpyAndHumRatio(h, w) == pytest.approx(t)
    assert air.GetHumRatioFromEnthalpyAndTDryBulb(h, t) == pytest.approx(w)
    assert air.GetMoistAirVolume(t, w, 101325) == pytest.approx(0.8514, abs=0.0001)
    with pytest.raises(ValueError):
        air.GetMoistAirVolume(t, w, 0)
    with pytest.raises(ValueError):
        air.GetTDryBulbFromEnthalpyAndHumRatio(h, -w)
    with pytest.raises(ValueError):
        air.GetHumRatioFromEnthalpyAndTDryBulb(h, float("nan"))
