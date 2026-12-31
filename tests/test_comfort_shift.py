"""Regression checks for hour exchanges hidden by annual totals."""

from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest

from bsa.roomair import annual, annual_checks, comfort_shift as shift, shift_report
from bsa.split_system import revision


S = dict(
    awake_hours=list(range(9, 18)),
    operating_hours=list(range(6, 19)),
    met=1.1,
    winter_clo=1,
    summer_clo=0.6,
    vr_ms=0.1,
    sensitivity_ms=0.2,
    comfort_fraction=0.8,
    pmv_limit=0.5,
    ppd_limit=10,
)


def case(value):
    streams = {"comfort": "P" * 3285, "sensitivity": value.ljust(3285, "P")}
    stats = {
        t: dict(
            vr_ms=S[shift.TESTS[t]],
            inside_hours=stream.count("P"),
            unavailable_hours=stream.count("?"),
            hours=3285,
        )
        for t, stream in streams.items()
    }
    return dict(
        hours=8760,
        operation=dict(occupied_h=3285),
        zones={"Z042": stats},
        occupied_states={"Z042": streams},
    )


def sample(value):
    return dict(
        base=case(value),
        near_rating=case("CPC"),
        ground=case("CP"),
        partition=case("C"),
        weather_sha256="weather",
    )


def test_no_hour_changes_inferred_from_unscheduled_legacy_issue():
    prior = sample("C")
    for m in shift.MODES:
        prior[m].pop("operation")
        prior[m].pop("occupied_states")
    assert (
        shift.revision(dict(annual=prior), sample("P"), dict(simulation=S), {}, [])
        == {}
    )
    assert not shift.trial(prior, prior, dict(simulation={}), 0)


def pair():
    previous = dict(annual=sample("PPCP?W"), brief={"simulation": S})
    report = sample("CPPW?P")
    result = dict(rooms={"Z042": dict(retained=True)}, review=[], operation={})
    result.update(
        shift.revision(
            previous, report, dict(simulation=S), result["rooms"], result["review"]
        )
    )
    return result, report


def render(change):
    content = []
    shift_report.pages(
        change,
        lambda *x: content.extend(x),
        lambda y, x, row, *args: content.extend(row),
        lambda x, y, v, *args: content.append(v),
        0,
        0,
    )
    body = " ".join(content)
    shift_report.verify(body, change)
    return body


def test_sample_identity_and_dual_threshold(monkeypatch):
    def fake(*args):
        return np.array([0.2, -0.49, 0.51, np.nan]), np.array(
            [8.0, 10.00001, 9.0, np.nan]
        )

    monkeypatch.setattr(annual_checks, "pmv_ppd", fake)
    ones = np.ones(5)
    occupied = np.array([True, False, True, True, True])
    out = {}
    q = annual.comfort(ones, ones, ones, ones, occupied, S, 0.1, trace=(out, "test"))
    assert out["test"] == "PCW?" and q["hours"] == 4 and q["inside_hours"] == 1
    assert q["unavailable_hours"] == 1


def test_same_count_different_hours_rolls_back_unmodified_room():
    change, report = pair()
    data = change["comfort_changes"]
    x = data["cases"]["base"]["Z042"]["sensitivity"]
    assert x["before_h"] == x["after_h"] == 3282
    assert x["gained_h"] == x["lost_h"] == 2
    assert x["transitions"] == {"PC": [9], "CP": [11], "PW": [12], "WP": [14]}
    assert (
        change["review"]
        == shift.protect(data, set())
        == ["base Z042 lost occupied hours"]
    )
    assert not shift.protect(data, {"Z042"})
    shift.verify_current(change, report, S)
    text = render(change)
    assert "Z042 0.2 3282 3282 2 2 1 1 01-01 09 01-01 11" in text
    with pytest.raises(ValueError, match="Stale"):
        shift_report.verify(text.replace("01-01 09", "01-01 10"), change)
    assert shift_report.stamp({"PC": [4833]}, 0) == "07-21 09"
    assert shift_report.stamp({"PW": [8760]}, 0) == "12-31 24"


