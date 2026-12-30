"""A physical clearance has a different meaning from a clear service opening."""

from copy import deepcopy

import pytest

from bsa.system_design import maintenance


def basis(mode, **zones):
    return dict(source="Test control sides", requirement=mode, zones=zones)


def findings():
    return dict(
        zones={"Z001": dict(assessed=True, clear_hands=["left", "right"]),
               "Z002": dict(assessed=True, clear_hands=["right"])},
        conflicts=[dict(zone="Z002", hand="left", panel="B", overlaps=["duct"])],
    )


@pytest.mark.parametrize("spec, failed", [
    (basis("both"), True),
    (basis("either"), False),
    (basis("specified", Z001="left", Z002="right"), False),
    (basis("specified", Z001="left", Z002="left"), True),
])
def test_access_requirement_is_a_hard_constraint(spec, failed):
    maintenance.validate(spec)
    original = findings()
    result = maintenance.check(spec, deepcopy(original))
    assert result["assessment"] == original
    assert result["metrics"] == dict(access_conflicts=1, rooms_both_sides_clear=1, rooms_without_access=0)
    assert bool(result["failures"]) is failed
    if failed:
        assert result["failures"] == ["Z002 left service access obstructed"]
    item = original["zones"]["Z002"]
    item.update(assessed=False, clear_hands=["left", "right"])
    result = maintenance.check(spec, original)
    assert result["metrics"]["rooms_without_access"] == 1
    assert "no reviewed" in result["failures"][0]


@pytest.mark.parametrize("spec", [
    basis("either", Z002="left"), basis("no_check"), basis("specified"),
    basis("specified", Z002="both"), dict(basis("both"), source=""),
])
def test_invalid_side_policy(spec):
    with pytest.raises(ValueError):
        maintenance.validate(spec)


def test_require_full_room_coverage_and_a_real_side():
    with pytest.raises(ValueError):
        maintenance.check(basis("specified", Z002="right"), findings())
    data = findings()
    data["zones"]["Z002"]["clear_hands"].clear()
    assert maintenance.check(basis("either"), data)["failures"]
    data["zones"]["Z002"]["clear_hands"] = ["diagonal"]
    with pytest.raises(ValueError, match="Unexpected"):
        maintenance.check(basis("either"), data)
