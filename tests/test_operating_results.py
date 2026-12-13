"""The new study must keep its ties, command failures and scope intact."""

import json
from pathlib import Path
import runpy

import pytest

ROOT = Path(__file__).resolve().parents[1] / "benchmarks"
gate = runpy.run_path(str(ROOT / "split-system/verify_evidence.py"))["gate"]
ranges = runpy.run_path(str(ROOT / "exposure/ceiling.py"))["prism_ranges"]
bound = runpy.run_path(str(ROOT / "platform/ceiling.py"))


def read(name):
    return json.loads((ROOT / "operating" / (name + ".json")).read_bytes())


def test_wind_reissues_are_separate_and_mode_protection_is_local():
    data = read("wind")
    assert not data["release_credit"] and not data["construction_approved"]
    assert data["baseline"] == read("standalone")["candidate"]["commit"]
    distinct = []
    for case, baseline in zip(
        data["options"], read("standalone")["reissues"], strict=True
    ):
        assert case["source_sha256"]["Revit"] == baseline["model"]
        assert case["building"] == baseline["building"]
        start = case["before"]
        for name in ("annual", "by_mode"):
            option = case[name]
            assert option["protect_modes"] == (name == "by_mode")
            new = option["after"]
            assert (
                new["unit_hours"] == option["minimum_unit_hours"] < start["unit_hours"]
            )
            assert all(
                v <= start["component_hours"][key]
                for key, v in new["component_hours"].items()
            )
            if name == "by_mode":
                assert not any(option["increases"].values())
            if "reuse" in option:
                assert case["building"] == "18276"
                assert option["plan_sha256"] == case[option["reuse"]]["plan_sha256"]
                continue
            r = option["reopened"]
            assert r["kwh"] == baseline["kwh"]["base"]
            assert r["quality"] < baseline["quality"]
            assert not r["site_verified"] and not r["revit_exit"]
            assert r["wind"]["component_hours"] == new["unit_hours"]
            assert r["wind"]["opposing_hours"] == new["opposing_hours"]
            assert r["wind"]["cooling_hours"] == new["cooling_unit_hours"]
            assert r["wind"]["heating_hours"] == new["heating_unit_hours"]
            assert r["receiver_dba"] == pytest.approx(new["worst_dba"])
            visual = option["visual"]
            assert visual["reviewed"] and not visual["flags"]
            assert visual["same"] + visual["changed"] == r["pages"] + len(r["plots"])
            distinct.append(r)
    assert len({r["model"] for r in distinct}) == 5
    assert sum(len(r["sheets"]) for r in distinct) == 28
    assert sum(r["pages"] for r in distinct) == 79
    assert sum(r["editable"] for r in distinct) == 300
    assert sum(r["air_edges"] for r in distinct) == 120
    assert sum(r["pipe_edges"] for r in distinct) == 180


def test_revealed_operating_gate():
    record = read("evidence")
    result = gate(record)
    assert result == record["gate"]
    assert result["valid_pairs"] == result["passed"] == 3
    assert result["wins"] == 0 and not result["ready"]
    assert result["mean"]["bsa"] == result["mean"]["stock"]
    assert not record["candidate"]["release_published"]
    cert, audit = read("ceiling"), read("audit")
    assert record["frozen"]["revision"] == cert["revision"] == audit["revision"]
    assert not (cert["release_credit"] or audit["release_credit"])
    assert len({x["prompt_sha256"] for x in audit["submissions"]}) == 1
    assert len(record["visual"]) == 42
    assert len(record["submissions"]) == len(audit["submissions"]) == 6
    assert len(cert["technical_bounds"]) == 3
    for i, proof in enumerate(cert["technical_bounds"]):
        pair = record["submissions"][2 * i : 2 * i + 2]
        left, right = audit["submissions"][2 * i : 2 * i + 2]
        assert left["arm"] == "bsa" and right["arm"] == "stock"
        assert left["choices_sha256"] == right["choices_sha256"]
        assert left["design_command_exits"] == [[1], [1], [0]][i]
        assert not right["design_command_exits"]
        for r, log in zip(pair, (left, right), strict=True):
            assert r["case"] == log["case"] and r["arm"] == log["arm"]
            assert r["building"] == proof["building"]
            assert r["quality"] == proof["scores"][r["arm"]]
            assert not r["delivery"]["field_verified"]
            sensitivity = log["annual_sensitivity"]
            assert sensitivity["other_warnings"] == 1
            assert sensitivity["warning_counts"] == {
                "base": len(r["rooms"]),
                "near_rating": 0,
            }
            assert r["checks"] == [184, 896, 1319][i]
        discrete = proof["discrete"]
        assert discrete["closed"] and discrete["target"] == pytest.approx(
            pair[0]["quality"] + 1e-4, abs=1e-9
        )
        assert round(discrete["target"], 2) == round(pair[0]["quality"], 2)
        for lo, hi, violation in discrete["intervals"]:
            assert hi >= lo and (violation is None or violation > 1e-6)


