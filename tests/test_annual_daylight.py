"""Checks independent of MOOSAS, a workstation install and a specific weather file."""

import csv
import io

import numpy as np
import pytest
from bsa.annual_daylight import comparison, metrics, schedule, stability, tables
from bsa.daylight_analysis.grid import Sensor, world_cells
from bsa.moosas_sun import profiles
from bsa.readback.codec import load_json

from bsa import workspace

EXAMPLE = workspace.ROOT / "examples/model-readback/daylight-year.json"


def example():
    return load_json(EXAMPLE)


def test_clock_explicit_occupancy_and_fixed_execution_profiles():
    config = example()
    plan = profiles.options(config)
    assert len(plan["occupied"]) == 8760 and sum(plan["occupied"]) == 3650
    assert schedule.clock(0).isoformat() == "2001-01-01T00:30:00"
    assert schedule.clock(8759).isoformat() == "2001-12-31T23:30:00"
    assert plan["passes"]["refined"]["grid_spacing_m"] == 0.5
    week = dict.fromkeys(schedule.DAYS, "0" * 24)
    monday = schedule.mask(dict(week, mon="1" + "0" * 23))
    assert sum(monday) == 53 and monday[0] and monday[168] and not monday[167]
    for change in (
        dict(occupancy=week),
        dict(occupancy={}),
        dict(occupancy=dict(week, mon="01x")),
        dict(command="-ab"),
        dict(profile="screen -of"),
        dict(profile=True),
        dict(coarse_spacing_m=0.01),
        dict(coarse_spacing_m=False),
        dict(max_grid_difference=float("nan")),
        dict(workplane_height_m=0),
    ):
        with pytest.raises(ValueError):
            profiles.options(dict(config, **change))
    for cut in (
        dict(ase_hours=3650),
        dict(ase_hours=0.1),
        dict(ase_threshold_lux=0),
        dict(da_threshold_lux=True),
        dict(required_time_fraction=1.1),
        dict(udi_upper_lux=99),
        dict(other=1),
    ):
        with pytest.raises(ValueError):
            profiles.options(dict(config, thresholds=dict(config["thresholds"], **cut)))


def test_world_alignment_preserves_edge_cells_and_disconnected_pieces():
    shape = dict(
        boundary="POLYGON ((-0.5 0, 0.2 0, 0.2 1, -0.5 1, -0.5 0))", area_m2=0.7, floor_m=2, height_m=2.7
    )
    p, q = world_cells(shape, 0.8, 1, limit=20, prefix="x")
    assert p.xyz == pytest.approx((-0.25, 0.5, 2.8))
    assert q.xyz == pytest.approx((0.1, 0.5, 2.8))
    assert [p.area_m2, q.area_m2] == pytest.approx([0.5, 0.2])
    bent = dict(
        shape, area_m2=1.4, boundary="POLYGON ((0 0, 2 0, 2 1, 0 1, 0 0.75, 1.2 0.75, 1.2 0.25, 0 0.25, 0 0))"
    )
    pts = world_cells(bent, 0.8, 1, limit=10, prefix="n")
    assert len(pts) == 3 and sum(v.area_m2 for v in pts) == pytest.approx(1.4)
    for elevation, spacing in ((2.7, 1), (0.8, 0), (0.8, 0.05)):
        with pytest.raises(ValueError):
            world_cells(bent, elevation, spacing, limit=20, prefix="x")


def sample():
    sensors = (Sensor("P", (0, 0, 0.8), 1), Sensor("Q", (1, 0, 0.8), 3))
    mask = np.arange(8760) < 4
    total = np.full((2, 8760), 5000.0, dtype=np.float32)
    beam = np.zeros_like(total)
    total[0, :4] = [100, 300, 2000, 2001]
    total[1, :4] = [0, 0, 200, 300]
    beam[0, :4] = [0, 0, 1000, 1001]
    return sensors, total, beam, mask, dict(example()["thresholds"], ase_hours=1)


def test_threshold_equalities_fractional_area_and_unoccupied_exclusion():
    sensors, total, direct, mask, cut = sample()
    f = metrics.assess(sensors, total, direct, mask, cut)
    assert [p["da"] for p in f.points] == [0.75, 0.25]
    assert f.points[0]["udi_useful"] == 0.75
    assert f.points[0]["direct_exceedance_hours"] == 1
    assert f.summary["sda"] == 0.25 and f.summary["ase"] == 0
    assert f.summary["mean_da"] == 0.375
    assert f.summary["mean_cda"] == pytest.approx((1000 + 3 * 500) / (4 * 1200))
    assert f.summary["mean_direct_exceedance_h"] == 0.25
    assert f.hourly["mean_lux"][5] == 5000 and f.summary["mean_occupied_lux"] < 1000
    g = metrics.assess(sensors, total, direct, mask, dict(cut, required_time_fraction=0.25, ase_hours=0))
    assert g.summary["sda"] == 1 and g.summary["ase"] == 0.25
    assert len(tables.points(g).splitlines()) == 3
    rows = list(csv.DictReader(io.StringIO(tables.differences(f, g).decode())))
    assert rows[0]["delta_exceeds_duration"] == "1" and rows[1]["delta_meets_da"] == "1"


