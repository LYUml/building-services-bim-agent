"""Independent dominance checks on raw coordinates and on joint designs."""

from itertools import product
from math import inf, nan, nextafter
from random import Random
from types import SimpleNamespace

import pytest

from bsa.mep_design.rank import front
from bsa.optimization.search import Frontier
from bsa.optimization.tradeoffs import Pareto


def _oracle(points):
    keep = []
    for i, p in enumerate(points):
        for q in points:
            differences = [x - y for x, y in zip(p, q, strict=True)]
            if min(differences) >= 0 and max(differences) > 0:
                break
        else:
            keep.append(i)
    return sorted(keep, key=points.__getitem__)


def _check(points):
    result = Pareto()
    for i, point in enumerate(points):
        result.add(point, i)
    assert list(result.rows()) == _oracle(points)


def test_every_subset_of_three_binary_objectives_with_ties():
    cube = list(product((-1, 1), repeat=3))
    for mask in range(1 << len(cube)):
        subset = [p for i, p in enumerate(cube) if mask & (1 << i)]
        _check(subset + subset[::-1])


@pytest.mark.parametrize("width", [1, 2, 3, 4, 6])
def test_shuffled_ties_constant_objectives_and_partial_prefixes(width):
    rng = Random(173)
    for _ in range(20):
        data = [tuple(rng.randrange(-3, 4) for _ in range(width)) for _ in range(25)]
        data.extend(data[:5])
        rng.shuffle(data)
        _check(data)
        _check([(0,) + p for p in data])


def test_repeated_queries_and_exact_close_values():
    p = Pareto()
    p.add((1, 2, 1), "high")
    assert list(p.rows()) == ["high"]
    for name in ("low", "tied"):
        p.add((1, 2, nextafter(1, 0)), name)
    p.add((1, 1, 1), "trade")
    assert list(p.rows()) == ["trade", "low", "tied"]
    p.add((0, 1, 0), "dominant")
    assert list(p.rows()) == ["dominant"]


@pytest.mark.parametrize("invalid", [(), (1,), (1, 2, 3), (1, inf), (1, -inf), (nan, 0),
                                      (True, 2), ("1", 2), (1, None)])
def test_reject_invalid_observation_without_changing_front(invalid):
    p = Pareto()
    p.add((1, 1), "original")
    with pytest.raises(ValueError):
        p.add(invalid, "invalid")
    assert list(p.rows()) == ["original"]


def test_payload_specific_ordering_is_separate_from_dominance():
    points = [(2, 3), (1, 4), (2, 3), (3, 3), (4, 1), (2, 4), (1, 4)]
    expected = _oracle(points)
    for order in (range(len(points)), reversed(range(len(points)))):
        designs = []
        search = Frontier()
        for i in order:
            p = points[i]
            designs.append(SimpleNamespace(lcc=p[0], kwh=p[1], ids=(i,)))
            search.add(p, dict(score=sum(p), id=i))
        assert [r.ids[0] for r in front(designs)] == expected
        assert [r["id"] for r in search.ranked()] == sorted(expected)


def test_four_goals_require_one_common_witness_and_inclusive_thresholds():
    # Each coordinate separately can be beaten. The first query is strictly
    # inside the trade-off, the second matches a previous tail exactly.
    points = [(i, i % 3, i, 39 - i) for i in range(40)]
    points += [(40, 2, 8, nextafter(31., 0)), (41, 0, 9, 30)]
    points += [points[7], points[8], points[-2], (0, 0, 0, 40)]
    for seed in range(4):
        Random(seed).shuffle(points)
        _check(points)


def test_block_boundaries_large_ties_and_incremental_insertion():
    # Every original point sums to the same value. Increasing only its
    # first coordinate creates a dominated point with an identical tail.
    n = 1051
    base = [(i, 0., i % 17, i % 5, n - i - i % 17 - i % 5) for i in range(n)]
    tied = [base[k] for k in (0, 7, 8, 15, 511, 512, 1023, 1024, n - 1)]
    worse = [(x + n, *rest) for x, *rest in base]
    for seed in range(2):
        entries = base + tied + worse
        Random(seed).shuffle(entries)
        expected = [i for i in sorted(range(len(entries)), key=entries.__getitem__) if entries[i][0] < n]
        front = Pareto()
        for i, point in enumerate(entries):
            front.add(point, i)
        assert list(front.rows()) == expected
        assert list(front.rows()) == expected
        front.add((-1, 0., -1, -1, -n), "better")
        assert list(front.rows()) == ["better"]


def test_many_goals_retain_shuffled_front_with_small_tie_domains():
    rng = Random(731)
    for width in (4, 5, 9):
        points = [tuple(rng.randrange(-2, 3) for _ in range(width)) for _ in range(150)]
        points += points[::6]
        rng.shuffle(points)
        _check(points)
        # A constant leading goal tests weak equality in the discarded axis.
        _check([(-0.0,) + p for p in points])