def test_relaxation_on_rotated_window_and_alternative_throw():
    window = dict(kind="WINDOW", z=1, h=1, wkt="POLYGON ((0 0,1 1,0 2,-1 1,0 0))")
    dist = ranges([window, dict(kind="OTHER")])
    assert dist([0, 1, 1.5]) == pytest.approx([0])
    assert dist([1, 0, 3]) == pytest.approx([1.5**0.5])
    b = read("brief")
    for span in b["split"]["spans_m"]:
        q = bound["operating_reaches"](b["devices"][0], b, span)
        assert q == pytest.approx([3.241252, 3.155016, 2.806987], abs=1e-5)


def test_post_trial_design_replay_keeps_all_decisions():
    paired = read("evidence")["submissions"][::2]
    for r, a in zip(paired, read("automatic"), strict=True):
        assert r["arm"] == "bsa" and a["case"] == r["case"]
        assert a["exit"] == 0 and a["passed"] and a["choices_equal"]
        assert a["submitted_sha256"] == r["plan_sha256"]
        assert a["quality"] == r["quality"] and a["checks"] == r["checks"]


def test_no_proposal_in_installed_design_replay():
    data = read("standalone")
    s = data["setup"]
    assert data["candidate"]["sha256"] == s["archive_sha256"]
    assert not data["paired_credit"] and not data["candidate"]["release_published"]
    assert s["command"] == ["Setup.cmd"] and not s["exit_code"]
    assert s["empty_roaming_and_local_profiles"] and not any(
        s["prior_tools_on_path"].values()
    )
    assert s["revit_exit_codes"] == [0] and all(p["accepted"] for p in s["plots"])
    for old, new, issue, locked in zip(
        data["original_command"],
        read("automatic"),
        data["reissues"],
        read("evidence")["submissions"][::2],
        strict=True,
    ):
        assert issue["case"] == locked["case"] == new["case"] == old["case"]
        assert old["sha256"] == new["sha256"] == issue["plan_sha256"]
        assert old["passed"] and new["passed"] and not issue["revit_exit"]
        assert issue["tool"] == "bsa_issue_room_air"
        assert (
            issue["quality"] == locked["quality"]
            and issue["checks"] == locked["checks"]
        )
        assert issue["empty_field_review"] == "review" and issue["pending"] > 0
        assert not any(
            issue[k] for k in ("field_verified", "warnings", "checks_failed", "review")
        )
        for k in ("pages", "editable", "physical_edges", "pipe_edges", "kwh"):
            assert issue[k] == locked["delivery"][k]
        assert (
            len(issue["plots"]) == len(issue["dwgs"]) == issue["visual"]["same_plots"]
        )
        assert issue["visual"]["reviewed"] == [6, issue["pages"]]
        assert not issue["visual"]["scan_alerts"]


def test_heat_pump_spectrum_check_does_not_certify_a_different_product(tmp_path):
    checker = runpy.run_path(str(ROOT / "operating/check_hp_power.py"))
    data = read("hp_power")
    assert data["sha256"] == checker["HASH"]
    assert (
        data["rows_100_to_6300_hz"] + data["rows_100_to_10000_hz"]
        == 6 * data["records"]
    )
    assert not (data["eligible_for_equipment_transfer"] or data["site_verified"])
    assert set(data["spectrum_minus_stated_db_by_row"]) == {"171"}
    assert set(data["five_faces_minus_overall_db_by_row"]) == {"147", "171", "249"}
    wrong = tmp_path / "different.xlsm"
    wrong.write_bytes(b"unrelated")
    with pytest.raises(ValueError, match="edition"):
        checker["read"](wrong)
