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
