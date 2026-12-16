"""Independent height checks on architectural wall pieces prepared for Revit."""

import pytest
import shapely as sh
from shapely.affinity import rotate

from bsa.roomair.native import context


def wall(angle, holes):
    def region(x1, x2, low, high, opening=True):
        return dict(
            kind="SERVICE" if opening else "WALL",
            category="opening" if opening else "separator",
            z=low,
            h=high - low,
            p=rotate(
                sh.box(x1, -0.01 if opening else 0, x2, 0.21 if opening else 0.2),
                angle,
                origin=(0, 0),
            ),
        )

    return context(
        dict(z=0, h=3, rooms=[]),
        [region(0, 4, 0, 3, False), *(region(*cut) for cut in holes)],
    )["objects"]["WALL"]


def intervals(rows, x, angle):
    point = rotate(sh.Point(x, 0.1), angle, origin=(0, 0))
    return sorted(
        (round(r["z"], 8), round(r["z"] + r["h"], 8))
        for r in rows
        if sh.Polygon(r["rings"][0], r["rings"][1:]).contains(point)
    )


@pytest.mark.parametrize("angle", [0, -16.38, 68])
@pytest.mark.parametrize("difference", [0.001, 0.0002])
def test_independent_crowns_do_not_cut_between_ports(angle, difference):
    holes = [(0.9, 1.1, 2.164, 2.285), (1.9, 2.1, 2.168, 2.285 + difference)]
    rows = wall(angle, holes)
    assert intervals(rows, 1, angle) == [(0, 2.164), (2.285, 3)]
    assert intervals(rows, 2, angle) == [(0, 2.168), (round(2.285 + difference, 8), 3)]
    assert intervals(rows, 3, angle) == [(0, 3)]
    volume = sum(sh.Polygon(r["rings"][0], r["rings"][1:]).area * r["h"] for r in rows)
    assert volume == pytest.approx(
        4 * 3 * 0.2 - 0.204 * 0.2 * (0.121 + 0.117 + difference), abs=1e-9
    )


def test_thin_real_lintel_remains_a_hold():
    with pytest.raises(ValueError, match="thin wall"):
        wall(30, [(0.75, 1.25, 0.9, 2.15), (0.85, 1.15, 2.151, 2.32)])


def test_overlapping_cuts_have_a_common_void_only_on_their_overlap():
    rows = wall(0, [(1, 2, 0.9, 1.9), (1.5, 2.5, 1.4, 1.901)])
    assert intervals(rows, 1.2, 0) == [(0, 0.9), (1.9, 3)]
    assert intervals(rows, 1.7, 0) == [(0, 0.9), (1.901, 3)]
    assert intervals(rows, 2.2, 0) == [(0, 1.4), (1.901, 3)]
