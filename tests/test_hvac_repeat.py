"""Redacted repeat evidence must keep every failed issue and the change."""

from pathlib import Path
import sys

import pytest

BENCH = Path(__file__).resolve().parents[1] / "benchmarks/independent-hvac"
sys.path.insert(0, str(BENCH))
try:
    import check_repeat as replay
finally:
    sys.path.pop(0)


@pytest.fixture
def inputs():
    return tuple(
        replay.read(BENCH / name)
        for name in ("repeat-results.json", "repeat-totals.json")
    )


def test_replay_keeps_nulls_and_signed_differences(inputs):
    result = replay.verify(*inputs)
    assert result["case-3"]["initial"]["duct_skin_m2"] is None
    assert result["case-3"]["revision"]["receptor_dba"] is None
    assert result["case-3"]["revision"]["unmet_h"]["relative_pct"] is None
    assert result["case-1"]["initial"]["hvac_kwh"]["relative_pct"] == pytest.approx(
        5.00218633
    )
    assert result["case-2"]["revision"]["hvac_kwh"]["delta"] < 0
    assert set(result["case-1"]["initial"]["comfort_pct"]) == {"delta"}
    assert set(result["case-2"]["initial"]["receptor_dba"]) == {"delta"}


def test_cannot_reuse_an_attempt(inputs):
    records = inputs[0]["records"]["case-1"]
    records["revision"]["control"]["attempt"] = records["initial"]["control"]["attempt"]
    with pytest.raises(ValueError, match="Duplicate attempt"):
        replay.verify(*inputs)


def test_reject_replacement_metric_without_rescoring(inputs):
    inputs[0]["records"]["case-3"]["initial"]["augmented"]["diagnostic"][
        "duct_skin_m2"
    ] = 0
    with pytest.raises(ValueError, match="redacted record"):
        replay.verify(*inputs)


@pytest.mark.parametrize(
    ("key", "message"),
    [
        ("physical_pairs", "reopened counts"),
        ("terminal_zero", "issue totals"),
        ("change", "rejected"),
        ("review", "Wrong study"),
        ("wins", "Changed decision"),
    ],
)
def test_invalid_revisions(inputs, key, message):
    rows, totals = inputs
    row = rows["records"]["case-1"]["revision"]["augmented"]
    if key == "wins":
        totals["comparison"][key] = 1
    elif key == "review":
        totals[key] = rows["revision"]
    elif key == "change":
        del row["gates"][key]
    elif key == "terminal_zero":
        row["deliveries"][key] -= 1
    else:
        row[key] += 1
    with pytest.raises(ValueError, match=message):
        replay.verify(*inputs)
