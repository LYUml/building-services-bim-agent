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
