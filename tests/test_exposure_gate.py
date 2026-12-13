"""A missing or visually rejected control never proves better engineering."""

from pathlib import Path
import runpy

import pytest


gate = runpy.run_path(
    str(
        Path(__file__).resolve().parents[1]
        / "benchmarks/split-system/verify_evidence.py"
    )
)["gate"]


@pytest.fixture
def records():
    cases, rows, visual = [], [], {}
    for i, use in enumerate(("commercial", "mixed", "housing")):
        levels = 1 if i == 0 else 3
        n = 1 if i == 0 else 6
        cases.append(
            dict(case=i, input=i, site=i, building=i, use=use, levels=levels, rooms=n)
        )
        for slot, arm in (("A", "bsa"), ("B", "stock")):
            label = f"{i}/{slot}"
            plots = [label + str(j) for j in range(levels * 2)]
            files = [label, *plots]
            visual.update(
                {
                    path: dict(accepted=True, note="fixture", sha256=path)
                    for path in files
                }
            )
            rows.append(
                dict(
                    case=i,
                    slot=slot,
                    arm=arm,
                    model=1,
                    building=i,
                    input_sha256=i,
                    passed=True,
                    inputs_unchanged=True,
                    limited_pass=True,
                    exit_code=0,
                    checks=levels * 9 + 39 * n + 2,
                    failures=[],
                    visual=dict.fromkeys(files, True),
                    energy_kwh=1,
                    worst_dba=42 if arm == "bsa" else 43,
                    quality=90 if arm == "bsa" else 89,
                    rooms=[
                        dict(
                            clean=1,
                            filtered=1,
                            far_m=3,
                            length_m=2,
                            loaded_t50_m=3,
                            score=77,
                            comfort="pass",
                            unmet_h=0,
                        )
                        for _ in range(n)
                    ],
                    delivery=dict(
                        completed=True,
                        editable=10 * n,
                        physical_edges=4 * n,
                        pipe_edges=6 * n,
                        dwgs=plots,
                        plots=plots,
                        report=label,
                        field_verified=False,
                        kwh=dict(base=1),
                        review=[],
                        checks_failed=[],
                    ),
                )
            )
    return dict(
        frozen=dict(study="exposure", revision="fixture", cases=cases),
        submissions=rows,
        visual=visual,
        candidate=dict(sha256="test", commit="fixture"),
        tools=dict(stock=[1, False], bsa=[1, True]),
        setup=dict(
            exit_code=0,
            revit_exit_codes=[0],
            empty_roaming_and_local_profiles=True,
            prior_tools_on_path={"python": False},
            archive_sha256="test",
            sheets=1,
            plots=[dict(accepted=True)],
        ),
    )


def test_count_comparable_issues_only(records):
    assert gate(records)["ready"]
    for i in (1, 3):
        row = records["submissions"][i]
        row["limited_pass"] = False
        key = next(iter(row["visual"]))
        row["visual"][key] = records["visual"][key]["accepted"] = False
        decision = gate(records)
        assert decision["wins"] == decision["valid_pairs"] == 3 - (i + 1) // 2
        assert decision["ready"] == (i == 1)


def test_missing_storey_or_drawing(records):
    records["frozen"]["cases"][1]["levels"] = 2
    with pytest.raises(ValueError, match="exposure scope"):
        gate(records)
    records["frozen"]["cases"][1]["levels"] = 3
    records["submissions"][2]["delivery"]["plots"].pop()
    with pytest.raises(ValueError, match="installation"):
        gate(records)


def test_reject_incomplete_source_check(records):
    records["submissions"][4]["checks"] -= 1
    with pytest.raises(ValueError, match="technical checks"):
        gate(records)
