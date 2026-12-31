"""Water emitter preflight, metering at nonintegral system steps and legacy replay."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sqlite3
from contextlib import closing

import numpy as np
import pytest

from bsa.roomair import (
    emitter,
    emitter_steps as steps,
    emitter_report,
    radiant_model,
    radiant_study,
)


def spec(temp=45, fallback=(47, 55)):
    return dict(
        source="Model-only test with temperature alternatives",
        basis="assumption",
        supply_c=temp,
        drop_k=5,
        source_w=1800,
        loop_l=8,
        pump_pa=15000,
        pump_efficiency=0.25,
        motor_efficiency=0.45,
        floor_share=0.6,
        options=[dict(rated_w=1000, radiant_fraction=0.5)],
        fallback_supply_c=list(fallback),
    )


def brief(policy):
    return dict(
        control_study=dict(radiant=policy),
        loads=dict(heat_c=23),
        simulation=dict(
            operating_hours=list(range(6, 19)),
            electricity_basis={},
            zone_timesteps_per_hour=12,
        ),
    )


def room():
    return dict(key="Z100", h=3, edges=[dict(a=[0, 0], b=[4, 0], glass=2)])


def screen(cfg):
    radiant_model.validate(brief(cfg))
    return emitter.select(room(), cfg, cfg["options"][0], 23, 1029.44)


def test_port_metadata_and_pure_water():
    meta = json.loads(Path(emitter.__file__).with_suffix(".json").read_text())
    license = (
        (Path(emitter.__file__).parent / meta["license"])
        .read_bytes()
        .replace(b"\r\n", b"\n")
    )
    assert hashlib.sha256(license).hexdigest() == meta["sha256"]["LICENSE.txt"]
    assert set(meta["changes"]) == meta["sha256"].keys() - {"LICENSE.txt"}
    assert emitter.water_cp(52.5) == 4182
    assert emitter.water_cp(55) == 4183 and emitter.RHO_INIT == 983.2
    for t in (-1, np.nan, 101):
        with pytest.raises(ValueError):
            emitter.water_cp(t)


@pytest.mark.parametrize(
    "values",
    [
        [45],
        [55, 54],
        [50, 50],
        [55, 60, 65, 70, 75],
        [81],
        [None],
        [True],
        [float("nan")],
    ],
)
def test_water_changes_require_finite_distinct_authorized_steps(values):
    with pytest.raises(ValueError, match="fallback"):
        screen(spec(fallback=values))


def test_unusable_condition_is_retained_and_no_larger_supply_inferred():
    reject, points = screen(spec(fallback=[46, 47]))
    assert reject is None and [p["supply_c"] for p in points] == [45, 46, 47]
    assert all(
        p["reason"] == "Rating temperature cross" and "full_flow_w" not in p
        for p in points
    )
    ready, points = screen(spec(fallback=[47, 55, 60]))
    assert ready["supply_c"] == 55 and [p["supply_c"] for p in points] == [45, 47, 55]
    assert all(q["reason"] for q in points[:-1]) and not points[-1]["reason"]
    assert points[-1]["ua_w_k"] == pytest.approx(59.29862965015642)
    assert points[-1]["max_kg_s"] == pytest.approx(0.04751824464743125)
    assert points[-1]["full_flow_w"] == pytest.approx(851.212481)
    assert points[-1]["residual_w"] == pytest.approx(178.227519)
    assert len(screen(spec(55, [60]))[1]) == 1


def test_no_temperature_step_can_replace_a_disallowed_rating_flow():
    cfg = spec()
    cfg["options"][0]["rated_w"] = 0.1
    fail, points = screen(cfg)
    assert fail is None and all(
        p["reason"] == "Unsupported rating flow" for p in points
    )


def test_all_rejected_options_do_not_stop_the_air_issue(monkeypatch):
    from bsa.roomair import control_checks, control_prediction, preheat

    monkeypatch.setattr(control_checks, "target_keys", lambda a: ["Z100"])
    monkeypatch.setattr(preheat, "candidates", lambda a, keys: keys)
    equipment = [dict(key="Z100", heating_w=1029.44)]
    monkeypatch.setattr(control_prediction, "prediction", lambda *args: (equipment, None))

    def reject(*args):
        pytest.fail("Invalid rating reached simulation")

    monkeypatch.setattr(radiant_study, "simulate", reject)
    b = brief(spec(45, []))
    original = dict(selected=0, attempts=[dict(heating_c=23)])
    study = radiant_study.study(None, [room()], [], b, original, [{}], None)
    assert (
        not study["trials"]
        and not study["installed"]
        and not study["sizing"][0]["eligible"]
    )
    assert study["refinement"]["reference"] is None
    assert len(original["attempts"]) == 1 and original["selected"] == 0


def inputs():
    p, _ = screen(spec())
    # The first two 150 second steps span five minutes. SQL stores 2 and 3.
    shape = np.array([150, 150, 3300, 3600])
    flow = np.array([0.01, 0.02, 0.0, 0.015])
    supply = 55 * np.ones(4)
    back = np.where(flow > 0, 50.0, 55.0)
    power = 4183 * flow * (supply - back)
    x = dict(
        kg_s=flow,
        air_c=23 * np.ones(4),
        supply_c=supply,
        return_c=back,
        conv_w=power / 2,
        rad_w=power / 2,
    )
    group = np.array([0, 0, 0, 1])
    hot = shape * power
    return dict(
        p=p,
        x=x,
        group=group,
        water_j=hot,
        hourly_j=np.bincount(group, weights=hot),
        minutes=np.array([2, 3, 55, 60]),
        ua=p["rating"]["ua_w_k"],
        occupied=np.array([False, True]),
    )


def test_do_not_use_rounded_clock_for_instantaneous_output():
    sample = inputs()
    result = steps.check(**sample)
    peak = result["peak"]
    assert peak["step"] == 2 and peak["seconds"] == pytest.approx(150)
    assert peak["heat_w"] == pytest.approx(418.3)
    assert peak["hour_ending"] == 1 and not peak["occupied"]
    assert result["rounded_steps"] == 2 and result["active_steps"] == 3
    assert result["hourly_peak_w"] == pytest.approx(313.725)
    assert result["occupied_peak_w"] == pytest.approx(313.725)
    assert result["max_error_w"] < 1e-8


@pytest.mark.parametrize(
    "field,bad",
    [
        ("ua", 1),
        ("minutes", 0),
        ("kg_s", -0.001),
        ("kg_s", 0.09),
        ("supply_c", 49),
        ("return_c", 52),
        ("supply_c", 110),
        ("air_c", np.nan),
        ("rad_w", 50),
        ("water_j", 0),
        ("inactive", 0.01),
        ("duration", 240),
        ("hourly_j", 0),
    ],
)
def test_bad_operating_data_rejected(field, bad):
    s = inputs()
    if field == "ua":
        s["ua"] = bad
    elif field == "inactive":
        s["x"]["kg_s"][2] = bad
    elif field == "duration":
        s["water_j"][0] = s["x"]["conv_w"][0] * 2 * bad
        s["hourly_j"][0] = s["water_j"][:3].sum()
    elif field in s["x"]:
        s["x"][field][0] = bad
    else:
        s[field][0] = bad
    with pytest.raises(ValueError):
        steps.check(**s)


def test_no_heat_does_not_create_an_operating_point():
    s = inputs()
    for k in ("kg_s", "conv_w", "rad_w"):
        s["x"][k].fill(0)
    s["water_j"].fill(0)
    s["hourly_j"].fill(0)
    check = steps.check(**s)
    assert check["peak"] is None
    assert not check["active_steps"] and not check["occupied_peak_w"]


def test_each_step_has_exactly_one_reading_at_the_right_units():
    with closing(sqlite3.connect(":memory:")) as con:
        con.executescript("""
        create table ReportDataDictionary(ReportDataDictionaryIndex,Name,Units,KeyValue,ReportingFrequency);
        create table ReportData(ReportDataDictionaryIndex,TimeIndex,Value);
        """)
        ids = np.array([17, 21])
        for i, (label, unit) in enumerate(steps.SIGNALS.values()):
            con.execute(
                "insert into ReportDataDictionary values(?,?,?,?,?)",
                (i, label, unit, "T", steps.coil_steps.DETAIL),
            )
            con.executemany(
                "insert into ReportData values(?,?,?)", [(i, 21, 3.0), (i, 17, 2.0)]
            )
        assert steps.series(con, "T", ids)["kg_s"].tolist() == [2.0, 3.0]
        con.execute("insert into ReportData values(0,21,3.)")
        with pytest.raises(ValueError, match="Misaligned"):
            steps.series(con, "T", ids)
        con.execute("delete from ReportData where TimeIndex=21")
        with pytest.raises(ValueError, match="Misaligned"):
            steps.series(con, "T", ids)
        con.execute(
            "insert into ReportDataDictionary select * from ReportDataDictionary limit 1"
        )
        with pytest.raises(ValueError, match="duplicate"):
            steps.series(con, "T", ids)
        con.execute("update ReportDataDictionary set Units='kW'")
        with pytest.raises(ValueError, match="Missing"):
            steps.series(con, "T", ids)


def test_screen_and_peak_rows_survive_report_and_reject_stale_values():
    _, points = screen(spec())
    data = dict(
        policy=spec(),
        sizing=[dict(zone="Z100", option=0, points=points)],
        trials=[
            dict(
                zone="Z100",
                index=4,
                results={
                    k: dict(output=steps.check(**inputs()))
                    for k in ("base", "near_rating")
                },
            )
        ],
    )
    body = []
    emitter_report.pages(
        data,
        lambda title, sub: body.append(title),
        lambda y, cols, values, *args: body.append(" ".join(values)),
        lambda *args: None,
        0,
        1,
    )
    body = " ".join(body)
    emitter_report.verify(body, data)
    assert "851.2 178.2 Fallback trial" in body and "418.3 1 No 23.00" in body
    for value in ("418.3", "851.2", emitter_report.OUTPUT):
        with pytest.raises(ValueError):
            emitter_report.verify(body.replace(value, "missing", 1), data)
    emitter_report.verify("", dict(trials=[]))


def test_external_checker_recalculates_rating(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_emitter

    cfg = spec()
    opt = cfg["options"][0]
    _, points = screen(cfg)
    for p in points:
        assert (
            check_emitter.rating(cfg, opt, p["supply_c"], 23, 1029.44, p) == p["reason"]
        )
    wrong = deepcopy(points[-1])
    wrong["full_flow_w"] = 1000
    with pytest.raises(ValueError, match="full_flow_w"):
        check_emitter.rating(cfg, opt, 55, 23, 1029.44, wrong)


def test_rating_rows_stay_in_room_order_on_their_original_pages():
    _, points = screen(spec())
    data = dict(
        policy=spec(),
        sizing=[dict(zone=f"Z{i:03d}", option=0, points=points) for i in range(1, 10)],
    )
    body = []
    emitter_report.pages(
        data,
        lambda title, sub: body.append(title),
        lambda y, cols, values, *args: body.append(" ".join(values)),
        lambda *args: None,
        0,
        1,
    )
    assert body.count(emitter_report.RATING) == 2
    emitter_report.verify(" ".join(body), data)
    for other in (3, -1):
        edited = body[:]
        edited[2], edited[other] = edited[other], edited[2]
        with pytest.raises(ValueError, match="Stale"):
            emitter_report.verify(" ".join(edited), data)
