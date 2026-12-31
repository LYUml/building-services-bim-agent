"""Physical controls, failure detection and bounded unmodified-room protection."""

from copy import deepcopy
import pytest
from types import SimpleNamespace
from bsa.plant import bank_control, bank_response, bank_feedback, bank_season
from bsa.plant.issue import save, digest


def test_common_reset_and_local_heat_are_distinct_from_glazing(monkeypatch):
    from bsa.roomair import _revit as host
    from bsa.plant import native

    request = "Control AH17 Oct-Apr upper request 85.0% of band"
    controls = {
        "L": "Heat trim Oct-Apr 21.05 C / May-Sep 21.85 C / " + request,
        "R": request,
    }

    def room(key):
        def parameter(name):
            return SimpleNamespace(
                AsString=lambda: "Office"
                if name == "name"
                else "People 3 || " + controls[key]
            )

        return SimpleNamespace(Number=key, Area=100, get_Parameter=parameter)

    collection = SimpleNamespace(
        WhereElementIsNotElementType=lambda: [room(k) for k in controls]
    )
    db = SimpleNamespace(
        FilteredElementCollector=lambda d: SimpleNamespace(
            OfCategory=lambda c: collection
        ),
        BuiltInCategory=SimpleNamespace(OST_Rooms=1),
        DirectShape=2,
    )
    for k, v in dict(
        DB=db,
        BIP=SimpleNamespace(ROOM_NAME="name", ALL_MODEL_INSTANCE_COMMENTS="comments"),
        JOB=dict(levels=[]),
        collect=lambda d, c: [],
    ).items():
        monkeypatch.setattr(host, k, v, raising=False)
    result = host.room_check(None)
    assert result["control"] == controls and not result["solar_targets"]
    plan = dict(
        levels=[dict(boundaries=[dict(key=k, control=v) for k, v in controls.items()])]
    )
    native.room_controls(plan, dict(survey=result))
    del result["control"]["R"]
    with pytest.raises(ValueError, match="differ at R"):
        native.room_controls(plan, dict(survey=result))
    controls["R"] += " || " + request
    with pytest.raises(ValueError, match="Repeated room control"):
        host.room_check(None)


def network():
    return dict(
        banks=[
            dict(
                tag="1",
                rooms={"Z": {}, "Q": {}},
                reset="warmest",
                trim_target={"Z": 0.7},
                seasonal_trim={"Z": dict(winter=0.15, summer=0.85)},
                network=dict(nodes={"H": dict(kind="heater", room="Z")}),
            ),
            dict(tag="2", rooms={"Other": {}}, reset="centre"),
        ]
    )


def test_isolated_trials_preserve_local_and_remote_bounds(tmp_path):
    plan = network()
    trials = dict(bank_response.variants(plan, {"Q": {}}))
    assert list(trials) == ["limit", "lower", "joint"]
    assert [v["banks"][0]["winter_limit"] for v in trials.values()] == [0.85, 0.8, 0.85]
    assert [v["banks"][0]["seasonal_trim"]["Z"]["winter"] for v in trials.values()] == [
        0.15,
        0.15,
        0.05,
    ]
    for trial in trials.values():
        assert trial["banks"][1] == network()["banks"][1]
        bank_season.validate(trial["banks"][0])
    path = tmp_path / "source.json"
    save(path, trials["joint"])
    expected = digest(path)
    bank_feedback.check_trial(path, trials["joint"], expected)
    trials["joint"]["banks"][0]["seasonal_trim"]["Z"]["winter"] = 0.1
    with pytest.raises(ValueError, match="Trial inputs"):
        bank_feedback.check_trial(path, trials["joint"], expected)
    assert trials["limit"]["banks"][0]["seasonal_trim"]["Z"]["winter"] == 0.15
    assert plan == network()
    assert not list(bank_response.variants(plan, {}))


@pytest.mark.parametrize("bad", [0, -0.1, 0.9, 1, float("nan"), True, None])
def test_check_limits_and_preserve_unmodified_months(bad):
    unit = network()["banks"][0]
    code = bank_control.upper_request(dict(unit, winter_limit=0.85), "Z", 21, 23)
    assert code[1] == bank_control.upper_request(unit, "Z", 21, 23)[0]
    assert "22.80000000" in code[1] and "22.70000000" in code[3]
    with pytest.raises(ValueError):
        bank_control.upper_request(dict(unit, winter_limit=bad), "Z", 21, 23)
    with pytest.raises(ValueError):
        bank_control.upper_request(
            dict(unit, winter_limit=0.85, reset="centre"), "Z", 21, 23
        )


def test_null_survey_is_only_valid_without_room_controls():
    from bsa.plant.native import room_controls

    plan = dict(levels=[dict(boundaries=[dict(key="R", control="Control A")])])
    room_controls({}, {"survey": None})
    room_controls(plan, {"survey": {"control": {"R": "Control A"}}})
    for observed in (None, {}, {"control": {"R": "other"}}):
        with pytest.raises(ValueError, match="controls differ at R"):
            room_controls(plan, {"survey": observed})
    with pytest.raises(ValueError, match="controls differ at R"):
        room_controls({}, {"survey": {"control": {"R": "extra"}}})


@pytest.mark.parametrize("recover", [True, False])
def test_never_buy_energy_savings_by_harming_an_unchanged_room(
    monkeypatch, tmp_path, recover
):
    original = network()
    candidates = {"small": original}
    accepted = {"small": {"status": "pass", "label": "small"}}
    attempts = {"small": dict(electric_kwh=70, installed_w=100)}
    monkeypatch.setattr("bsa.plant.bank_recovery.restore", lambda *a: deepcopy(original))
    monkeypatch.setattr(bank_response, "winter_loads", lambda *a: {"Q": {}})
    monkeypatch.setattr(bank_response, "predicted", lambda m, c, r, b: r)

    def compare(sha, old, new):
        return dict(
            review=[]
            if recover and new["label"] in ("limit", "lower", "joint")
            else [{"guid": "Q"}]
        )

    monkeypatch.setattr("bsa.plant.bank_changes.compare", compare)

    def test(name, reason, initial, **kw):
        attempts[name] = dict(
            electric_kwh={"retain": 80, "joint": 75, "limit": 86, "lower": 83}[name],
            installed_w=100,
        )
        return dict(status="fail" if name == "joint" else "pass", label=name)

    name, rec = bank_response.evaluate(
        {},
        dict(simulation={}),
        [],
        tmp_path,
        dict(previous={}, previous_issue_sha256="g"),
        "small",
        candidates,
        accepted,
        test,
        attempts,
    )
    assert name == ("lower" if recover else None)
    assert rec["eligible"] == (["limit", "lower"] if recover else [])
    assert (
        rec["trials"]["joint"]["status"] == "fail"
        and rec["trials"]["small"]["regressions"]
    )
    assert original == network()
