"""Reject a cheaper airflow or reheat setting if it spoils another room."""

from copy import deepcopy
import pytest

from bsa.plant import bank_energy, bank_response, bank_zoning


def sample():
    def room(q, outside):
        return dict(flow_lps=q, duty=dict(program=dict(outdoor_lps=outside)))

    return dict(
        banks=[
            dict(
                tag="01W",
                rooms={"P": room(160, 52), "Q": room(120, 20)},
                performance=dict(plant=dict(outdoor_m3h=330)),
                trim_target={"Q": 0.7},
                seasonal_trim={"Q": dict(winter=0.15, summer=0.95)},
                network=dict(nodes={"h": dict(kind="heater", room="Q")}),
            )
        ]
    )


def test_find_the_ventilation_constraint_without_changing_the_minimum():
    design = sample()
    assert bank_energy.bottlenecks(design, {"P"}, 0.15, 5) == {"P": 165}
    assert bank_energy.bottlenecks(design, {"P"}, 0.40, 5) == {}
    assert bank_energy.bottlenecks(design, {"Q"}, 0.15, 5) == {}
    design["banks"][0]["rooms"]["Q"]["duty"]["program"]["outdoor_lps"] = 39
    assert not bank_energy.bottlenecks(design, {"P"}, 0.15, 5)
    assert bank_energy.bottlenecks(design, {"P", "Q"}, 0.15, 5) == {"P": 165, "Q": 125}
    del design["banks"][0]["rooms"]["Q"]
    assert not bank_energy.bottlenecks(design, {"P"}, 0.15, 5)


def test_only_new_powered_branches_and_keep_old_settings():
    plan = sample()
    original = deepcopy(plan)

    def change(keys, power):
        return bank_energy.winter(plan, dict(zones={"Q": dict(trim_kwh=power)}), keys)

    assert change([], 12) == change(["Q"], 0) == (None, [])
    low, keys = change(["Q"], 12)
    assert keys == ["Q"]
    bank_energy.retune(low, plan)
    settings = plan["banks"][0]["seasonal_trim"]["Q"]
    assert settings == dict(winter=0, summer=0.95)
    assert original["banks"][0]["seasonal_trim"]["Q"]["winter"] == 0.15
    settings["summer"] = 0.93
    assert low["banks"][0]["seasonal_trim"]["Q"]["summer"] == 0.95
    wrong = deepcopy(plan)
    wrong["banks"][0]["tag"] = "01E"
    with pytest.raises(ValueError, match="service groups"):
        bank_energy.retune(low, wrong)
    del plan["banks"][0]["rooms"]["Q"]
    with pytest.raises(ValueError, match="group"):
        bank_energy.retune(low, plan)


@pytest.mark.parametrize(
    "blocked,outside,selected",
    [
        (set(), 320, "fraction"),
        ({"fraction"}, 320, "minimum"),
        ({"minimum", "fraction"}, 320, "season"),
        ({"minimum"}, 320, "fraction"),
        (set(), 330, "minimum"),
        (set(), None, "minimum"),
    ],
)
def test_bounded_search_uses_the_last_qualified_controls(
    monkeypatch, tmp_path, blocked, outside, selected
):
    plan = sample()
    unchanged = deepcopy(plan)
    attempts = {}
    seen = {}
    basis = dict(
        previous_issue_sha256="x", previous={"rooms": {"g": dict(requirements=1)}}
    )

    def test(name, why, *, initial, **kwargs):
        seen[name] = initial
        attempts[name] = dict(electric_kwh=100 - len(attempts), installed_w=500)
        return dict(label=name, status="pass", zones={"Q": dict(trim_kwh=1)})

    def restore(*args, increase=None, **kwargs):
        result = deepcopy(plan)
        if increase:
            assert increase == {"P": 165}
            if outside is None:
                raise ValueError("fan pressure")
            result["banks"][0]["performance"]["plant"]["outdoor_m3h"] = outside
        return result

    def compare(_, before, after):
        bad = after["label"] in {"original", "retain", "zones"} | blocked
        return dict(review=[dict(worse=["sensitivity"])] if bad else [])

    monkeypatch.setattr("bsa.plant.bank_recovery.restore", restore)
    monkeypatch.setattr(
        bank_response,
        "predicted",
        lambda m, p, r, b: dict(r, rooms={"g": dict(key="P", requirements=2)}),
    )
    monkeypatch.setattr("bsa.plant.bank_changes.compare", compare)
    monkeypatch.setattr(bank_response, "winter_loads", lambda *a: {})
    monkeypatch.setattr(bank_zoning, "assignment", lambda *a: dict(assist=["Q"]))
    monkeypatch.setattr(
        bank_zoning, "seasonal", lambda *a: [("season", deepcopy(plan), {"Q": {}})]
    )
    monkeypatch.setattr(bank_zoning, "targeted", lambda *a: None)
    answer, record = bank_response.evaluate(
        {},
        dict(
            simulation={},
            shared_air=dict(
                electric_trim={}, step_lps=5, return_air=dict(minimum_fraction=0.15)
            ),
        ),
        [],
        tmp_path,
        basis,
        "original",
        {"original": plan},
        {"original": dict(label="original", status="fail")},
        test,
        attempts,
    )
    assert plan == unchanged and answer == selected
    detail = record["refinement"]["ventilation"]
    if outside == 320:
        assert detail["parent"] == ("season" if "minimum" in blocked else "minimum")
        assert seen["fraction"]["banks"][0]["seasonal_trim"]["Q"]["winter"] == (
            0.15 if "minimum" in blocked else 0
        )
    else:
        assert "infeasible" in detail and "fraction" not in seen
    assert not blocked.intersection(record["eligible"])