def test_nonfinite_negative_broken_axes_wrong_order_and_direct_above_total():
    pts, total, direct, mask, cut = sample()
    for items in [
        (pts, total[:, :-1], direct, mask),
        (pts[:1], total, direct, mask),
        ((pts[0], pts[0]), total, direct, mask),
        (pts, total, total + 1, mask),
        (pts, total, direct, mask.astype(int)),
        (pts, total, direct, np.zeros_like(mask)),
    ]:
        with pytest.raises(ValueError):
            metrics.assess(*items, cut)
    for wrong in (-1.0, float("inf"), float("nan")):
        bad = direct.copy()
        bad[0, -1] = wrong
        with pytest.raises(ValueError):
            metrics.assess(pts, total, bad, mask, cut)


def test_year_and_month_tables_reconcile_with_aggregate_across_weekends():
    sensors, total, direct, _, cut = sample()
    mask = schedule.mask(example()["occupancy"])
    total[0, :] = np.arange(8760)
    direct[:] = 0
    field = metrics.assess(sensors, total, direct, mask, cut)
    months = list(csv.DictReader(io.StringIO(tables.monthly(field, mask).decode())))
    assert len(months) == 12 and int(months[1]["occupied_hours"]) == 280
    assert sum(int(r["occupied_hours"]) * float(r["mean_lux"]) for r in months) / 3650 == pytest.approx(
        field.summary["mean_occupied_lux"]
    )
    hours = tables.hourly(field, mask).decode().splitlines()
    assert len(hours) == 8761 and hours[9].startswith("8,2001-01-01T08:30:00,1,")
    assert hours[-1].startswith("8759,2001-12-31T23:30:00,0,")


def test_reversed_ranking_retained_as_a_hold_with_matched_support():
    sensors, total, direct, mask, cut = sample()
    a = metrics.assess(sensors, total, direct, mask, cut)
    b = metrics.assess(sensors, total, direct, mask, dict(cut, required_time_fraction=0.2))
    cases = dict(coarse=a, refined=b)
    assert "grid:sda" in comparison.grids(cases, 0.1)["violations"]
    result = comparison.pair(cases, dict(coarse=b, refined=a), 0.1)
    assert result["status"] == "hold" and "sensitive:sda" in result["violations"]
    same = comparison.pair(dict(coarse=a, refined=a), dict(coarse=a, refined=a), 0.1)
    assert same["status"] == "consistent_in_tests"
    swapped = metrics.assess(sensors[::-1], total, direct, mask, cut)
    with pytest.raises(ValueError, match="identical"):
        comparison.pair(cases, dict(coarse=swapped, refined=b), 0.1)


def test_higher_sampling_is_opt_in_and_cannot_silently_repeat_a_lower_profile():
    config = example()
    assert profiles.split(config) == (config, None)
    a, b = profiles.split(dict(config, check_profile="extended"))
    assert a == config and b == dict(config, profile="extended")
    for wrong in ("review", "screen", "", True, "command", []):
        with pytest.raises(ValueError):
            profiles.split(dict(config, profile="review", check_profile=wrong))


def test_equal_areas_can_conceal_moved_failures_between_profiles():
    sensors, total, direct, mask, cut = sample()
    sensors = tuple(Sensor(p.key, p.xyz, 1) for p in sensors)
    a = metrics.assess(sensors, total, direct, mask, cut)
    b = metrics.assess(sensors, total[::-1], direct[::-1], mask, cut)
    first = dict(baseline=dict(coarse=a, refined=a))
    check = dict(baseline=dict(coarse=a, refined=b))
    report = stability.review(first, check, 0.02)
    record = report["models"]["baseline"]["refined"]
    assert record["check_minus_primary"]["sda"] == 0
    assert record["class_changes"]["meets_da"]["area_fraction"] == 1
    assert report["status"] == "hold" and report["violations"] == ["baseline:refined:meets_da"]


def test_alternative_gain_disappears_at_higher_sampling():
    sensors, total, direct, mask, cut = sample()
    a = metrics.assess(sensors, total, direct, mask, cut)
    b = metrics.assess(sensors, total[::-1], direct[::-1], mask, cut)
    first = dict(baseline=dict(coarse=a, refined=a), alternative=dict(coarse=b, refined=b))
    check = dict(baseline=dict(coarse=a, refined=a), alternative=dict(coarse=a, refined=a))
    report = stability.review(first, check, 0.02)
    assert "comparison:refined:sda" in report["violations"]
    assert report["comparison"]["refined"]["effects"]["sda"] == dict(
        primary=0.5, check=0, absolute_difference=0.5
    )
