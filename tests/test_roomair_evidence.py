"""The recorded comparison must remain independently reproducible and keep its failures."""

import json
from pathlib import Path
import runpy

import pytest


folder = Path(__file__).resolve().parents[1] / "benchmarks/roomair"
check = runpy.run_path(str(folder / "verify_evidence.py"))["check"]


@pytest.fixture
def evidence():
    return json.loads((folder / "evidence.json").read_bytes())


def test_frozen_score(evidence):
    result = check(evidence)
    for arm in ("bsa", "stock"):
        assert result[arm]["limited_pass"] == 2
        assert result[arm]["checks"] == 261
        assert result[arm]["pmv_ok"] == 40
        assert result[arm]["sensitivity_ok"] == 34
    assert not result["native_files_rechecked"]
    assert result["follow_up_kwh_delta"] == pytest.approx(-152.13356)


@pytest.mark.parametrize(
    "path, value, error",
    [
        (("results", 0, "input_sha256"), "different", "common input"),
        (("results", 4, "limited_pass"), True, "screen"),
        (("visual", 1, "accepted"), False, "inspection"),
        (("post_freeze", "prior_plan_sha256"), "other", "conditional comparison"),
        (("results", 0, "independent", "physical_edges"), 31, "delivery"),
        (("results", 0, "electricity_kwh"), 13100.81, "annual check"),
    ],
)
def test_reject_changed_evidence(evidence, path, value, error):
    obj = evidence
    for key in path[:-1]:
        obj = obj[key]
    obj[path[-1]] = value
    with pytest.raises(ValueError, match=error):
        check(evidence)
