"""The outdoor plant search cannot change the rest of a released design."""

from copy import deepcopy
import json
from pathlib import Path

import pytest

from bsa.plant import routed_capacity as capacity


def test_identify_recirculation_by_both_air_paths(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_routed_capacity as qa

    plant = dict(
        circuits={
            tag + sys: dict(unit=tag, system=sys)
            for tag, pair in (("Fresh", ("S", "OA")), ("Local", ("S", "E")))
            for sys in pair
        },
        services={
            tag: dict(dx=dict(passage=dict(room="N"), selection=tag))
            for tag in ("Fresh", "Local")
        },
    )
    assert qa.local_dx(plant, "N")["selection"] == "Local"
    with pytest.raises(ValueError):
        qa.local_dx(plant, "West")
    plant["circuits"]["FreshOA"]["system"] = "E"
    with pytest.raises(ValueError):
        qa.local_dx(plant, "N")


def sample():
    group = dict(
        dx=dict(selection="Base", source="Initial", basis="brief"),
        cooling_w=1300,
        heating_w=1400,
        reselection=dict(
            basis="assumption",
            source="Same casing and ratings at stated lengths",
            net_at_runs=True,
            same_installation=True,
            allowance_h=0,
            options=[
                dict(selection="Next", cooling_w=1300, heating_w=1500),
                dict(selection="Last", cooling_w=1300, heating_w=1600),
            ],
        ),
    )
    spec = dict(
        plant={"Zone": group},
        exterior=dict(powers_dba=dict(outdoor=dict(Base=61, Next=61, Last=61))),
        units=[dict(selection="Cabinet", heating_w=1550, cooling_w=1200)],
        simulation=dict(awake_hours=[10]),
    )
    source = dict(
        services={"Air": dict(dx=dict(group["dx"], target="OD"))},
        controls_test={"duty": 160},
    )
    study = dict(brief=spec, rooms={"Zone": dict(plant_choice={})})
    return source, study


def rebuild(source, study):
    study["issued"] = {
        "Zone": dict(unit="Air", selection="Cabinet", plant=dict(targets={"dx": "OD"}))
    }
    return dict(
        room_layout=study,
        services=dict(pipes={}),
        service_design=dict(groups=source["services"]),
    )


def test_check_first_adequate_outdoor_pair_against_authorised_net_ratings(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_routed_capacity as qa

    _, study = sample()
    spec = study["brief"]
    group = spec["plant"]["Zone"]
    capacity.validate(spec, "Zone", group)
    original = deepcopy(group)
    need = dict(cooling_w=1200, heating_w=1450)
    pair = capacity.starting_pair(group, need, "Air")
    assert pair["dx"] == dict(
        selection="Next", source=group["reselection"]["source"], basis="assumption"
    )
    assert group == original
    qa.check_start(group, pair["dx"], need, False, "Zone")
    for oversized in (False, True):
        item = group if not oversized else capacity.product(group, "Last")
        with pytest.raises(ValueError, match="Unexplained starting product"):
            qa.check_start(group, item["dx"], need, False, "Zone")
        if oversized:
            qa.check_start(group, item["dx"], need, True, "Zone")
        else:
            with pytest.raises(ValueError, match="Unexplained starting product"):
                qa.check_start(group, item["dx"], need, True, "Zone")
    with pytest.raises(ValueError, match="rating basis"):
        qa.check_start(group, dict(pair["dx"], source="Changed"), need, False, "Zone")
    for field in ("cooling_w", "heating_w"):
        with pytest.raises(ValueError, match="unit capacity at Air"):
            capacity.starting_pair(group, dict(need, **{field: 1700}), "Air")
    assert capacity.starting_pair(group, dict(need, heating_w=1400), "Air") == original
    del group["reselection"]
    with pytest.raises(ValueError, match="unit capacity at Air"):
        capacity.starting_pair(group, need, "Air")


def results(peak=1400, limited=1.0, fault=False):
    def state(q):
        local = dict(
            occupied_limited_h=q,
            peak=dict(cooling_w=900, heating_w=peak),
            cooling_w=1200,
            heating_w=peak,
        )
        one = dict(issues=[], unmet_h=0, hvac_kwh=110, units=dict(Local=local))
        return dict(
            result=dict(
                rooms={
                    "Zone": one,
                    "Other": dict(one, issues=["humidity"] if fault else []),
                }
            )
        )

    return dict(declared=state(0), outdoors=state(limited))


@pytest.mark.parametrize(
    "fault",
    [
        "source",
        "net_at_runs",
        "same_installation",
        "allowance_h",
        "silence",
        "louder",
        "ambiguous",
        "equal",
        "derate",
        "unbounded",
        "missing_climate",
        "unsupported",
        "invalid",
        "unlisted_field",
    ],
)
def test_only_compatible_approved_options(fault):
    _, study = sample()
    spec = study["brief"]
    group = spec["plant"]["Zone"]
    capacity.validate(spec, "Zone", group)
    cfg = group["reselection"]
    if fault in ("net_at_runs", "same_installation"):
        cfg[fault] = 1
    elif fault == "source":
        cfg["source"] = " "
    elif fault == "allowance_h":
        cfg[fault] = -1
    elif fault == "missing_climate":
        del spec["simulation"]
    elif fault == "unsupported":
        cfg["basis"] = "unknown"
    elif fault == "silence":
        del spec["exterior"]["powers_dba"]["outdoor"]["Last"]
    elif fault == "louder":
        spec["exterior"]["powers_dba"]["outdoor"]["Next"] = 64
    else:
        cfg["options"][1].update(
            {
                "ambiguous": dict(selection="Base"),
                "equal": dict(heating_w=1500),
                "derate": dict(cooling_w=1299),
                "unbounded": dict(heating_w=float("inf")),
                "invalid": dict(selection="BAD\nMODEL"),
                "unlisted_field": dict(size=[0, 0, 0]),
            }[fault]
        )
    with pytest.raises(ValueError):
        capacity.validate(spec, "Zone", group)


def test_rebuild_only_matching_outdoor_product(tmp_path, monkeypatch):
    source, study = sample()
    plan = rebuild(source, study)
    original = deepcopy((source, study))
    annual = dict(combined=results(), protected=["Other"], controls={})
    log = tmp_path / "annual" / "combined"
    log.mkdir(parents=True)

    def simulate(candidate):
        log.mkdir()
        k = capacity.choices(candidate)["Zone"]
        return results(1500, 0.1) if k == "Next" else results(1550, 0)

    revised, layout, p = capacity.recover(
        tmp_path, source, study, plan, annual, rebuild, simulate
    )
    assert original == (source, study)
    assert capacity.choices(p) == {"Zone": "Last"}
    assert revised["services"]["Air"]["dx"]["selection"] == "Last"
    assert layout["rooms"]["Zone"]["plant_choice"]["upgrade"] == "Last"
    assert revised["controls_test"] == source["controls_test"]
    assert [t["products"]["Zone"] for t in annual["capacity_trials"]] == [
        "Base",
        "Next",
    ]
    assert capacity.step(p, annual) == {}
    assert (log.parent / "capacity-0").is_dir() and (log.parent / "capacity-1").is_dir()

    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_routed_capacity as qa

    annual["issued"] = deepcopy(annual["combined"])
    text = []
    for i, (option, heat, minutes) in enumerate(
        (("Base", 1400, 60), ("Next", 1500, 6), ("Last", 1550, 0)), 1
    ):
        for miss in (0, minutes):
            text.extend(
                [
                    "Zone",
                    "OD",
                    str(i),
                    option,
                    f"1200 / {heat}",
                    f"{miss:.3f}",
                    "0.000",
                    "0.000",
                    "110.000",
                    "Issued" if i == 3 else "Trial",
                ]
            )

    def read():
        return qa.record(
            study["brief"],
            source,
            layout["issued"],
            revised,
            annual,
            text,
            {"Zone": dict(cooling_w=1050, heating_w=1300)},
        )

    baseline, stages, final = read()
    assert baseline["plant"]["Zone"]["heating_w"] == 1400
    assert stages["capacity-1"]["plant"]["Zone"]["heating_w"] == 1500
    assert final["plant"]["Zone"]["heating_w"] == 1600
    revised["controls_test"]["duty"] += 1
    with pytest.raises(ValueError, match="authorised"):
        read()
    revised["controls_test"]["duty"] -= 1
    text[-1] = "Trial"
    with pytest.raises(ValueError, match="Printed"):
        read()
    text[-1] = "Issued"
    annual["capacity_trials"][0]["changes"]["Zone"] = "Last"
    with pytest.raises(ValueError, match="Unjustified"):
        read()


@pytest.mark.parametrize(
    "fault",
    [
        "protected",
        "partial",
        "indoor",
        "no_peak",
        "worse",
        "unhelpful",
        "pipes",
        "no_option",
    ],
)
def test_failed_capacity_search_preserves_original_and_diagnostics(tmp_path, fault):
    source, study = sample()
    group = study["brief"]["plant"]["Zone"]
    if fault == "indoor":
        study["brief"]["units"][0]["heating_w"] = 1400
    if fault == "no_option":
        group["reselection"]["options"].pop()
    plan = rebuild(source, study)
    before = deepcopy((source, plan))
    annual = dict(
        combined=results(1380 if fault == "no_peak" else 1400),
        protected=["Zone"] if fault == "protected" else [],
        controls={},
    )
    root = tmp_path / "annual" / "combined"
    root.mkdir(parents=True)

    def build(src, layout):
        p = rebuild(src, layout)
        if fault == "pipes":
            p["services"]["pipes"]["G"] = {"m": 4}
        return p

    def simulate(p):
        root.mkdir()
        if fault == "partial":
            raise ValueError("Incomplete annual simulation")
        return results(1500, 1 if fault == "unhelpful" else 0.3, fault == "worse")

    with pytest.raises(ValueError):
        capacity.recover(tmp_path, source, study, plan, annual, build, simulate)
    assert before == (source, plan)
    stopped = json.loads((tmp_path / "capacity-hold.json").read_text())
    assert not stopped["design_accepted"] and stopped["reason"]


def test_retain_approved_product_or_stop_on_unknown_product():
    source, study = sample()
    group = study["brief"]["plant"]["Zone"]
    group["reselection"]["allowance_h"] = 1
    plan = rebuild(source, study)
    assert not capacity.step(plan, dict(combined=results(), protected=[]))
    with pytest.raises(ValueError, match="Unapproved"):
        capacity.product(group, "Unlisted")
