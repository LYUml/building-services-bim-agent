"""Source selection, saturation recovery and host evidence."""

from copy import deepcopy
import json

import numpy as np
import pytest

from bsa.plant import (
    bank_contact,
    bank_control,
    bank_feedback,
    bank_annual,
    bank_issue,
    bank_response,
    bank_sheet,
    banks,
    native,
    system_choice,
)
from bsa.split_system import ifc_survey, indoor_height
from test_system_choice import system, inputs
from test_shared_annual import spec, model, response


def mounting(h=2.7):
    m, report, u = system()
    b = dict(inputs(), devices=[["FDXM25F9"], ["FDXM60F9"]])
    m["zones"] = [dict(id="room", key="Z002", h=h)]
    report["issues"] = []
    report["rooms"]["guid-a"]["candidate_axes"] = 17
    system_choice.screen_height(m, b, report)
    return m, b, report, u


def test_compatible_equipment_can_trigger_shared_choice_even_with_installation_axes():
    m, b, report, unit = mounting()
    assert system_choice.allowed(report)
    (item,) = report["issues"]
    assert item["key"] == "Z002" and item["margin_mm"] == -20
    assert item["field_verified"] is False
    system_choice.bind(m["ifc_scope"], report, b)
    system_choice.check(m, [unit])
    summary = system_choice.summary(m)["system_choice"]
    assert summary["height_failures"] == 1 and summary["no_direct_axis"] == 0
    texts = []
    checks = []
    system_choice.pages(
        m,
        dict(banks=[unit]),
        lambda *s: texts.extend(s),
        lambda x, y, t, *args: texts.append(t),
        lambda y, cols, fields, *args: texts.extend(fields),
        checks,
    )
    assert "Why the indoor units could not fit" in checks
    assert indoor_height.GUIDE in texts and "-20.0" in texts
    m["zones"][0]["h"] += 0.2
    with pytest.raises(ValueError, match="room height"):
        system_choice.check(m, [unit])


def test_do_not_change_on_missing_product_height_or_unresolved_use():
    m, b, report, _ = mounting(2.72)
    assert not system_choice.allowed(report)
    m["zones"][0]["h"] = 2.6
    b["devices"].append(["other"])
    system_choice.screen_height(m, b, report)
    assert not system_choice.allowed(report)
    _, _, report, _ = mounting()
    report["issues"].append(dict(code="room_use"))
    assert not system_choice.allowed(report)


