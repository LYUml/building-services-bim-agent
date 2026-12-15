"""Recheck capacity components and throw on reopened room circuits."""

import math
import ezdxf
import pytest
from shapely import box

from bsa.roomair import capacity, design
from bsa.split_system import distribution as dist


def geometry():
    zone = dict(key="Z205", wkt=box(-3, -2, 3, 2).wkt)
    air = dict(
        t50_m=3.6,
        dirty_t50_m=2.3,
        low_fan=dict(clean=dict(t50_m=2.2), loaded=dict(t50_m=2)),
    )
    row = dict(key=zone["key"], coords=[0, 0, 1.72, 0], services=dict(air=air))
    b = dict(
        limits=dict(minimum_coverage=0.82, min_t50_ratio=0.68, max_t50_ratio=1.6),
        split=dict(setout_tolerance_m=0.02),
    )
    return zone, row, b


def test_filter_not_a_passing_high_duty():
    z, q, b = geometry()
    data = dist.assess([z], [q], b)
    t = data["Z205"]
    assert t["review"] == ["filter", "clean", "loaded"] and not t["field_verified"]
    assert len(t["counts"]["high"]) == 3
    assert min(t["counts"]["high"]) >= t["required"] > max(t["counts"]["filter"])
    assert "High clean 0 / High loaded 1 / Low clean or loaded 1" in dist.summary(data)
    report = (
        dist.TITLE + " " + dist.summary(data) + " " + " ".join(dist.fields("Z205", t))
    )
    dist.verify(report, data)
    with pytest.raises(ValueError, match="Stale"):
        dist.verify(report.replace(dist.fraction(t, "filter"), "100.0%"), data)
    with pytest.raises(ValueError, match="summary"):
        dist.verify(report.replace("High loaded 1", "High loaded 0"), data)


def test_missing_low_curve_cannot_be_averaged_into_other_mode():
    z, q, b = geometry()
    q["services"]["air"]["low_fan"]["loaded"] = None
    t = dist.assess([z], [q], b)[z["key"]]
    assert "loaded" in t["review"]
    assert dist.line(z["key"], t).endswith(" / -")
    assert dist.fields(z["key"], t)[-2:] == ["-", "Check"]


@pytest.mark.parametrize("fault", ["duplicate", "nan", "zero", "outside"])
def test_inconsistent_measurements_fail_closed(fault):
    z, q, b = geometry()
    if fault == "nan":
        q["services"]["air"]["dirty_t50_m"] = math.nan
    if fault == "zero":
        q["coords"] = [0] * 4
    if fault == "outside":
        q["coords"] = [0, 1.99, 1.72, 1.99]
    n = 2 if fault == "duplicate" else 1
    with pytest.raises(ValueError):
        dist.assess([z] * n, [q] * n, b)


def test_measure_coverage_cells_by_position(tmp_path):
    z, q, b = geometry()
    data = dist.assess([z], [q], b)
    lv = dict(rooms=[z])
    sheet = dict(scale=50, window=[100, 200, 50000, 30000], number="M-013")
    path = tmp_path / "export.dxf"
    file = ezdxf.new()
    for u, v, s in dist.cells([z], data):
        cell = file.modelspace().add_text(
            s, dxfattribs=dict(insert=(100 + 50 * u, 200 + 50 * v))
        )
    file.saveas(path)
    dist.verify_sheet(path, sheet, lv, data)
    cell.dxf.insert += ezdxf.math.Vec3(0, 5, 0)
    file.saveas(path)
    with pytest.raises(ValueError, match="M-013"):
        dist.verify_sheet(path, sheet, lv, data)


def test_sensible_limits_two_pairs_despite_adequate_total_cooling():
    load = dict(cooling_w=5100, sensible_w=3950, latent_w=1150, heating_w=4000)
    b = dict(
        loads=dict(margin=1.1),
        devices=[["large", "o", 5800, 4100, 7100], ["small", "s", 3250, 2220, 4000]],
        references=dict(units="Synthetic fixture"),
    )
    with pytest.raises(ValueError, match="No paired"):
        design.choose(load, b)
    diag = capacity.diagnose(load, b)
    assert diag["minimum_pairs"] == 2 and not diag["selected"]
    assert diag["alternatives"][-1]["shortfall_w"] == pytest.approx(
        dict(sensible_w=245)
    )
    assert capacity.select(diag["required_w"], b["devices"], 2)[0] == "small"
    assert capacity.available(b["devices"][1], 2)["latent_w"] == 2060


@pytest.mark.parametrize("duty", capacity.DUTIES)
def test_selection_threshold_inclusive_and_separate(duty):
    row = ["ID", "OD", 3000, 2000, 4000]
    required = capacity.available(row)
    assert capacity.select(required, [row]) == row
    required[duty] = math.nextafter(required[duty], math.inf)
    with pytest.raises(ValueError, match="No paired"):
        capacity.select(required, [row])
    assert capacity.select(required, [row], 2) == row
