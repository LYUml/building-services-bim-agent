"""Peak heat, branch permissions and prior room identities during an occupancy change."""

from copy import deepcopy

import pytest
from bsa.plant import bank_zoning as zoning, banks, bank_feedback, bank_response


@pytest.mark.parametrize("solution", ["zones", "reset", None])
def test_prevent_a_thermal_pass_overriding_a_route_loss(
    monkeypatch, tmp_path, solution
):
    base = dict(banks=[dict(tag="X", rooms={})], kind="original")
    b = dict(
        shared_air={"step_lps": 5, "electric_trim": {}}, simulation={"epw_sha256": "s"}
    )
    basis = dict(previous={}, previous_issue_sha256="p")
    seen = []

    def run(path, *args):
        seen.append(path.name)
        return dict(
            label=path.name,
            status="fail" if path.name == "retain" else "pass",
            zones={},
        )

    def compare(sha, before, after):
        return dict(
            effects={"x": dict(changed=["unit"])},
            review=[]
            if after["label"] == solution
            else [dict(worse=["reach_fraction"])],
        )

    monkeypatch.setattr(bank_feedback.bank_annual, "run", run)
    monkeypatch.setattr(
        bank_feedback,
        "decision",
        lambda p, r: dict(status=r["status"], electric_kwh=1, installed_w=0),
    )
    monkeypatch.setattr(bank_response, "predicted", lambda m, c, r, b: r)
    monkeypatch.setattr("bsa.plant.bank_changes.compare", compare)
    monkeypatch.setattr(
        "bsa.plant.bank_recovery.restore",
        lambda *a, **kw: dict(deepcopy(base), kind="zones" if kw else "retain"),
    )
    monkeypatch.setattr(
        "bsa.plant.bank_plan.plan", lambda *a, **kw: dict(deepcopy(base), kind="reset")
    )
    monkeypatch.setattr(zoning, "assignment", lambda *a: dict(assist=["Y"]))
    monkeypatch.setattr(zoning, "seasonal", lambda *a: iter(()))
    monkeypatch.setattr(zoning.bank_season, "propose", lambda *a: None)
    result, record = bank_feedback.compare(
        {"zones": []}, b, [], base, tmp_path / "study", basis=basis
    )
    assert (result and result["kind"]) == record["selected"] == solution
    assert record["status"] == ("selected" if solution else "hold")
    assert seen == ["original", "retain", "zones"] + (
        [] if solution == "zones" else ["reset"]
    )
    assert record["revision_trials"]["route_first"]
    assert record["revision_trials"]["trials"]["original"]["regressions"]
    assert record["rollback"] == {"previous_issue_sha256": "p"}


def air(each=500):
    return dict(
        rho=1.2,
        cp=1006,
        heat_c=23,
        cool_c=24,
        heat_supply_c=34,
        peak_tolerance_k=1,
        electric_trim=dict(
            source="fixture",
            basis="assumption",
            size_m=[0.37, 0.3, 0.32],
            each_w=each,
            loss_pa=8,
            min_ms=1.5,
            straight_diameters=1,
            max_outlet_c=34,
        ),
    )


def rooms():
    return dict(A=dict(flow_lps=100, count=1), B=dict(flow_lps=200, count=2))


def test_bound_peak_by_physical_emitter_count_and_temperature():
    requests = dict(A=28, B=32)
    case = rooms()
    base = deepcopy(case)
    ok = zoning.heat_balance(requests, case, {"B"}, air())
    assert ok["supply_c"] == 28 and ok["outlet_c"] == requests
    assert ok["branch_w"] == pytest.approx(dict(B=2 * 120.72 * 4))
    assert ok["deviation_k"] == 0
    assert case == base
    with pytest.raises(ValueError, match="cannot recover"):
        zoning.heat_balance(requests, case, {"A"}, air())
    with pytest.raises(ValueError, match="cannot recover"):
        zoning.heat_balance(requests, case, {"B"}, air(200))
    with pytest.raises(ValueError, match="cannot recover"):
        zoning.heat_balance(dict(A=28, B=36), case, {"B"}, air(1500))
    with pytest.raises(ValueError, match="supply limit"):
        zoning.heat_balance(dict(A=35, B=35), case, {"B"}, air())
    with pytest.raises(ValueError, match="duties"):
        zoning.heat_balance(requests, case, {"missing"}, air())


