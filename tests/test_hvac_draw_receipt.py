"""Tampering checks on the public pre-review commitments."""

from pathlib import Path
import sys

import pytest

BENCH = Path(__file__).resolve().parents[1] / "benchmarks/independent-hvac"
sys.path.insert(0, str(BENCH))
try:
    import check_draw_receipt as checker
finally:
    sys.path.pop(0)


@pytest.fixture
def receipt():
    return checker.read(BENCH / "repeat-lock.json")


def test_replay(receipt):
    assert checker.verify(receipt) == {
        "case-1": "certh_smarthouse_bim_file.ifc",
        "case-2": "Longyearbyen.ifc",
        "case-3": "Anoeta.ifc",
    }


def test_modified_task(receipt):
    receipt["contract"]["brief"] = "a" * 64
    with pytest.raises(ValueError, match="bytes"):
        checker.verify(receipt)


def test_unrecorded_exclusion(receipt):
    receipt["eligible_files"].remove("Jolastokieta.ifc")
    with pytest.raises(ValueError, match="sample"):
        checker.verify(receipt)


def test_substituted_arm_input_even_with_new_opening_hash(receipt):
    receipt["opening"]["inputs"]["case-2A"] = receipt["opening"]["inputs"]["case-1A"]
    receipt["sha256"]["opening"] = checker.fingerprint(receipt["opening"])
    with pytest.raises(ValueError, match="opening"):
        checker.verify(receipt)


def test_reservation_after_transfer(receipt):
    receipt["reserved_utc"] = "2026-12-16T00:00:00+00:00"
    with pytest.raises(ValueError, match="order"):
        checker.verify(receipt)


def test_swapped_site(receipt):
    receipt["reservation"]["files"]["case-1"] = "Jolastokieta.ifc"
    receipt["sha256"]["reservation"] = checker.fingerprint(receipt["reservation"])
    with pytest.raises(ValueError, match="sample"):
        checker.verify(receipt)
