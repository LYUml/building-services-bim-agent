"""Independent closest-point checks and physical service planning regressions."""

from copy import deepcopy
from itertools import product
from math import dist, sqrt
import random
from hashlib import sha256
import json
from pathlib import Path

import pytest

from bsa.plant import banks, interference as geometry, native, segment


def test_upstream_revision_and_license():
    folder = Path(segment.__file__).parent
    pin = json.loads((folder / "geometric_tools.json").read_bytes())
    assert (
        len(pin["revision"]) == 40
        and len(pin["sha256"]["GTE/Mathematics/DistSegmentSegment.h"]) == 64
    )
    assert (
        pin["sha256"]["https://www.boost.org/LICENSE_1_0.txt"]
        == sha256((folder / "geometric_tools.LICENSE").read_bytes()).hexdigest()
    )
    assert "ComputeRobust" in pin["modifications"]


def segment_distance(p, q, r, s):
    u, v = segment.parameters(p, q, r, s)
    assert 0 <= u <= 1 and 0 <= v <= 1
    return dist(segment.point(p, q, u), segment.point(r, s, v))


def test_closest_against_stationarity_and_endpoint_projection():
    # Independent reference. Minimise separately on four edges, then test
    # the unconstrained 2D normal equations if nonsingular.
    import numpy as np

    rng = random.Random(2103)
    for _ in range(320):
        p, q, r, s = (
            np.array([rng.uniform(-10, 10) for _ in range(3)]) for _ in range(4)
        )
        a, b, w = q - p, s - r, p - r
        matrix = np.stack((a, -b), axis=1)
        trial = np.linalg.lstsq(matrix, -w, rcond=None)[0]
        values = (
            [np.linalg.norm(matrix @ trial + w)]
            if np.all((trial >= 0) & (trial <= 1))
            else []
        )
        for start, vec, x in ((p, a, r), (p, a, s), (r, b, p), (r, b, q)):
            t = np.clip((x - start) @ vec / (vec @ vec), 0, 1)
            values.append(dist(start + t * vec, x))
        assert segment_distance(p, q, r, s) == pytest.approx(min(values), abs=1e-9)


def test_collapsed_and_near_parallel():
    a, b, p = (0, 0, 0), (10, 0, 0), (4, 2, 0)
    assert segment_distance(a, a, p, p) == pytest.approx(sqrt(20))
    assert segment_distance(a, b, p, p) == segment_distance(p, p, a, b) == 2
    assert segment_distance(a, b, (2, 1, 0), (8, 1 + 1e-9, 0)) == pytest.approx(1)
    assert segment_distance(a, b, (8, 1, 0), (2, 1, 0)) == pytest.approx(1)


def run(start, end, mm=100):
    return geometry.Run.make("D", 1, "Duct", start, end, mm)


@pytest.mark.parametrize("reverse_a,reverse_b", list(product([False, True], repeat=2)))
def test_steep_run_rectangular_and_parallel_overlap(reverse_a, reverse_b):
    left = [(-1, 0, 2), (1, 0, 2)]
    if reverse_a:
        left.reverse()
    a = run(*left)
    for right in [
        [(0, -1, 1.97), (0, 1, 2.05)],
        [(0, 0.03, 1), (0, 0.03, 3)],
        [(-0.5, 0.05, 2), (0.5, 0.05, 2)],
        [(0.9, 0.025, 2), (1.5, 0.025, 2)],
    ]:
        if reverse_b:
            right.reverse()
        b = run(*right)
        [hit] = geometry.examine([a, b])
        assert min(a.inset(hit["witness_m"]), b.inset(hit["witness_m"])) > 0
        assert hit["inset_mm"] > 0
    [hit] = geometry.examine([a, a])
    assert hit["element_ids"] == [1, 1]


