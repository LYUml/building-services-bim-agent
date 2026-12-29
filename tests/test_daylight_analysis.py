"""Analytic geometry and numerical checks without invoking a solver."""

from dataclasses import replace
from math import fsum

import pytest
from bsa.daylight_analysis import envelope, grid, metrics, sensitivity, tables
from bsa.readback.prism_faces import surfaces
from shapely import Point, Polygon, from_wkt, union_all


def room(shape):
    return dict(area_m2=shape.area, boundary=shape.wkt, floor_m=2, height_m=3, openings={})


@pytest.mark.parametrize(
    "shape",
    [
        Polygon(((0, 0), (5, 0), (5, 4), (3, 4), (3, 1), (2, 1), (2, 4), (0, 4))),
        Polygon(((0, 0), (5, 0), (5, 4), (0, 4)), holes=[((1, 1), (4, 1), (4, 3), (1, 3))]),
        Polygon(((4, 1), (9, 6), (2, 6), (-2, 4))),
    ],
)
def test_clipped_grid_area_and_interior_samples(shape):
    for refine in (False, True):
        points = grid.cells(room(shape), 0.78, 2.5, refined=refine)
        patches = [from_wkt(p.footprint) for p in points]
        assert all(
            g.contains(Point(*p.xyz[:2])) and p.xyz[2] == pytest.approx(2.78)
            for p, g in zip(points, patches, strict=True)
        )
        assert union_all(patches).symmetric_difference(shape).area < 1e-9
        assert fsum(p.area_m2 for p in points) == pytest.approx(shape.area)
        field = metrics.Field(points, tuple(float(i + 1) for i in range(len(points))))
        assert field.mean == pytest.approx(sum((i + 1) * p.area for i, p in enumerate(patches)) / shape.area)
        assert field.describe(15000)["weighting"] == "area"


def test_grid_checks_workplane_orientation_count_and_partial_tiles():
    shape = Polygon(((0, 0), (8.00000001, 0), (8.00000001, 6), (0, 6)))
    data = room(shape)
    assert len(grid.cells(data, 0.78, 0.5, refined=True)) == 768
    with pytest.raises(ValueError, match="4096"):
        grid.cells(data, 0.78, 0.1, refined=True)
    with pytest.raises(ValueError, match="workplane"):
        grid.cells(data, 3, 0.5)
    for bad in (b"1 2 2.78 1 0 0", b"1 2 2.78 0 0 1\n1 2 2.78 0 0 1", b"nan 2 2.78 0 0 1", b"0 2 2.78 0 0 1"):
        with pytest.raises(ValueError, match="sensor"):
            grid.native(data, 0.78, bad)
    # A slot splits a single tile into multiple disconnected pieces.
    slit = Polygon(((0, 0), (3, 0), (3, 4), (1.4, 4), (1.4, 0.5), (1.2, 0.5), (1.2, 4), (0, 4)))
    assert len(grid.cells(room(slit), 1, 2)) == 5


def test_opaque_mesh_does_not_cover_or_double_count_the_aperture():
    shape = Polygon(((0, 0), (4, 0), (4, 4), (0, 4)))
    geom = room(shape)
    prism = list(surfaces(shape, 2, 5))

    def halves(v):
        return [(v[0], v[1], v[2]), (v[2], v[3], v[0])]

    faces = {i: halves(pts) for i, (_, pts) in enumerate(prism)}

    def rectangle(a, b, c, d):
        return [(a, 0, c), (b, 0, c), (b, 0, d), (a, 0, d)]

    window = rectangle(1, 3, 3, 4)
    geom["openings"]["W-Test"] = dict(face=2, area_m2=2, polygon_m=window)
    glass = {"W-Test": halves(window)}
    with pytest.raises(ValueError, match="coverage"):
        envelope.measure(geom, faces, glass)
    faces[2] = [
        triangle
        for rect in ((0, 1, 2, 5), (3, 4, 2, 5), (1, 3, 2, 3), (1, 3, 4, 5))
        for triangle in halves(rectangle(*rect))
    ]
    data = envelope.measure(geom, faces, glass)
    assert data["net_glass_m2"] == 2 and data["opaque_m2"] == 78
    for altered in (
        halves(rectangle(1.1, 3.1, 3, 4)),
        [*glass["W-Test"], glass["W-Test"][0]],
        [[(x, 0.1, z) for x, y, z in tri] for tri in glass["W-Test"]],
    ):
        with pytest.raises(ValueError, match="Optical"):
            envelope.measure(geom, faces, {"W-Test": altered})


def case(values):
    native = grid.Sensor("N", (0, 0, 1))
    point = replace(native, key="P", area_m2=1)
    keys = ("native", "native_checked", "coarse", "coarse_checked", "refined", "refined_reverse")
    fields = {
        k: metrics.Field((native if "native" in k else point,), (value,))
        for k, value in zip(keys, values, strict=True)
    }
    fields["outside"] = metrics.Field((grid.Sensor("EXT", (0, 0, 4)),), (15000,))
    return fields


def test_mean_sign_and_test_spread_are_separate_from_numerical_thresholds():
    settings = dict(max_mean_relative_change=0.05, max_point_relative_change=0.1)

    def assess(x):
        return sensitivity.assess(x, settings, 15000)

    a = case([200] * 6)
    for values, reason in [
        ([201, 199, 198, 198, 198, 198], "mean_direction_not_consistent"),
        ([203, 203, 205, 204, 202, 201], "change_within_combined_observed_spread"),
        ([300, 250, 220, 220, 220, 220], "alternative_outside_tolerances"),
    ]:
        b = case(values)
        report = sensitivity.pair(a, b, assess(a), assess(b))
        assert report["status"] == "hold" and report["direction"] is None
        assert reason in report["reasons"]
    b = case([230] * 6)
    assert sensitivity.pair(a, b, assess(a), assess(b))["direction"] == "increased"
    assert sensitivity.pair(b, a, assess(b), assess(a))["direction"] == "decreased"
    assert b"30,30,0" in tables.change(a, b)
    b["outside"] = metrics.Field(b["outside"].sensors, (14000,))
    assert "outside.relative_error" in assess(b)["violations"]


def test_pairing_checks_locations_and_does_not_mask_spatial_changes():
    points = (grid.Sensor("A", (0, 0, 1), 1), grid.Sensor("B", (1, 0, 1), 3))
    a = metrics.Field(points, (100.0, 200.0))
    b = metrics.Field(points, (130.0, 190.0))
    report = metrics.compare(a, b)
    assert report["mean_change_lux"] == 0 and report["mean_absolute_local_change_lux"] == 15
    assert report["max_point_sensor"] == "A"
    with pytest.raises(ValueError, match="identical"):
        metrics.compare(a, metrics.Field(points[::-1], b.lux))
    for values in ((1,), (-1, 2), (float("nan"), 0)):
        with pytest.raises(ValueError):
            metrics.Field(points, values)
