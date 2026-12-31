"""A changed receiver balance merits one paired trial with fixed conditions."""

from pathlib import Path
import pytest

from bsa.roomair import radiant_refinement as refinement, radiant_report


def trial(index, zone="A", base=0, rating=0):
    return dict(
        index=index,
        zone=zone,
        option=dict(rated_w=900),
        results=dict(base=dict(failed_h=base), near_rating=dict(failed_h=rating)),
    )


@pytest.mark.parametrize(
    "dest",
    [
        "Timestep,12;Schedule,23;",
        "Timestep,60;Schedule,24;",
        "Timestep,60;Schedule,23;Timestep,60;",
    ],
)
def test_only_the_step_may_change(dest):
    original = "Timestep,12;Schedule,23;"
    refinement.same_input(original, "Timestep,60;Schedule,23;", 12)
    with pytest.raises(ValueError, match="another simulation"):
        refinement.same_input(original, dest, 12)


@pytest.mark.parametrize("old,missing", [(12, False), (60, True), (60, False)])
def test_avoid_unneeded_or_infinite_comparisons(old, missing, monkeypatch):
    def unexpected(*args):
        pytest.fail("No retry allowed")

    monkeypatch.setattr(refinement, "baseline", unexpected)
    data = dict(trials=[trial(1, base=int(missing))])
    settings = dict(simulation=dict(zone_timesteps_per_hour=old))
    refinement.repeat(Path("."), [], [], settings, {}, None, data, None, unexpected)
    result = data["refinement"]
    assert result["reference"] is None and not result["trials"]
    assert result["failed"] == ([1] if missing else [])


def test_retry_only_failed_receivers_one_reference_and_no_change_to_choice(monkeypatch):
    calls = []
    report = {"case": "equal conditions"}
    settings = dict(simulation=dict(zone_timesteps_per_hour=12))
    refined = dict(simulation=dict(zone_timesteps_per_hour=60))

    def baseline(*args):
        calls.append("reference")
        return 7, report, refined

    def run(zone, option, source, reference, inputs):
        assert (option, source, reference, inputs) == (
            dict(rated_w=900),
            7,
            report,
            refined,
        )
        calls.append(zone)
        return trial(6 + len(calls), zone, base=2)

    data = dict(
        trials=[
            trial(3, base=2),
            trial(4, "B", rating=3),
            trial(5, "C"),
            trial(6, "D", base=2, rating=3),
        ]
    )
    decision = dict(selected=2)
    monkeypatch.setattr(refinement, "baseline", baseline)
    refinement.repeat(Path("."), [], [], settings, decision, {}, data, None, run)
    result = data["refinement"]
    assert calls == ["reference", "A", "B", "D"]
    assert result["failed"] == [3, 4, 6]
    assert result["reference"] == 7
    assert decision["selected"] == 2
    assert [v["original"] for v in result["trials"]] == [3, 4, 6]
    assert len(radiant_report.comparisons(data)) == 7
    assert "Control/7" in radiant_report.caption(data, result["trials"][1])
    assert "Rejected" in radiant_report.outcome(result["trials"][1])
    assert settings["simulation"]["zone_timesteps_per_hour"] == 12


def test_minute_solution_cannot_be_selected():
    plan = dict(
        attempts=[{}, dict(radiant={}), dict(minute_reference=0), dict(radiant={})],
        selected=0,
        radiant={},
    )
    assert radiant_report.air_trials(plan)["attempts"] == [{}]
    plan["selected"] = 2
    with pytest.raises(ValueError, match="cannot replace"):
        radiant_report.air_trials(plan)


def test_display_distinguishes_physics_failure_from_numerical_pass():
    record = trial(1)
    record["comparison_pass"] = True
    assert "Hold" in radiant_report.outcome(record)
    record["comparison_pass"] = False
    assert "whole-system" in radiant_report.outcome(record)
    record["results"]["near_rating"]["failed_h"] = 1
    assert "Discard" in radiant_report.outcome(record)


def paired_study():
    return dict(
        selected=0,
        attempts=[
            dict(heating_c=23),
            dict(radiant=dict(key="A", rated_w=900)),
            dict(minute_reference=0),
            dict(radiant=dict(key="A", rated_w=900)),
        ],
        radiant=dict(
            baseline=0,
            installed=False,
            trials=[trial(1, rating=2)],
            refinement=dict(
                original_steps=12,
                failed=[1],
                reference=2,
                trials=[dict(trial(3), original=1)],
            ),
        ),
    )


def test_paired_and_pre_refinement_decisions_preserve_the_installed_air_choice():
    from bsa.roomair import radiant_trials

    study = paired_study()
    assert [x["index"] for x in radiant_trials.checked(study)] == [1, 3]
    assert radiant_trials.selected_air(study) == dict(heating_c=23)
    del study["radiant"]["refinement"], study["attempts"][2:]
    assert radiant_trials.checked(study) == [trial(1, rating=2)]
    del study["radiant"], study["attempts"][1:]
    assert radiant_trials.checked(study) == []


@pytest.mark.parametrize(
    "path,bad",
    [
        (("selected",), -1),
        (("selected",), False),
        (("selected",), 0.0),
        (("selected",), 2),
        (("radiant", "baseline"), False),
        (("radiant", "installed"), 0),
        (("radiant", "trials"), []),
        (("radiant", "trials", 0, "index"), True),
        (("radiant", "trials", 0, "zone"), "B"),
        (("radiant", "trials", 0, "option", "rated_w"), 1200),
        (("radiant", "trials", 0, "results", "base", "failed_h"), -1),
        (("radiant", "refinement", "failed"), []),
        (("radiant", "refinement", "failed"), [True]),
        (("radiant", "refinement", "original_steps"), 60),
        (("radiant", "refinement", "original_steps"), 7),
        (("radiant", "refinement", "reference"), 1),
        (("radiant", "refinement", "trials"), []),
        (("radiant", "refinement", "trials", 0, "original"), 3),
        (("attempts", 2, "minute_reference"), 1),
        (("attempts", 3, "radiant", "supply_c"), 75),
    ],
)
def test_bind_every_water_trial_before_drawing_or_reopening(path, bad):
    study = paired_study()
    item = study
    for key in path[:-1]:
        item = item[key]
    item[path[-1]] = bad
    with pytest.raises(ValueError):
        radiant_report.verify("", study)
    with pytest.raises(ValueError):
        radiant_report.pages(study, None, None, None, None, None)


def test_an_empty_report_cannot_hide_unlisted_water_or_reference_attempts():
    study = paired_study()
    study["radiant"] = dict(baseline=0, installed=False, trials=[])
    with pytest.raises(ValueError, match="Unreported"):
        radiant_report.verify("", study)
    del study["radiant"]
    with pytest.raises(ValueError, match="cannot replace"):
        radiant_report.verify("", study)
