"""Resolution changes require paired annual evidence."""

from copy import deepcopy

import pytest

from bsa.roomair import energy
from bsa.split_system import revision


def test_named_storey_minute_resolution_and_legacy_override():
    assert energy.zone_steps({}) == 4
    assert energy.zone_steps({"ifc": {"rooms": {}}}) == 4
    brief = {"ifc": {"scope": {}}, "simulation": {}}
    assert energy.zone_steps(brief) == 60
    for n in (4, 6, 12, 30, 60):
        brief["simulation"]["zone_timesteps_per_hour"] = n
        assert energy.zone_steps(brief) == n
    for bad in (None, True, "4", 0, -10, 7, 120, 60.0):
        brief["simulation"]["zone_timesteps_per_hour"] = bad
        with pytest.raises(ValueError, match="timesteps"):
            energy.zone_steps(brief)


def test_mismatched_prior_timestep_requires_a_new_baseline():
    b = dict(
        ifc={"scope": {}},
        split={"low_tap_reach": True},
        simulation={"epw_sha256": "a" * 64},
    )
    previous = dict(model={}, brief=deepcopy(b), annual={"base": {}})
    with pytest.raises(ValueError, match="same EnergyPlus"):
        revision.plan({}, b, [], previous)
    previous["annual"]["base"]["zone_timesteps_per_hour"] = 60
    b["simulation"]["zone_timesteps_per_hour"] = 12
    with pytest.raises(ValueError, match="same EnergyPlus"):
        revision.plan({}, b, [], previous)