@pytest.mark.parametrize(
    "corruption",
    [
        "hour",
        "index",
        "direction",
        "speed",
        "loss",
        "missing",
        "room",
        "test",
        "case",
        "review",
        "unknown",
    ],
)
def test_reopened_state_and_record_must_agree(corruption):
    change, report = pair()
    group = change["comfort_changes"]["cases"]
    zone = group["base"]["Z042"]
    row = zone["sensitivity"]
    if corruption == "hour":
        row["transitions"]["PC"] = [8]
    if corruption == "index":
        row["transitions"]["PC"] = [10]
    if corruption == "direction":
        row["transitions"]["PC"] = [11]
    if corruption == "speed":
        row["vr_ms"] = 0.1
    if corruption == "loss":
        row["lost_h"] = 0
    if corruption == "missing":
        change.pop("comfort_changes")
    if corruption == "room":
        group["base"].clear()
    if corruption == "test":
        zone.pop("comfort")
    if corruption == "case":
        group.pop("ground")
    if corruption == "review":
        change["review"].clear()
    if corruption == "unknown":
        report["base"]["occupied_states"]["Z042"]["comfort"] = "P" * 3284 + "!"
    with pytest.raises(ValueError):
        shift.verify_current(change, report, S)


@pytest.mark.parametrize(
    "field,value",
    [
        ("awake_hours", list(range(8, 17))),
        ("winter_clo", 1.2),
        ("met", 1),
        ("pmv_limit", 0.4),
        ("vr_ms", 0.2),
    ],
)
def test_different_bases_require_recalculation(field, value):
    previous = dict(annual=sample("C"), brief=dict(simulation={**S, field: value}))
    findings = []
    result = shift.revision(previous, sample("P"), dict(simulation=S), {}, findings)
    change = result["comfort_changes"]
    assert change["different"] == [field] and not change["cases"]
    assert findings and "Basis differs" in render(result)
    with pytest.raises(ValueError, match="basis"):
        shift.protect(change, {})


def test_incomplete_evidence_cannot_support_a_control_choice():
    before = sample("CP")
    after = sample("PC")
    after.pop("ground")
    changes = shift.compare(before, after, S)
    assert changes["unavailable"] == ["ground"]
    with pytest.raises(ValueError, match="basis"):
        shift.protect(changes, {"Z042"})
    after["base"]["occupied_states"]["Z042"]["comfort"] = "P" * 3284
    with pytest.raises(ValueError, match="totals"):
        shift.compare(before, after, S)
    after["base"].pop("occupied_states")
    with pytest.raises(ValueError, match="Missing"):
        shift.compare(before, after, S)


def test_old_issue_must_have_original_sql(tmp_path, monkeypatch):
    previous = dict(root=tmp_path, files={})
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    sql = tmp_path / "energy" / "base" / "eplusout.sql"
    sql.parent.mkdir(parents=True)
    with pytest.raises(ValueError, match="Missing project evidence"):
        shift.prior_states(previous, "base", dict(sql_sha256="abc"), S)
    sql.write_bytes(b"modified")
    assert revision.load(tmp_path, "energy/base/eplusout.sql") == sql
    with pytest.raises(ValueError, match="database"):
        shift.prior_states(previous, "base", dict(sql_sha256="abc"), S)


def test_read_only_reader_rejects_a_shifted_hour_and_wrong_plot(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_hour_change as audit

    def observed(value):
        return {
            m: {
                k: {
                    t: dict(states=text, readings=np.zeros((3285, 5)))
                    for t, text in values.items()
                }
                for k, values in case["occupied_states"].items()
            }
            for m, case in sample(value).items()
            if m in audit.MODES
        }

    change, _ = pair()
    before, after = observed("PPCP?W"), observed("CPPW?P")
    statement = change["comfort_changes"]
    text = render(change)

    def check(body):
        return audit.audit_pair(
            before,
            after,
            statement,
            "Revision",
            body,
            retained={"Z042"},
            findings=change["review"],
        )

    delta = check(text)["base"]["Z042"]["sensitivity"]
    assert delta["first_loss"]["hour"] == 9 and delta["lost"] == delta["gained"] == 2
    with pytest.raises(ValueError, match="report"):
        check(text.replace("01-01 11", "01-01 12"))
    altered = deepcopy(statement)
    altered["cases"]["base"]["Z042"]["sensitivity"]["transitions"]["PC"] = [10]
    with pytest.raises(ValueError, match="direction"):
        audit.audit_pair(before, after, altered, "Revision", text)
    change["review"].clear()
    with pytest.raises(ValueError, match="loss"):
        check(text)
