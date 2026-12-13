"""Keep the post-trial bounds and the original tie separate from any new study."""

import itertools
import json
import math
from pathlib import Path
import runpy

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1] / "benchmarks"
study = ROOT / "exposure"
gate = runpy.run_path(str(ROOT / "split-system/verify_evidence.py"))["gate"]
bounds = runpy.run_path(str(study / "ceiling.py"))


def read(name):
    return json.loads((study / (name + ".json")).read_bytes())


def test_installed_issues_are_reproductions_only():
    verify = runpy.run_path(str(study / "verify_install.py"))["verify"]
    verify(read("installed"))
    for path, value in (
        (("gate", "ready"), True),
        (("candidate", "release_published"), True),
        (("setup", "prior_tools_on_path", "python"), "prior"),
        (("setup", "revit_exit_codes"), [1]),
        (("inspection", 2, "only_digests"), False),
        (("readback", "paired_credit"), True),
        (("readback", "reissues", 0, "field_verified"), True),
        (("readback", "reissues", 1, "drawings"), []),
        (("readback", "reissues", 1, "automatic_plan"), "altered"),
        (("readback", "reissues", 2, "rating", "warning_counts", "base"), 0),
        (("readback", "reissues", 2, "kwh", "near_rating"), 0),
    ):
        data = read("installed")
        node = data
        for k in path[:-1]:
            node = node[k]
        node[path[-1]] = value
        with pytest.raises(ValueError, match="Split evidence mismatch"):
            verify(data)


def test_actual_exposure_tie():
    record = read("evidence")
    result = gate(record)
    assert result == record["gate"]
    assert result["valid_pairs"] == result["passed"] == 3
    assert not result["ready"] and result["wins"] == 0
    bound = read("ceiling")
    assert bound["revision"] == record["frozen"]["revision"]
    assert not bound["release_credit"]
    for auto, item in zip(read("automatic"), bound["technical_bounds"], strict=True):
        q = next(
            r
            for r in record["submissions"]
            if r["case"] == auto["case"] and r["arm"] == "bsa"
        )
        assert q["building"] == item["building"]
        assert auto["exit"] == 0 and auto["choices_equal"] and auto["passed"]
        assert auto["submitted_sha256"] == q["plan_sha256"]
        assert (
            auto["quality"]
            == q["quality"]
            == item["scores"]["stock"]
            == item["scores"]["bsa"]
        )
        proof = item["discrete"]
        assert proof["closed"] and round(proof["target"], 2) == round(q["quality"], 2)
        assert proof["target"] == pytest.approx(q["quality"] + 1e-4, abs=1e-10)
        for lo, hi, violation in proof["intervals"]:
            assert hi >= lo and (violation is None or violation > 1e-6)


def test_independent_bounds_never_exclude_an_attainable_design():
    rng = np.random.default_rng(576)
    for trial in range(18):
        n = 1 + trial % 4
        groups = [
            (rng.uniform(50, 80, 4), rng.uniform(0.04, 23, (4, 4)) * 10**3.5, 4)
            for _ in range(n)
        ]

        def value(choices):
            peak = max(sum(g[1][i] for g, i in zip(groups, choices, strict=True)))
            return sum(g[0][i] for g, i in zip(groups, choices, strict=True)) / n + min(
                20, 55 - 10 * math.log10(peak)
            )

        best = max(value(choices) for choices in itertools.product(range(4), repeat=n))
        assert bounds["relaxed"](groups, 55, best, iterations=8)["upper"] >= best
        assert not bounds["discrete"](groups, 55, best - 0.001)["closed"]
        assert bounds["discrete"](groups, 55, best + 0.001)["closed"]
