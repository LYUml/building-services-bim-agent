"""Small optical counterexamples with exact room and circuit identities."""

from copy import deepcopy
from math import inf, nextafter
from types import SimpleNamespace

import pytest

from bsa import workspace
from bsa.optimization.optics import Optics
from bsa.readback.codec import load_json
from bsa.system_design import room_selection

EXAMPLES = workspace.ROOT / "examples"
DEMO = EXAMPLES / "optimization"
IES = EXAMPLES / "lighting/synthetic-1000cd.ies"


def case():
    optics = load_json(DEMO / "office-layouts.json")
    annual = load_json(DEMO / "annual-config.json")
    annual["project"]["building"].pop("windows", None)
    # Opposite patterns across the first two rooms. The third grid is repeated.
    optics.update(baseline="west", power_basis="replace_template_zone_lpd_from_ies_input_watts",
                  layouts=dict(west=dict(Office=[1, 1], East=[2, 1], Annex=[1, 1]),
                               east=dict(Office=[2, 1], East=[1, 1], Annex=[1, 1])))
    study = Optics(optics, annual, IES, None)

    def measured(scene):
        n = len(scene["luminaires"])
        return dict(photometry={v["id"]: deepcopy(study.metadata) for v in scene["luminaires"]},
                    engine_version="test", executable_sha256={}, support_cal_sha256={}, rgb_to_lux="same",
                    sensors=[{"total_lux": n * 500}], minimum_lux=n * 300,
                    minimum_over_average=.6, average_lux=n * 500,
                    checks=dict(average=True, minimum=True, uniformity=True, numerical_stability=True))

    study.room_reports = {k: [measured(s) for s in scenes] for k, scenes in study.scenes.items()}
    site = dict(to_model=dict(x_axis=[1, 0, 0], y_axis=[0, 1, 0], origin_m=[0, 0, 0]), obstacles=[])
    domain = SimpleNamespace(grid=SimpleNamespace(site=site), trees={}, layouts={"one": {"trees": []}})
    settings = load_json(DEMO / "office-annual-distribution.json")["distribution"]["operation"]["lighting"]
    settings["room_selection"] = dict(method="fewest_fixtures", boundary="independent_opaque_rooms",
                                      source="Test isolated observations.", max_combinations=4)
    policy = dict(constraints=[dict(metric="lowest_room_average_lux", op=">=", value=500, unit="lx"),
                               dict(metric="electricity_kwh", op="<=", value=0, unit="kWh")])
    return domain, study, settings, policy


def test_real_grids_and_inclusive_limits_without_combining_different_rooms():
    data = case()
    audit, chosen = room_selection.choose(*data)
    assert audit["tested"] == audit["counts"]["eligible"] == 4
    assert audit["distinct_grids"] == dict(Office=2, East=2, Annex=1)
    assert audit["added"] == "room_minimum"
    assert [(r.zone, r.layout) for r in chosen] == [("Office", "west"), ("East", "east"), ("Annex", "west")]
    assert [v.density for v in chosen] == [40 / 48, 40 / 30, 40 / 24]
    assert audit["metrics"]["luminaire_count"] == 3
    assert audit["metrics"]["lighting_density_w_m2"] == 120 / 102
    data[-1]["constraints"][0]["value"] = nextafter(500, inf)
    audit, chosen = room_selection.choose(*data)
    assert not chosen and audit["counts"] == dict(optical_limits=4)
    assert audit["selected"] is audit["added"] is None


def test_one_local_numerical_failure_can_make_an_original_layout_best():
    data = case()
    data[1].room_reports["west"][0]["checks"]["numerical_stability"] = False
    audit, _ = room_selection.choose(*data)
    assert audit["counts"] == dict(room_or_supply=2, eligible=2)
    assert audit["selected"] == "east" and audit["added"] is None


def test_room_choices_need_a_common_supply_layout(monkeypatch):
    data = case()
    data[0].trees.update(left="A", right="B")
    data[0].layouts = {k: dict(trees=[k]) for k in data[0].trees}

    def clashes(grid, tree, lamps, gap):
        zone = lamps[0]["id"].split("-")[0]
        if len(lamps) == 1 and (tree, zone) in (("A", "Office"), ("B", "East")):
            return ["Fixture blocks this route"]
        return []

    monkeypatch.setattr(room_selection.fixtures, "conflicts", clashes)
    audit, _ = room_selection.choose(*data)
    assert audit["counts"] == dict(room_or_supply=1, eligible=3)
    assert audit["metrics"]["luminaire_count"] == 4
    assert len(audit["compatible_supply"]) == 1


@pytest.mark.parametrize("defect,match", [
    ("boundary", "opaque"), ("windows", "windows"), ("door", "openings"), ("axes", "aligned"),
    ("rotation", "orientation"), ("shade", "Opaque room"), ("reflectance", "context"),
    ("sensors", "sensors"), ("distribution", "photometry"), ("watts", "watts"),
    ("zone_power", "fixture watts"), ("method", "method"), ("transfer", "different room"),
    ("budget", "budget"), ("repeated", "inconsistent"), ("missing_check", "checks"),
])
def test_incompatible_evidence_cannot_be_composed(defect, match):
    domain, study, settings, policy = case()
    info = settings["room_selection"]
    site = domain.grid.site
    scene = study.scenes["east"][0]
    reading = study.room_reports["east"][0]
    ies = next(iter(reading["photometry"].values()))
    {
        "boundary": lambda: info.update(boundary="borrowed_light"),
        "windows": lambda: study.config["project"]["building"].update(windows=[dict(interior=True)]),
        "door": lambda: site["obstacles"].append(dict(kind="IfcDoor")),
        "axes": lambda: site["to_model"].update(y_axis=[1, 0, 0]),
        "rotation": lambda: scene["luminaires"][0].update(yaw_deg=90),
        "shade": lambda: scene["room"].update(obstruction=[1, 3, 4]),
        "reflectance": lambda: scene["room"].update(ceiling_reflectance=.2),
        "sensors": lambda: scene["sensors"].pop(),
        "distribution": lambda: ies.update(sha256="f" * 64),
        "watts": lambda: ies.update(input_watts=55),
        "zone_power": lambda: study.config["options"]["lighting"]["east"].update(Office=999),
        "method": lambda: reading.update(engine_version="other"),
        "transfer": lambda: scene.update(name="East"),
        "budget": lambda: info.update(max_combinations=3),
        "repeated": lambda: study.room_reports["east"][2].update(minimum_lux=100),
        "missing_check": lambda: reading["checks"].pop("numerical_stability"),
    }[defect]()
    with pytest.raises(ValueError, match=match):
        room_selection.choose(domain, study, settings, policy)


