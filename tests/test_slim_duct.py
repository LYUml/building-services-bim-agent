"""Bind the alternative to its own published duties, geometry and conservative controls."""

import os
import shutil
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
from bsa.readback.clearance import Extent
from bsa.readback.codec import load_json
from bsa.readback.section_plane import Plane
from shapely import box

from bsa import work_area, workspace
from bsa.roomair import installation
from bsa.roomair.installation import access
from bsa.roomair.optimization import build, choices, metrics, planning
from bsa.roomair.products import samsung_data, slim
from bsa.roomair.projection import audit, storeys

ROOT = workspace.ROOT / "examples/optimization"


@pytest.fixture
def config():
    return load_json(ROOT / "roomair-low-static.json")


@pytest.fixture
def level(config):
    model = load_json(ROOT / "dwelling.json")
    brief = config["brief"]
    rooms, plan = planning.plan(model, brief, 0)
    (item,) = storeys(model, brief, plan, frame="enu")
    checks = audit.check(item, item.model, brief)
    return brief, rooms, plan, item, checks


@pytest.mark.parametrize(
    "key",
    [
        "indoor",
        "outdoor",
        "nominal",
        "sensible",
        "heating",
        "flow",
        "pressure",
        "width",
        "collar",
        "speed",
        "table",
        "mounting",
        "source",
    ],
)
def test_rehashed_substitution_is_rejected(config, key):
    choices.validate(config)
    b = config["brief"]
    row = b["devices"][0]
    if key == "speed":
        b["cooling_speeds_lps"][row[0]][0] += 1
    elif key == "table":
        b["tmra"]["254"][0][0] = 192
    elif key in ("source", "mounting"):
        b["references"]["units" if key == "source" else "mounting_sha256"] = "changed"
    else:
        i = (
            "indoor",
            "outdoor",
            "nominal",
            "sensible",
            "heating",
            "flow",
            "pressure",
            "width",
            "collar",
        ).index(key)
        row[i] = row[i] + "x" if i < 2 else row[i] + 1
    config["brief_sha256"] = choices.canonical_hash(b)
    with pytest.raises(ValueError, match="AC026"):
        choices.validate(config)


def test_duties_boundary_pressures_and_alternate_speed(level):
    b, rooms, plan, item, checks = level
    assert not checks["failures"]
    assert checks["members"] == 10
    for room, t in zip(rooms, plan["rooms"], strict=True):
        assert tuple(b["devices"][0]) == samsung_data.PAIR
        assert t["rated_w"] == dict(cooling_w=2400, sensible_w=1900, latent_w=500, heating_w=3300)
        assert t["speed_checks"][0] == dict(q_lps=92, status="review")
        assert t["speed_checks"][-1]["q_lps"] == 133
        assert t["geometry_screen"] and t["capacity_pass"]
        s = t["product_screen"]
        assert s["holds"] == [] and s["access_both_hands"]
        assert not s["installation_verified"] and not s["field_verified"]
        check = s["sample_check"]
        assert check["minimum_margin_w"]["heating_w"] == pytest.approx(2800 - t["required_w"]["heating_w"])
        assert check["all_samples_meet_load"] and not check["site_capacity_verified"]
        p = s["pressure"]
        assert p["target_pa"] == 25 and p["in_middle_band"] and not p["commissioned"]
        assert p["dynamic_pa"] == pytest.approx(0.6 * t["velocity_ms"] ** 2)
        assert p["spare_pa"] == pytest.approx(p["additional_k_at_limit"] * p["dynamic_pa"])
        assert [q["within_target"] for q in p["assumed_extra_loss"]] == [True, False, False]
        # A nominally successful performance run cannot erase a product failure.
        bad = deepcopy(t)
        bad["product_screen"]["holds"].append("unresolved_access_hand")
        assert metrics._failures(room, bad, dict(unmet_pass=True, comfort=dict(status="pass"))) == [
            room["key"] + " failed unresolved_access_hand"
        ]