def test_end_cap_tangency_vertical_separation_and_bad_input():
    a = run((-1, 0, 0), (1, 0, 0))
    for b in [
        run((1, 0, 0), (2, 0, 0)),
        run((1.02, 0, 0), (2, 0, 0)),
        run((0, -1, 0.1), (0, 1, 0.1)),
        run((0, -1, 1), (0, 1, 1)),
    ]:
        assert not geometry.examine([a, b])
    for p, q, d in [
        ((0, 0, 0), (0, 0, 0), 100),
        ((0, 0, float("nan")), (1, 0, 0), 100),
        ((0, 0, 0), (1, 0, 0), -1),
    ]:
        with pytest.raises(ValueError):
            run(p, q, d)


def test_reopened_marks_can_be_absent_or_repeated():
    duct = dict(
        native_class="Duct",
        id=4,
        mark=None,
        axis_m=[[0, 0, 0], [1, 0, 0]],
        length_m=1,
        connectors=[dict(shape="Rectangular")] * 2,
        width_mm=400,
        height_mm=160,
    )
    pipe = dict(
        native_class="Pipe",
        id=5,
        mark=None,
        axis_m=[[0.5, -0.5, 0.08], [0.5, 0.5, 0.08]],
        length_m=1,
        connectors=[dict(shape="Round")] * 2,
        diameter_mm=20,
    )
    items = [
        duct,
        pipe,
        dict(pipe, id=6, native_class="FlexPipe"),
        dict(duct, id=7, height_mm=None),
        dict(duct, id=8, length_m=1.1),
        dict(pipe, id=9, axis_m=pipe["axis_m"] + [[1, 1, 1]]),
    ]
    saved = deepcopy(items)
    result = geometry.native(items)
    assert items == saved and result["checked"] == 2
    assert [r["element_id"] for r in result["skipped"]] == [6, 7, 8, 9]
    [hit] = result["overlaps"]
    assert sorted(hit["element_ids"]) == [4, 5]
    pipe["axis_m"] = [[0.5, -0.5, 0.095], [0.5, 0.5, 0.095]]
    assert not geometry.native(items)["overlaps"]


def test_intersection_prevents_launch(tmp_path):
    graph = dict(
        ducts={"D": dict(start=[0, 0, 0], end=[1, 0, 0], mm=100)},
        services=dict(
            pipes={
                "P": dict(
                    start=[0.5, -1, 0.06], end=[0.5, 1, 0.06], od_mm=26, nominal_mm=20
                )
            }
        ),
    )
    with pytest.raises(ValueError, match="Straight service clash"):
        native.author({}, {}, graph, tmp_path, None, None)
    assert not list(tmp_path.iterdir())


def branch(tag, room, y, volume):
    name = "D" + tag
    network = dict(
        nodes={},
        ducts={
            name: dict(a="L" + tag, b="R" + tag, mm=100, start=[0, y, 3], end=[3, y, 3])
        },
    )
    return [
        dict(
            network=network,
            unit=tag,
            sign=1,
            rooms={room: {}},
            metrics=dict(q=volume, equipment=30, fan_w=10, area=1, length=3),
        )
    ]


def test_backtrack_earlier_network_and_preserve_stable_ones():
    a, b = branch("A", "north", 0, 10), branch("B", "north", 0.5, 11)
    c = branch("C", "east", 0.02, 7)
    d = branch("D", "south", 2, 9)
    groups = [[a, b], [c], [d]]
    saved = deepcopy(groups)
    plans, audit = banks.coordinate(groups, dict(clearance_m=0.01))
    assert plans == [b, c, d] and groups == saved
    assert "clash" in audit["cause"] and audit["before_metrics"][0] == 26
    assert banks.rank([x for group in plans for x in group])[0] == 27
    assert audit["before"][0][0]["unit"] == "A" and audit["after"][0][0]["unit"] == "B"
    assert audit["before"][2] == audit["after"][2]
    assert banks.coordinate([[b], [c], [d]], dict(clearance_m=0.01)) == (
        [b, c, d],
        None,
    )
    with pytest.raises(ValueError, match="No compatible"):
        banks.coordinate([[a], [c], [d]], dict(clearance_m=0.01))
