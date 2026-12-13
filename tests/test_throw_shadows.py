"""Independent GEOS checks of the exact rays retained by the search bound."""

import numpy as np
import pytest
import shapely as sh
from shapely.affinity import rotate, translate

from bsa.roomair.design import SightGrid
from bsa.split_system import layout, shadows


@pytest.mark.parametrize(
    "room",
    [
        sh.box(0, 0, 5, 4),
        sh.Polygon([(0, 0), (5, 0), (5, 1), (2, 1), (2, 4), (0, 4)]),
        sh.box(0, 0, 5, 4).difference(sh.box(1, 1, 2, 2)),
        sh.box(0, 0, 5, 4).difference(
            sh.union_all([sh.box(1, 1, 1.6, 6), sh.box(2, 1.6, 3.5, 6)])
        ),
    ],
)
@pytest.mark.parametrize("angle", [0, 24.3, -88.4])
def test_optimistic_coverage_including_recesses_and_holes(room, angle):
    room = translate(rotate(room, angle, origin=(0, 0)), 160, -90)
    rays = SightGrid(room)
    pts = rays.points
    walls = shadows.blockers(room, pts)
    unit = np.array([np.cos(np.radians(angle)), np.sin(np.radians(angle))])
    n = np.array([-unit[1], unit[0]])
    a = np.array([160, -90]) + 1.5 * unit
    slot = dict(anchor=a, along=unit)
    origin = a - 0.86 * unit
    depths = np.array([0.18, 0.58, 0.785, 0.8, 0.985, 1.01, 1.5, 2.2, 3.5])
    blocked = shadows.hidden(walls, pts, origin, n, depths[0], depths[-1])
    cutoff = room.buffer(0.00001)
    visible = []
    distances = []
    for d in depths:
        src = origin + d * n
        lines = sh.linestrings(np.stack([np.broadcast_to(src, pts.shape), pts], axis=1))
        direct = sh.covers(cutoff, lines)
        visible.append(direct)
        distances.append(np.rint(1e6 * np.linalg.norm(pts - src, axis=1)))
        assert np.array_equal(rays.visible(*src), direct)
        if blocked is not None:
            ids, first, last = blocked
            assert not direct[ids[(first <= d) & (last >= d)]].any()
    assert (blocked is None) == room.equals(room.convex_hull)
    for reach in (1.1, 2.8089375, 3.125, 9.4):
        rad = (round(reach * 1e6) + 0.5) / 1e6
        exact = np.mean(
            np.array(visible) & (np.array(distances) <= round(reach * 1e6)), axis=1
        )
        loose = layout.bounds(pts, slot, -0.86, depths, rad)
        improved = layout.bounds(pts, slot, -0.86, depths, rad, blocked)
        assert (exact <= improved).all()
        assert (improved <= loose).all()
    if blocked is not None:
        assert np.any(improved < loose)


def test_multiple_recesses_do_not_double_subtract():
    p = sh.box(0, 0, 5, 5).difference(
        sh.union_all([sh.box(1, 1, 2, 6), sh.box(3, 1, 4, 6)])
    )
    pts = np.array([[4.5, 4.5], [0.5, 4.5]])
    slot = dict(anchor=[0.5, 0], along=[1, 0])

    def check(value):
        block = shadows.hidden(
            shadows.blockers(p, pts),
            pts,
            np.array(slot["anchor"]),
            np.array([0, 1]),
            value,
            value,
        )
        return layout.bounds(pts, slot, 0, np.array([value]), 10, block)[0]

    assert check(4.5) == 0.5


def test_cross_room_cache_misuse_raises():
    a, b = sh.box(0, 0, 5, 5), sh.box(0, 0, 6, 6)
    grid = SightGrid(a)
    with pytest.raises(ValueError, match="Mismatched"):
        layout.coverage(b, grid.points, [1, 2], [1.5], sight=grid)
    with pytest.raises(ValueError, match="Mismatched"):
        layout.coverage(a, grid.points[::-1], [1, 2], [1.5], sight=grid)
    assert not grid.visible(1, 2).flags.writeable
    assert not grid.visible(-10, -20).any()
