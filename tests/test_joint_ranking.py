"""Compare cash decisions to direct opportunity losses on all admissible pairs."""

from itertools import permutations
from math import inf, nan
from random import Random
from types import SimpleNamespace

import pytest

from bsa.lifecycle.choice import regret
from bsa.mep_design.rank import rank, tie_counts


def _row(uid, reference, other, kwh, capital, feeds=(1, 1, 1)):
    return SimpleNamespace(uid=uid, ids=(uid, "water", "power"), feeds=feeds,
                           prices={"base": reference, "other": other}, lcc=reference, kwh=kwh,
                           capital=capital, weighted=reference + 2 * kwh)


def _rank(rows, criterion="minimax_regret"):
    return rank(SimpleNamespace(eligible=rows, policy=dict(criterion=criterion),
                                book=SimpleNamespace(scenarios=["base", "other"])))


def test_regret_and_capital_winners_can_be_dominated_in_reference_cost_and_energy():
    rows = [_row("a", 0, 10, 1, 9), _row("b", 3, 3, 2, 6),
            _row("c", 10, 0, 3, 1), _row("d", 3, 3, 2, 6)]
    for order in permutations(rows):
        result = _rank(order)
        assert result["selected"] == "b"
        assert result["pareto_ids"] == ["a"]
        assert result["winners"]["capital"] == "c"
        assert result["best_by_feeds"] == {"1/1/1": "b"}
        finance = regret({r.uid: r.prices for r in order})
        assert finance["minimax_ids"] == ["b", "d"]
        assert finance["minimax_regret"] == 3


def test_near_ties_do_not_change_exact_ranking():
    rows = [_row("a", 1 + 1e-9, 4, 1, 1), _row("b", 1, 4, 1, 2)]
    result = _rank(rows, "weighted")
    assert result["selected"] == "b"
    assert result["pareto_ids"] == ["b"]
    ties = tie_counts({r.uid: r for r in rows}, result["winners"])
    assert ties["weighted"] == ties["lcc.base"] == 2
    assert ties["capital"] == 1


def test_against_full_loss_matrix_and_ordered_service_ties():
    rng = Random(451)
    for _ in range(20):
        rows = [_row(str(i), rng.randrange(-2, 6), rng.randrange(7), rng.randrange(4),
                     rng.randrange(3), (rng.randint(1, 2), 1, 1)) for i in range(24)]
        rng.shuffle(rows)
        loss = {r.uid: max(r.prices[k] - other.prices[k] for other in rows for k in r.prices)
                for r in rows}
        finance = regret({r.uid: r.prices for r in rows})
        assert finance["worst_by_id"] == loss
        for k in ("base", "other"):
            low = min(r.prices[k] for r in rows)
            assert finance["minimizing_ids"][k] == sorted(r.uid for r in rows if r.prices[k] == low)
        for criterion in ("weighted", "capital", "electricity", "minimax_regret"):
            def order(r):
                value = {"weighted": r.weighted, "capital": r.capital,
                         "electricity": r.kwh, "minimax_regret": loss[r.uid]}[criterion]
                return value, r.lcc, r.kwh, r.capital, r.ids

            result = _rank(rows, criterion)
            assert result["selected"] == min(rows, key=order).uid
            assert result["best_cost"] == finance["minimum_cost"]
            for feed in {r.feeds for r in rows}:
                winner = min((r for r in rows if r.feeds == feed), key=order)
                assert result["best_by_feeds"]["/".join(map(str, feed))] == winner.uid


@pytest.mark.parametrize("prices", [{}, {"base": 3}, {"base": 1, "other": 2, "extra": 0},
                                    {"base": 2, "other": nan}, {"base": inf, "other": 0},
                                    {"base": 1, "other": False}])
def test_invalid_case_even_on_a_dominated_alternative_aborts(prices):
    rows = [_row("a", 1, 2, 1, 1), _row("b", 9, 9, 9, 9)]
    rows[-1].prices = prices
    with pytest.raises(ValueError):
        _rank(rows)
    with pytest.raises(ValueError):
        regret({r.uid: r.prices for r in rows})
