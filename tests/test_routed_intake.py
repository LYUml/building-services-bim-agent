"""Invented, same-envelope outdoor treatment choices."""

from copy import deepcopy

import pytest
from bsa.plant import routed_annual, routed_intake as intake


def sample():
    base = dict(sensible_w=400, latent_w=400, cooling_w=750, heating_w=1100)
    coil = dict(base, code="HX2", sensible_w=700, latent_w=600, cooling_w=1200)
    return dict(
        ventilation=dict(intake=base),
        simulation=dict(
            intake_coils=dict(
                source="test",
                basis="assumption",
                allowance_h=0,
                same_assembly=True,
                options=[coil],
            ),
            awake_hours=[9],
            targets=[dict(summer=23, winter=24), dict(summer=24, winter=23)],
        ),
    )


@pytest.mark.parametrize(
    "fault",
    [
        dict(code="base"),
        dict(code=""),
        dict(code="unlisted device"),
        dict(pressure_pa=70),
        dict(sensible_w=399),
        dict(latent_w=1250),
        dict(heating_w=True),
        dict(cooling_w=float("nan")),
        dict(sensible_w=400, latent_w=400, cooling_w=750),
    ],
)
def test_only_distinct_declared_thermal_upgrades(fault):
    spec = sample()
    intake.validate(spec)
    spec["simulation"]["intake_coils"]["options"][0].update(fault)
    with pytest.raises(ValueError):
        intake.validate(spec)


@pytest.mark.parametrize(
    "fault",
    [
        dict(basis="field"),
        dict(source=" "),
        dict(allowance_h=366),
        dict(same_assembly=False),
        dict(options=[]),
    ],
)
def test_require_authority_for_a_fixed_pressure_and_cabinet(fault):
    spec = sample()
    spec["simulation"]["intake_coils"].update(fault)
    with pytest.raises(ValueError):
        intake.validate(spec)


def test_trials_and_application():
    spec = sample()
    cfg = spec["simulation"]
    initial = dict(
        machines=dict(Outside=dict(tag="Intake", **spec["ventilation"]["intake"]))
    )
    for rank, option, target in intake.trials(cfg):
        assert intake.target(dict(machines={}), cfg, option, target) == target
        r = deepcopy(initial)
        t = r["targets"] = intake.target(r, cfg, option, target)
        intake.apply(r, cfg)
        assert r["machines"]["Outside"]["sensible_w"] == (700 if rank else 400)
        assert t["coil"] == ("HX2" if rank else "Base")
        assert intake.notes({"U": t}) == {"Intake": " | Coil " + t["coil"]}
        t["intake"] = "other"
        with pytest.raises(ValueError, match="Wrong outdoor"):
            intake.apply(r, cfg)


def test_exhaust_existing_coil_first_and_keep_original_when_infeasible():
    def trial(rank, cost, flags):
        return dict(
            controls={"U": dict(summer=23, winter=24)},
            assembly_rank=rank,
            cases={
                c: dict(result=dict(rooms={"R": dict(issues=f, hvac_kwh=cost)}))
                for c, f in zip(("declared", "outdoors"), flags)
            },
        )

    fail = trial(0, 15, [["intake"], []])
    base = trial(0, 14, [[], []])
    replacement = trial(1, 13, [[], []])

    def select(*rows):
        return routed_annual.choose(rows, {"R": "U"})["R"]

    assert select(fail, base, replacement)["trial"] == 1
    assert select(fail, replacement)["trial"] == 1
    decision = select(fail, trial(1, 10, [[], ["humidity"]]))
    assert decision["trial"] == 0 and not decision["feasible_trials"]
