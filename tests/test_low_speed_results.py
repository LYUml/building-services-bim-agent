"""Independent bounds on the frozen L duty score and on conditional rack pruning."""

from hashlib import sha256
from itertools import product
from pathlib import Path
import json
import runpy

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1] / "benchmarks"
STUDY = ROOT / "low-speed"
ceiling = runpy.run_path(str(ROOT / "exposure/ceiling.py"))
geometry = runpy.run_path(str(ROOT / "platform/ceiling.py"))


def read(name):
    return json.loads((STUDY / (name + ".json")).read_bytes())


def test_low_network_in_relaxed_throws_preserves_h_and_tightens_l():
    spec = read("brief")
    for d, value in zip(
        spec["devices"], (2.55876945, 2.55876945, 3.18608499, 3.23773800), strict=True
    ):
        for span in spec["split"]["spans_m"]:
            ref = dict(spec, split=dict(spec["split"], low_fan_network=False))
            rated = geometry["operating_reaches"](d, ref, span)
            actual = geometry["operating_reaches"](d, spec, span)
            assert actual[:2] == pytest.approx(rated[:2])
            assert actual[2] == pytest.approx(value, abs=1e-6)
            assert actual[2] < rated[2]


def test_window_screen_never_discards_a_competitive_complete_selection():
    rng = np.random.default_rng(21385)
    pruned = 0
    for _ in range(50):
        groups = [
            (rng.uniform(42, 75, 5), 10 ** rng.uniform(3.0, 4.85, (5, 9)), 10)
            for _ in range(3)
        ]
        scores = {}
        for choices in product(range(5), repeat=3):
            rows = list(zip(groups, choices, strict=True))
            score = sum(t[0][k] for t, k in rows) / 3
            peak = max(sum(t[1][k] for t, k in rows))
            scores[choices] = score + min(20, 55 - 10 * np.log10(peak))
        attained = sorted(scores.values())[-3]
        selected = ceiling["competitive"](groups, 55, attained)
        pruned += 15 - sum(len(v[0]) for v in selected)
        for choices, score in scores.items():
            if score < attained:
                continue
            for j, (gain, power, _), (kept, exposure, _) in zip(
                choices, groups, selected, strict=True
            ):
                index = np.flatnonzero(kept == gain[j])
                assert len(index) == 1 and np.array_equal(exposure[index[0]], power[j])
    assert pruned
    with pytest.raises(ValueError, match="No option"):
        ceiling["competitive"](groups, 55, 101)


def test_old_survey_stations_retained_separately_from_the_trial():
    grid = read("grid")
    old = read("retrospective")
    assert not grid["paired_credit"]
    assert sum(r["slots"] for r in grid["cases"]) == 16114
    assert sum(r["changed_mounts"] for r in grid["cases"]) == 16
    for source, new in zip(old["cases"], grid["cases"], strict=True):
        assert new["retained"] and new["slots"] > new["old_slots"]
        assert new["original"] == source["new_plan"]
        assert new["old_score"] == source["proposed"]["quality"]
        assert new["score"] > new["old_score"]
        assert new["dba"] < new["old_dba"]
    assert grid["cases"][0]["pipe_m"] > grid["cases"][0]["old_pipe_m"]


def test_locked_delivery_and_quality_cannot_credit_a_failed_control_or_a_tie():
    evidence = read("evidence")
    gate = runpy.run_path(str(ROOT / "split-system/verify_evidence.py"))["gate"]
    result = gate(evidence)
    assert (
        result
        == evidence["gate"]
        == dict(
            setup=True,
            passed=2,
            valid_pairs=2,
            wins=1,
            mean=dict(bsa=88.012910, stock=88.007823),
            ready=False,
        )
    )
    assert len(evidence["visual"]) == 30 and not evidence["construction_approved"]
    audit = read("audit")
    prompt = (STUDY / "task.txt").read_text(encoding="utf8")
    assert sha256(prompt.encode()).hexdigest() == evidence["frozen"]["task"]
    saved = sha256(prompt.replace("\n", "\r\n").encode()).hexdigest()
    ceiling_data = read("ceiling")
    assert (
        audit["revision"] == ceiling_data["revision"] == evidence["frozen"]["revision"]
    )
    assert not audit["release_credit"] and not ceiling_data["release_credit"]
    checks = {(t["building"], t["arm"]): t for t in read("field-reviews")}
    assert len(checks) == 6
    selection = {}
    for r, log in zip(evidence["submissions"], audit["submissions"], strict=True):
        assert (r["case"], r["arm"]) == (log["case"], log["arm"])
        assert log["prompt_sha256"] == saved
        assert log["design_command_exits"] == ([0] if r["arm"] == "bsa" else [])
        key = r["building"], r["arm"]
        selection[key] = log["choices_sha256"]
        field = checks[key]
        assert field["status"] == "review" and field["template"] == r["field_template"]
        assert (
            field["readings"] == r["window_count"]
            and field["pending"] > field["readings"]
        )
        assert field["points"] == 12 * field["rooms"] == 12 * len(r["rooms"])
        d = r["delivery"]
        assert d["completed"] and r["revit_exit"] == r["exit_code"] == 0
        assert not d["field_verified"] and r["passed"] and r["inputs_unchanged"]
        assert r["limited_pass"] == (r["building"] != "523")
        if r["building"] == "523":
            assert len(d["warnings"]) == 2 and all(
                "off axis" in s for s in d["warnings"]
            )
        if r["building"] == "2925":
            assert any("not fully enclosed" in s for s in d["annual_warnings"])
        if r["building"] == "1050":
            assert d["coordination"] == {"air_speed_sensitivity": 1}
    for bound in ceiling_data["technical_bounds"]:
        building = bound["building"]
        same = selection[building, "bsa"] == selection[building, "stock"]
        assert same == (building != "2925")
        assert bound["discrete"]["closed"] == (building != "1050")
        assert bound["discrete"]["target"] == pytest.approx(
            max(bound["scores"].values()) + 1e-4, abs=1e-9
        )
        assert sum(bound["before_screen"]) >= sum(bound["relaxed_racks"])
    assert sum(r["delivery"]["pages"] for r in evidence["submissions"]) == 96