def test_limit_is_conditional_and_applies_to_each_leg():
    def record(base):
        return slim.height(dict(axis_mm=base + 99.5, room_height_mm=base + 219, envelope_mm=base - 20))

    for base in (2200, 2280.5, 2500):
        r = record(base)
        assert r["status"] == "review" and not slim.limits(r, 300, 300)["holds"]
        assert slim.limits(r, 299.99, 401)["holds"] == ["supply_below_guard_length"]
        assert slim.limits(r, 450, 290)["holds"] == ["return_air_below_guard_length"]
    assert slim.limits(record(2500.1), 250, 250)["minimum_each_mm"] is None
    assert slim.limits(record(2199.9), 401, 400)["holds"] == ["below_minimum_unit_height"]
    assert slim.limits(dict(record(2300), envelope_mm=2280.1), 301, 301)["holds"] == [
        "insufficient_casing_clearance"
    ]
    for value in (0, -10, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            slim.limits(record(2300), value, 300)


def test_reopened_runs_and_access_are_independent_of_plan(level):
    b, rooms, plan, item, checks = level
    unit = installation.check(item, item.model, checks, b)
    assert unit["status"] == "review" and not unit["construction_approved"]
    assert unit["sources"]["mounting"] == samsung_data.INSTALL
    c = checks["circuits"][0]
    fields = unit["units"][c["zone"]]
    assert not fields["holds"] and "no_bound_fan_curve" in fields["review"]
    assert fields["mounting"]["centred_base_mm"] == 2280.5
    assert fields["guard"]["top_gap_mm"] == 120.5
    assert fields["casing"]["transition_space_each_mm"] == 230
    assert fields["access"]["both_hands_clear"]
    assert fields["access"]["scenarios"]["left"]["A"]["area_m2"] == 0.44
    assert fields["access"]["scenarios"]["right"]["B"]["area_m2"] == 0.22
    changed = deepcopy(checks)
    changed["circuits"][0]["return_air"]["length_m"] = 0.281
    result = installation.check(item, item.model, changed, b)
    assert result["status"] == "hold"
    assert result["units"][c["zone"]]["holds"] == ["return_air_below_guard_length"]


def test_access_hole_excludes_the_unit_but_not_a_service_obstruction():
    plane = Plane.through((0, 0), (0, 1))
    unit = SimpleNamespace(uid="unit", origin_m=(0, 0, 2.38), box=SimpleNamespace(size_m=(0.9, 1.05, 0.44)))
    room = box(-3, -3, 3, 3)
    scene = SimpleNamespace(
        fabric=[Extent("beam", "solid", box(-0.92, -0.04, -0.88, 0.04), 2.21, 2.25)], allocations={}
    )
    proof = access.panels(slim, plane, room, scene, unit)
    assert not proof["both_hands_clear"]
    assert proof["scenarios"]["left"]["B"]["overlaps"] == ["beam"]
    assert proof["scenarios"]["right"]["B"]["overlaps"] == []
    assert proof["scenarios"]["left"]["A"]["clear_in_model"]
    assert not slim.access(room.difference(box(-0.2, -0.91, 0.1, -0.90)), [1, 0, -1, 0])


def test_single_control_local_annual_and_replay(config, monkeypatch):
    data = os.environ.get("BSA_TEST_ROOM_AIR_DATA")
    engine = os.environ.get("BSA_TEST_ENERGYPLUS")
    if not data or not engine:
        pytest.skip("Supply a normalized survey, Zurich.epw and a local EnergyPlus 25.2 installation")
    data = Path(data)
    with work_area.scratch() as d:
        for name in ("building.json", "Zurich.epw"):
            shutil.copyfile(data / name, d / name)
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(d))
        opt = build(config, model=d / "building.json", epw=d / "Zurich.epw", energyplus=Path(engine))
        opts = opt.baseline
        for k in (1, 2, 4, 5, 7):
            opts[f"heating.Z{k:03}"] = "warm"
        measured = opt.evaluate(opts, d / "run")
        assert opt.verify(opts, d / "run") == measured
        assert not measured["failures"] and measured["metrics"]["installed_cooling_kw"] == pytest.approx(16.8)
        assert len(measured["details"]["product_screens"]) == 7
        assert all(t == [92] for t in measured["details"]["alternate_speed_review_l_s"].values())
        assert not measured["details"]["design_accepted"]
