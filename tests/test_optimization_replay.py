"""The same pure traversal checks saved decisions and new observations."""

from copy import deepcopy
from math import inf, nan
from types import SimpleNamespace

import pytest

from bsa.optimization import decision, solve
from bsa.optimization.search import replay


def _case(method="adaptive", limit=7):
    model = SimpleNamespace(variables=dict(option=list("01234"), second=list("ab")),
                            units=dict(benefit="points", expense="coins"), baseline=dict(option="2", second="a"))
    policy = dict(
        search=dict(method=method, max_evaluations=limit), source="Synthetic decisions",
        objectives=dict(benefit=dict(sense="max", unit="points", weight=1, scale=1)),
        constraints=[dict(metric="expense", unit="coins", op="<=", value=2, source="Budget"),
                     dict(metric="benefit", unit="points", op=">=", value=1, source="Minimum gain")],
    )

    def observe(uid, choices):
        n = int(choices["option"])
        return dict(metrics=dict(benefit=n, expense=5 - n), details={},
                    failures=["unavailable"] if choices["second"] == "a" else [])

    result = solve(policy, model, observe)
    return policy, model, result


@pytest.mark.parametrize(("method", "limit"), [("exact", 10), ("adaptive", 1), ("adaptive", 7),
                                              ("adaptive", 10), ("factored", 10)])
def test_replay_recomputes_decisions_without_calling_an_engine(method, limit):
    policy, model, result = _case(method, limit)
    snapshot = deepcopy(result)
    assert replay(policy, model, result["candidates"]) == {
        key: value for key, value in result.items() if key != "candidates"
    }
    assert snapshot == result
    ledger = dict(result, policy=policy, evaluator="example", inputs={}, schema="bsa.optimization-result/1")
    assert decision._history(ledger).units == model.units
    ledger["search_complete"] = int(result["search_complete"])
    with pytest.raises(ValueError, match="history"):
        decision._history(ledger)


@pytest.mark.parametrize("damage", [
    lambda r: r.pop("score"), lambda r: r.update(score=int(r["score"])),
    lambda r: r.update(score=r["score"] + 1), lambda r: r.update(feasible=int(r["feasible"])),
    lambda r: r.update(parent="forged"), lambda r: r.update(id="wrong"),
    lambda r: r.update(extra=False), lambda r: r["choices"].update(option="3"),
    lambda r: r["metrics"].pop("expense"), lambda r: r["metrics"].update(extra=1),
    lambda r: r["metrics"].update(benefit=3), lambda r: r["metrics"].update(expense=True),
    lambda r: r["metrics"].update(expense=inf), lambda r: r["metrics"].update(benefit=nan),
    lambda r: r["failures"].reverse(), lambda r: r["failures"].pop(),
    lambda r: r["failures"].insert(0, ""), lambda r: r.update(failures=None),
])
def test_replay_rejects_altered_history_and_invalid_observations(damage):
    policy, model, result = _case()
    rows = result["candidates"]
    damage(rows[0])
    with pytest.raises(ValueError):
        replay(policy, model, rows)


def test_replay_rejects_negative_zero_changed_units_or_missing_trials():
    policy, model, result = _case("exact", 10)
    rows = result["candidates"]
    zero = next(row for row in rows if row["score"] == 0)
    zero["score"] = -0.0
    with pytest.raises(ValueError, match="history"):
        replay(policy, model, rows)
    zero["score"] = 0.0
    for wrong in (rows[:-1], rows + [zero], rows[::-1]):
        with pytest.raises(ValueError):
            replay(policy, model, wrong)
    model.units["expense"] = "tokens"
    with pytest.raises(ValueError, match="unit"):
        replay(policy, model, rows)