@pytest.mark.parametrize("fault", ["product", "repeat", "key", "height", "source"])
def test_refuse_a_forged_switch(fault):
    m, b, report, _ = mounting()
    q = report["issues"][0]
    match fault:
        case "product":
            q["products"] = ["other"]
        case "repeat":
            report["issues"].append(q)
        case "key":
            q["key"] = "Z004"
        case "height":
            q["room_height_mm"] += 20
        case "source":
            q["source_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="mounting"):
        system_choice.bind(m["ifc_scope"], report, b)


@pytest.mark.parametrize(
    "field",
    [
        "ground_study",
        "ceiling_study",
        "partition_study",
        "sanitary_exhaust",
        "control_study",
    ],
)
def test_height_switch_cannot_discard_a_project_study(field, monkeypatch):
    m, b, report, _ = mounting()
    b["ifc"] = {}
    area = (
        b
        if field == "control_study"
        else b["split"]
        if field == "sanitary_exhaust"
        else b["ifc"]
    )
    area[field] = {}
    monkeypatch.setattr(ifc_survey, "schedule", lambda *_: (None, report))
    with pytest.raises(ValueError, match="Reconcile"):
        system_choice.alternative({}, b)


def test_authorised_contact_before_capacity_checks_and_fan():
    m, b = model(), spec()
    assert b["shared_air"]["coil_bypass"] is True
    plan = banks.plan(m, b, ["a", "b"])
    copy = deepcopy(plan)
    corrected = bank_contact.activate(plan)
    assert copy == plan
    unit = corrected["banks"][0]
    code = bank_control.conditioner(unit, b)
    trial = code.index("IF (Tdry < DewOut) && (Tpre >= DewOut)")
    assert (
        code.index("SET CoilTarget = @Min Tdry Tpre")
        < trial
        < code.index("SET CoilTarget = DewOut")
    )
    assert (
        trial
        < code.index("SET Hcoil = (CpSup * CoilTarget) + (2501000 * Ws)")
        < code.index("SET Unsafe = 1")
    )
    assert "SET Trim = CpSup * (Tpre - CoilTarget)" in code
    assert not any(
        "ContactRun" in s for s in bank_control.conditioner(plan["banks"][0], b)
    )
    b["shared_air"]["coil_bypass"] = False
    with pytest.raises(ValueError, match="bypass"):
        bank_control.conditioner(unit, b)


def test_only_retry_an_observed_fault_with_bypass():
    past = dict(
        systems=dict(
            A=dict(issues=["saturation"], state_hold_h=0.25),
            B=dict(issues=["capacity"], state_hold_h=0),
        )
    )
    assert bank_contact.trigger(spec(), past) == {"A": 0.25}
    assert not bank_contact.trigger({"shared_air": {}}, past)
    past["systems"]["A"]["state_hold_h"] = 0
    assert not bank_contact.trigger(spec(), past)


@pytest.mark.parametrize(
    "mode,gap",
    [
        (-0.5, 0.1),
        (1.2, 0.2),
        (np.nan, 0.3),
        (0.6, -1.0),
        (1.0, 0.0),
        (0.0, 1.0),
        (0.5, np.inf),
    ],
)
def test_unsafe_trace(mode, gap):
    def val(source, name, unit):
        return np.array([mode if name.endswith("Mode") else gap])

    with pytest.raises(ValueError, match="history"):
        bank_contact.measure(
            dict(coil_contact=bank_contact.POLICY),
            spec(),
            val,
            "AH1",
            np.ones(1, dtype=bool),
        )


def test_all_year_reset_and_trim_stay_visible_alongside_seasonal_requests():
    names = {"U": "Room-A", "V": "Room-B"}
    unit = dict(tag="12", reset="warmest")
    assert list(bank_response.fixed_controls(unit, names)) == [
        "AH12    Upper request    All year 90.0%"
    ]
    unit.update(trim_target={"U": 1.0, "V": 0.7}, seasonal_trim={"V": {}})
    expected = "Room Room-A    Heat trim    All year 100.0%"
    assert list(bank_response.fixed_controls(unit, names)) == [
        "AH12    Upper request    All year 100.0%",
        expected,
    ]
    unit["winter_limit"] = 0.8
    assert list(bank_response.fixed_controls(unit, names)) == [expected]
    assert list(bank_response.fixed_controls({"tag": "03"}, names)) == [
        "AH03    Weighted room midpoint requests"
    ]


def test_duration_weighted_by_hour_and_checked_again_on_reopen():
    def val(source, name, unit):
        return np.array([0.25, 0.5, 0] if name.endswith("Mode") else [0.1, 0.2, 0])

    unit = dict(coil_contact=bank_contact.POLICY)
    out = bank_contact.measure(unit, spec(), val, "AH1", np.array([True, True, False]))
    assert out["request_h"] == 0.75 and out["hours_touched"] == 2
    assert out["dew_deficit_kh"] == pytest.approx(0.3)
    with pytest.raises(ValueError, match="history"):
        bank_contact.measure(unit, spec(), val, "AH1", np.array([False, True, False]))
    before = dict(systems={"AH1": dict(coil_contact=out)})
    bank_contact.check(before, deepcopy(before))
    for field in ("request_h", "dew_deficit_kh", "hours_touched"):
        changed = deepcopy(before)
        changed["systems"]["AH1"]["coil_contact"][field] += 1
        with pytest.raises(ValueError, match="reopen"):
            bank_contact.check(before, changed)
    with pytest.raises(ValueError, match="reopen"):
        bank_contact.check(before, {})


def test_annual_retry_preserves_original_and_replays_selected_intent(
    tmp_path, monkeypatch
):
    m, b = model(), spec()
    original = banks.plan(m, b, ["m", "b"])
    initial = deepcopy(original)

    def run(path, rooms, units, brief, weather, exe):
        wet = path.name == "contact"
        result = response(units, passed=wet)
        result["systems"]["x"].update(
            issues=[] if wet else ["saturation"], state_hold_h=0 if wet else 1.5
        )
        return result

    folder = tmp_path / "wet"
    monkeypatch.setattr(bank_annual, "run", run)
    choice, record = bank_feedback.compare(m, b, ["m", "b"], original, folder)
    assert original == initial and record["selected"] == "contact"
    assert record["wet_hold_h"] == {"x": 1.5}
    assert (
        "coil_contact"
        not in json.loads((folder / "original.json").read_bytes())["banks"][0]
    )
    assert choice["banks"][0]["coil_contact"] == bank_contact.POLICY

    def review(path, plan):
        assert json.loads(path.read_bytes()) == json.loads(json.dumps(plan))
        return run(path.with_suffix(""), m["zones"], plan["banks"], b, None, None)

    _, verified = bank_feedback.compare(
        m, b, ["m", "b"], original, folder, review=review
    )
    assert record == verified
    annual = response(choice["banks"], True)
    doc = bank_sheet.controls(m, dict(rooms=m["zones"]), dict(choice, annual=annual))
    assert any("Close coil bypass" in e.get("text", "") for e in doc["entities"])
    monkeypatch.setattr(
        bank_issue,
        "context",
        lambda *args: dict(
            boundaries=[dict(key=k) for u in choice["banks"] for k in u["rooms"]]
        ),
    )
    a = bank_issue.physical_model(m, {}, choice, b)
    values = {r["key"]: r["control"] for r in a["levels"][0]["boundaries"]}
    assert all(
        v.startswith("Control AH") and "close bypass" in v for v in values.values()
    )
    native.room_controls(a, dict(survey=dict(control=values)))
    values.pop(next(iter(values)))
    with pytest.raises(ValueError, match="Reopened room controls"):
        native.room_controls(a, dict(survey=dict(control=values)))
