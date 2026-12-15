"""Only a complete, independently reproducible response can displace the baseline."""

from copy import deepcopy
import math

import ezdxf
import pytest

from bsa.roomair import controls, control_report, zoned_control as zoned


def room(inside, fast, *, warm=False, heat=23):
    def counts(value):
        return dict(
            inside_hours=value,
            hours=100,
            unavailable_hours=0,
            status="pass" if value >= 80 else "fail",
            pmv_p05_p50_p95=[-0.22, 0.05, 0.68 if warm else 0.43],
        )

    return dict(
        comfort=counts(inside),
        sensitivity=counts(fast),
        unmet_cooling_h=5 if warm else 0,
        unmet_heating_h=0,
        unmet_pass=True,
        heat_c=heat,
    )


def result(a, b, kwh):
    entry = dict(
        total_kwh=kwh,
        hours=8760,
        shgc=0.4,
        peak_hour_kw=5,
        warnings=[],
        zones={"Z100": a, "Z202": b},
    )
    return {mode: deepcopy(entry) for mode in controls.MODES}


@pytest.fixture
def options():
    b = dict(
        simulation=dict(shgc=0.4, variant_shgc=0.31, pmv_limit=0.5),
        control_study=dict(
            heating_c=[23.1, 23.3],
            max_extra_kwh=8,
            solar_control=dict(
                basis="assumption", source="Study an alternative window"
            ),
        ),
    )
    rooms = [dict(key=k, glass_m2=6) for k in ("Z100", "Z202")]
    trials = [
        result(room(79, 87, warm=True), room(90, 77), 100),
        result(room(76, 88, warm=True, heat=23.1), room(91, 79, heat=23.1), 102),
        result(room(74, 88, warm=True, heat=23.3), room(94, 81, heat=23.3), 105),
    ]
    return b, rooms, trials


def combine(options):
    b, rooms, results = options
    return zoned.propose(b, rooms, controls.target_keys(results[0]), results)


def test_room_actions_need_separate_evidence(options):
    b, rooms, results = options
    zoned.validate(b)
    assert combine(options) == dict(room_heat_c={"Z202": 23.3}, solar_targets=["Z100"])
    del b["control_study"]["solar_control"]
    assert combine(options) is None
    # Without glazing permission two different allowed thermostat settings can work.
    for mode in controls.MODES:
        results[1][mode]["zones"]["Z100"] = room(88, 88, heat=23.1)
    assert combine(options) == dict(
        room_heat_c={"Z100": 23.1, "Z202": 23.3}, solar_targets=[]
    )
    results[1]["near_rating"]["zones"]["Z100"]["sensitivity"]["inside_hours"] = 86
    assert combine(options) is None


@pytest.mark.parametrize(
    "fault", ["scope", "cold", "missing", "no_cooling", "no_glass", "invalid_pmv"]
)
def test_never_treat_missing_or_cold_hours_as_solar_evidence(options, fault):
    b, rooms, results = options
    if fault == "scope":
        del b["control_study"]["solar_control"]
    if fault == "no_glass":
        rooms[0]["glass_m2"] = 0
    for m in controls.MODES:
        a = results[0][m]["zones"]["Z100"]
        if fault == "cold":
            a["comfort"]["pmv_p05_p50_p95"] = [-0.8, -0.4, 0]
        if fault == "missing":
            a["comfort"]["unavailable_hours"] = 1
        if fault == "no_cooling":
            a["unmet_cooling_h"] = 0
        if fault == "invalid_pmv":
            a["comfort"]["pmv_p05_p50_p95"][-1] = math.nan
    assert combine(options) is None


@pytest.mark.parametrize(
    "invalid",
    [{}, dict(basis="field", source="test"), None, dict(basis="project", source=" ")],
)
def test_invalid_authority_is_rejected(options, invalid):
    b, _, _ = options
    b["control_study"]["solar_control"] = invalid
    with pytest.raises(ValueError, match="authority"):
        zoned.validate(b)


@pytest.mark.parametrize("shgc", [0, -0.4, True, 0.4, 0.7, math.nan])
def test_require_lower_declared_shgc(options, shgc):
    b, _, _ = options
    b["simulation"]["variant_shgc"] = shgc
    with pytest.raises(ValueError, match="SHGC"):
        zoned.validate(b)


def test_combined_trial_still_faces_all_whole_building_checks(options):
    b, _, trials = options
    cfg = b["control_study"]
    amended = result(room(83, 90), room(93, 81, heat=23.3), 105)
    assert not controls.assess(trials[0], amended, cfg)
    for mode in controls.MODES:
        for k, v in [("warnings", ["coil"]), ("total_kwh", 109)]:
            bad = deepcopy(amended)
            bad[mode][k] = v
            assert controls.assess(trials[0], bad, cfg)
    failed = deepcopy(amended)
    failed["near_rating"]["zones"]["Z202"]["unmet_heating_h"] = 1
    assert controls.assess(trials[0], failed, cfg)
    selected = combine(options)
    first = dict(heating_c=23, cases=controls.compact(trials[0]))
    last = dict(selected, cases=controls.compact(amended), reasons=[])
    study = dict(
        attempts=[first, last],
        selected=1,
        targets=["Z100", "Z202"],
        solar_control=cfg["solar_control"],
        shgc=0.4,
        variant_shgc=0.31,
    )
    assert control_report.trial_fields(study, 1)[:2] == ["Individual", "Varies"]
    body = " ".join(
        [
            zoned.TITLE,
            zoned.heading(study),
            cfg["solar_control"]["source"],
            *[" ".join(zoned.fields(study, k)) for k in study["targets"]],
        ]
    )
    zoned.verify_report(body, study)
    with pytest.raises(ValueError, match="response"):
        zoned.verify_report(body.replace("Z100 Solar", "Z100 Heat"), study)


def test_reopened_note_follows_real_room_on_each_plan(tmp_path):
    loc = tmp_path / "reopened.dxf"
    level = dict(rooms=[dict(key="Z001"), dict(key="Z007", zone_key="Z001")])
    case = dict(base=dict(solar_targets=["Z001"]), alternative=dict(shgc=0.29))
    doc = ezdxf.new()
    text = zoned.plan_note(level, case)
    assert text.count("Z001") == 1 and "Z007" not in text
    t = doc.modelspace().add_text(
        text, dxfattribs=dict(insert=(2 * 524 + 20, 2 * 85 + 35))
    )
    spec = dict(scale=2, window=[20, 35], number="M-003")
    doc.saveas(loc)
    zoned.verify_sheet(loc, spec, level, case)
    t.dxf.text = text.replace(".29", ".35")
    doc.saveas(loc)
    with pytest.raises(ValueError, match="M-003"):
        zoned.verify_sheet(loc, spec, level, case)
    case["base"]["solar_targets"] = []
    with pytest.raises(ValueError, match="M-003"):
        zoned.verify_sheet(loc, spec, level, case)