def test_full_reissue_preserves_the_failed_comparison_and_the_open_field_work():
    replay = read("reissued")
    original = read("evidence")
    previous = {r["building"]: r for r in original["submissions"] if r["arm"] == "bsa"}
    decisions = {
        r["case"]: r["choices_sha256"]
        for r in read("audit")["submissions"]
        if r["arm"] == "bsa"
    }
    assert replay["comparison"] == original["frozen"]["revision"]
    assert not replay["release_credit"] and not original["gate"]["ready"]
    rows = replay["issues"]
    assert len(rows) == 3 and {r["building"] for r in rows} == set(previous)
    assert sum(r["checks"] for r in rows) == 3286
    assert sum(r["field_pending"] for r in rows) == 515
    for row in rows:
        old = previous[row["building"]]
        rooms = len(old["rooms"])
        assert row["choices_sha256"] == decisions[old["case"]]
        assert row["checks"] == old["checks"] and row["rooms"] == rooms
        assert row["model"] != old["delivery"]["model"]
        assert row["report"] != old["delivery"]["report"]
        assert not row["warnings"] and not row["checks_failed"]
        assert row["editable"] == 10 * rooms
        assert row["physical_edges"] == 4 * rooms and row["pipe_edges"] == 6 * rooms
        assert len(row["plots"]) == len(row["dwgs"]) == 2 * len(old["levels"])
        assert row["coordination"] == old["delivery"]["coordination"]
        if row["building"] == "523":
            assert not old["limited_pass"]
            assert row["frame"]["edges"] == 12 and row["frame"]["max_error_m"] < 1e-8
            assert row["frame"]["project_rotation_deg"] == pytest.approx(-0.2)
        else:
            assert row["frame"] is None
        assert set(row["annual"]) == {"base", "alternative", "reference", "near_rating"}
        for case, result in row["annual"].items():
            assert result["hours"] == 8760 and result["zones"] == rooms
            assert result["warnings"] == (0 if case == "near_rating" else rooms)
            assert result["hvac_kwh"] > 0
        assert row["rating"]["other_warnings"] == 0
        assert row["rating"]["sql"] == row["annual"]["near_rating"]["sql"]
        assert row["rating"]["idf"] == row["annual"]["near_rating"]["idf"]


def test_installer_recovery_and_printable_station_counts_do_not_override_the_gate(
    tmp_path,
):
    declaration = read("installation")
    reissued = read("reissued")
    verify = runpy.run_path(str(STUDY / "verify_package.py"))
    assert not declaration["release_credit"] and not read("evidence")["gate"]["ready"]
    assert [s["exit_code"] for s in declaration["setup"]] == [0, 1, 0]
    before, failed, last = declaration["setup"]
    assert "WinError 5" in failed["failure"]
    assert failed["runtime_recheck"]["entries"] == 7957
    assert before["revision"].startswith("20af8a2") and last["revision"].startswith(
        "ff88343"
    )
    assert len({v["archive_sha256"] for v in declaration["setup"]}) == 3
    for run in (before, last):
        assert run["command"] == ["Setup.cmd"] and not any(
            run["prior_tools_on_path"].values()
        )
        assert (
            run["empty_roaming_and_local_profiles"]
            and run["uses_installed_licensed_autodesk_hosts"]
        )
        assert run["tool_count"] == 114 and run["revit_exit_codes"] == [0]
        assert (
            len(run["cad"]) == run["sheets"] == 2
            and run["rooms"] == 8
            and run["members"] == 47
        )
    assert declaration["same_field_books_and_reviews"]
    portable = declaration["portable"]
    assert not portable["release_credit"] and portable["manifest"] == verify["MANIFEST"]
    assert sum(b["pages"] for b in portable["books"]) == 38
    assert sum(b["windows"] for b in portable["books"]) == 422
    for book, decision, case in zip(
        portable["books"],
        declaration["installed_predictions"],
        reissued["issues"],
        strict=True,
    ):
        assert book["building"] == decision["building"] == case["building"]
        assert book["status"] == "review" and book["points"] == case["rooms"] * 12
        assert decision["same_bytes"] and decision["checks"] == case["checks"]
    (tmp_path / "SHA256.json").write_text("{}")
    with pytest.raises(ValueError, match="published manifest"):
        verify["verify"](tmp_path)