def test_partial_reheat_keeps_full_thermal_and_cooling_tests():
    case = rooms()
    config = air(300)
    b = {"loads": {"margin": 1.1}}
    for k, r in case.items():
        c = r["flow_lps"] * 1.2 * 1.006
        r["duty"] = dict(
            heating_w=c * (5 if k == "A" else 9) / 1.1, sensible_w=8 * c / 1.1
        )
    with pytest.raises(ValueError, match="common supply"):
        banks.controls(case, b, config)
    result = banks.controls(case, b, config, assisted={"B"})
    for key in ("peak", "design"):
        h = result[key]["heating"]
        assert h["deviation_k"] <= 1 and h["branch_w"]["B"] == pytest.approx(600)
        assert h["room_c"]["A"] > 23 > h["room_c"]["B"]
    case["B"]["duty"]["sensible_w"] *= 2
    with pytest.raises(ValueError, match="common supply"):
        banks.controls(case, b, config, assisted={"B"})


def test_bind_reordered_keys_and_preserve_unaffected_banks():
    before = {
        "rooms": {
            guid: dict(
                unit=owner,
                key="old-" + guid,
                requirements={"people": 2},
                control=dict(reset="warmest", trim=trim),
            )
            for guid, owner, trim in (
                ("a", "AH1", None),
                ("b", "AH1", None),
                ("c", "AH1", 0.4),
                ("d", "AH2", None),
            )
        }
    }
    after = deepcopy(before)
    for guid, r in after["rooms"].items():
        r["key"] = "new-" + guid
    assert zoning.assignment(before, after) is None
    after["rooms"]["a"].update(unit="AH2", requirements={"people": 4})
    record = zoning.assignment(before, after)
    assert record["owners"] == {
        "new-a": "AH1",
        "new-b": "AH1",
        "new-c": "AH1",
        "new-d": "AH2",
    }
    assert record["assist"] == ["new-b"]
    del after["rooms"]["b"]
    with pytest.raises(ValueError, match="Different rooms"):
        zoning.assignment(before, after)


def test_local_reset_uses_measured_reversals_and_does_not_erase_other_settings(
    monkeypatch, tmp_path
):
    unit = dict(
        rooms={"A": {}, "B": {}},
        trim_target={"A": 0.7, "B": 0.7},
        seasonal_trim={"B": dict(winter=0.1, summer=0.9)},
        network=dict(nodes={k: dict(room=k, kind="heater") for k in "AB"}),
    )
    plan = dict(banks=[unit])
    old = deepcopy(plan)
    sim = dict(summer_clo=0.6, winter_clo=1)
    monkeypatch.setattr(
        zoning.bank_season, "propose", lambda *args: (None, dict(A=1, B=2))
    )
    options = list(zoning.seasonal(plan, None, tmp_path, sim, ["A"]))
    assert options
    for name, variant, evidence in options:
        assert evidence == dict(A=1)
        settings = variant["banks"][0]["seasonal_trim"]
        assert settings["B"] == unit["seasonal_trim"]["B"]
        assert 0 <= settings["A"]["winter"] < 0.7 < settings["A"]["summer"] <= 1
    assert plan == old
    state = dict(rooms={"x": dict(key="A"), "y": dict(key="B")})
    bad = [dict(guid="x", worse=["sensitivity"]), dict(guid="y", worse=["available_m"])]
    seed = options[0][1]
    changed = zoning.targeted(seed, state, bad, {"A": 1, "B": 2})
    assert changed["banks"][0]["seasonal_trim"] == dict(
        A=dict(winter=0.15, summer=0.95), B=dict(winter=0.1, summer=0.9)
    )
    assert seed["banks"][0]["seasonal_trim"]["A"]["summer"] == 0.85
    assert zoning.targeted(seed, state, bad, {"A": 1}) is None
    assert zoning.targeted(seed, state, bad[1:], {"A": 1, "B": 2}) is None
    assert not list(zoning.seasonal(plan, None, tmp_path, sim, ["C"]))
    assert not list(
        zoning.seasonal(plan, None, tmp_path, dict(sim, winter_clo=0.5), ["A"])
    )