def test_shared_cable_requires_coincident_currents_for_the_new_grid():
    pytest.importorskip("numpy")
    from bsa.radial_design.profiles import Profile

    data = dict(power_factor=1, supply_voltage_v=200)
    rooms = {"west": [400, 400], "east": [200, 0]}
    trunk = [dict(rooms=["west", "east"], loop_ohm=.5, design_a=5)]
    profile = Profile(rooms, data)
    # The trunk sees 3 A then 2 A. Independent room losses omit the cross term.
    assert profile.loss_kwh(trunk) == pytest.approx((9 + 4) * .5 / 1000)
    assert sum(Profile({k: v}, data).loss_kwh([dict(trunk[0], rooms=[k])])
               for k, v in rooms.items()) == pytest.approx(.0045)
    reduced = Profile(dict(rooms, east=[160, 0]), data)
    meters = reduced.replay(trunk, booster_w=0)
    assert meters["cable_loss_kwh"] == pytest.approx((2.8**2 + 2**2) * .5 / 1000)
    assert meters["import_kwh"] == pytest.approx(.96 + .00592)


@pytest.mark.parametrize("ignored", [None, [], ["column"], ["column", "column"], ["column", "old"]])
def test_shadows_cannot_be_excluded_silently(ignored):
    domain, study, settings, policy = case()
    site = domain.grid.site
    site["obstacles"] = [dict(id="column", kind="COLUMN"), dict(id="new", kind="OBSTACLE")]
    if ignored is not None:
        settings["room_selection"]["ignore_shadows_from"] = ignored
    with pytest.raises(ValueError, match="every excluded shadow"):
        room_selection.choose(domain, study, settings, policy)


def test_named_shadow_exclusion_keeps_physical_light_clearance():
    domain, study, settings, policy = case()
    x, y, z = study.scenes["west"][0]["luminaires"][0]["position_m"]
    outline = [[x + dx, y + dy, z - .1] for dx, dy in ((-.2, -.2), (.2, -.2), (.2, .2), (-.2, .2))]
    domain.grid.site["obstacles"] = [dict(id="column", kind="COLUMN", loops_m=[outline], height_m=.3)]
    settings["room_selection"]["ignore_shadows_from"] = ["column"]
    audit, chosen = room_selection.choose(domain, study, settings, policy)
    assert audit["counts"] == dict(room_or_supply=2, eligible=2)
    assert chosen[0].layout == "east"


@pytest.mark.parametrize("evaluations,jobs,message", [
    (2, 3, "needs 3 evaluations"),
    (3, 2, "3 distinct annual inputs exceed"),
])
def test_new_layout_respects_both_declared_budgets_before_dispatch(
        evaluations, jobs, message, monkeypatch, tmp_path):
    from bsa.system_design import thermal

    # The first two layouts have equal total watts and different room loads.
    loads = dict(a=dict(west=4, east=6), b=dict(west=6, east=4))
    lights = SimpleNamespace(config=dict(options=dict(lighting=loads)))
    lights.prepare = lambda *args, **kwargs: loads.update(room_minimum=dict(west=4, east=4))
    operation = dict(option_items={}, max_simulations=jobs, zones={"W": "west", "E": "east"})
    trees = [dict(outlets=["W", "E"])]
    cases = [dict(design=dict(command_pa=100), fan="f")]
    rooms = {"W": dict(flow_l_s=10), "E": dict(flow_l_s=15)}
    domain = SimpleNamespace(book=None, grid=SimpleNamespace(rooms=rooms),
                             config=dict(operation=operation, fans={"f": dict(efficiency=.6)}),
                             variables=dict(lighting=list(loads)), baseline=dict(lighting="a"),
                             units=dict(watts="W"), assemble=lambda _: (trees, cases))
    policy = dict(source="Test", search=dict(method="exact", max_evaluations=evaluations),
                  objectives=dict(watts=dict(unit="W", sense="min", weight=1, scale=1)), constraints=[])
    annual = object.__new__(thermal.Thermal)
    annual.operation, annual.lights = operation, lights
    annual.jobs = SimpleNamespace(files={"model": "unused"})
    annual.variables = dict(lighting=list(loads))
    annual.requests, annual.assigned = {}, {}
    monkeypatch.setattr(thermal, "evaluation", lambda *_a, **_k: pytest.fail("annual jobs must not run"))
    with pytest.raises(ValueError, match=message):
        annual.prepare(domain, tmp_path, policy, False, 1)
    assert annual.variables == domain.variables == {"lighting": ["a", "b", "room_minimum"]}
    assert operation["max_simulations"] == jobs and policy["search"]["max_evaluations"] == evaluations
