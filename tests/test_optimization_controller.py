"""Test actuator availability separately from rerunning a new temperature lattice."""

from itertools import product
from math import prod
import runpy

import pytest

from bsa import workspace
from bsa.readback.codec import load_json


BENCHMARK = workspace.ROOT / "benchmarks" / "optimization"


def test_half_degree_reference_and_catalogue_keep_original_physical_basis(tmp_path, monkeypatch):
    from bsa.roomair.optimization import choices, zones

    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    helpers = runpy.run_path(str(BENCHMARK / "zoned.py"))
    folder = tmp_path / "controller"
    helpers["prepare"](folder, controller=True)
    with pytest.raises(ValueError, match="one control study series"):
        helpers["prepare"](tmp_path / "invalid", controller=True, seasonal=True)
    assert {p.name for p in folder.iterdir()} == {"half-degree.json", "half-degree-config.json"}
    study = load_json(folder / "half-degree.json")
    new = load_json(folder / "half-degree-config.json")
    choices.validate(new)
    old_study, old = helpers["catalogue"]("seasonal-zones")
    assert new["heating_groups"] == old["heating_groups"] and new["cooling_groups"] == old["cooling_groups"]
    assert old["brief_sha256"] in new["source"]
    assert new["brief"]["loads"]["heat_c"] == 23 and old["brief"]["loads"]["heat_c"] == 22.8
    old["brief"]["loads"]["heat_c"] = 23.
    assert new["brief"] == old["brief"]
    assert new["baseline"] == dict(heating="warm", cooling="base", equipment="minimum")
    expanded = zones.expand(new, new["options"])
    assert all((2 * value).is_integer() for key, options in expanded.items()
               if key != "equipment" for value in options.values())
    assert prod(len(opts) for opts in expanded.values()) == 2048
    assert study["policy"]["search"] == dict(method="exact", max_evaluations=2048)
    old_study["policy"]["search"]["max_evaluations"] = 2048
    assert old_study == study
    selected = zones.expand(new, new["baseline"])
    selected["heating.Z003"] = "h225"
    selected["cooling.warm_limit"] = "c24"
    brief, _ = choices.resolve(new, selected)
    assert brief["_room_heat_c"] == {"Z003": 22.5} and brief["_room_cool_c"] == {"Z005": 24., "Z007": 24.}


def test_targeted_commands_and_independent_coverage(tmp_path, monkeypatch):
    from bsa.roomair.optimization import choices, zones

    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    monkeypatch.syspath_prepend(str(BENCHMARK))
    helpers = runpy.run_path(str(BENCHMARK / "zoned.py"))
    folder = tmp_path / "targeted-inputs"
    helpers["prepare"](folder, targeted=True)
    with pytest.raises(ValueError, match="one control study series"):
        helpers["prepare"](tmp_path / "invalid", controller=True, targeted=True)
    study = load_json(folder / "targeted.json")
    cfg = load_json(folder / "targeted-config.json")
    choices.validate(cfg)
    _, parent = helpers["catalogue"]("half-degree")
    for key in ("baseline", "brief", "brief_sha256", "cooling_groups", "warning_policy"):
        assert cfg[key] == parent[key]
    options = zones.expand(cfg, cfg["options"])
    assert set(options) == {"equipment", "heating.Z007", "heating.pair", "heating.remaining",
                            "cooling.warm_limit", "cooling.remaining"}
    assert study["policy"]["search"] == dict(method="exact", max_evaluations=432)
    check = runpy.run_path(str(BENCHMARK / "controller.py"))["screen"]
    monkeypatch.setitem(check.__globals__, "observe", lambda pair: pair[0])
    trials = {}
    for uid, values in enumerate(product(*options.values()), 1):
        command = dict(zip(options, values, strict=True))
        heat, cool = {}, {}
        for key, value in command.items():
            if key == "equipment":
                continue
            kind, group = key.split(".")
            target = heat if kind == "heating" else cool
            target.update(dict.fromkeys(cfg[kind + "_groups"][group], options[key][value]))
        temps = tuple(tuple(t[k] for k in sorted(t)) for t in (heat, cool))
        row = dict(id=f"C{uid:05d}", primary=uid, sensitivity=uid, electricity_kwh=10)
        trials[temps] = row, dict(feasible=True)
    assert check(trials, targeted=True)["steps"]["0.5"]["under_cap"] == len(trials) == 432
    with pytest.raises(ValueError, match="incomplete controller"):
        check(trials, half=True)
    selected = zones.expand(cfg, cfg["baseline"])
    selected.update({"heating.Z007": "h235", "heating.pair": "h225", "cooling.warm_limit": "c24"})
    brief, _ = choices.resolve(cfg, selected)
    assert brief["_room_heat_c"] == {"Z007": 23.5, "Z003": 22.5, "Z006": 22.5}
    assert brief["_room_cool_c"] == {"Z005": 24., "Z007": 24.}


def test_available_example_selects_only_already_observed_half_degree_commands():
    from bsa.optimization import option_rules
    from bsa.roomair.optimization import zones

    cfg = runpy.run_path(str(BENCHMARK / "zoned.py"))["catalogue"]("seasonal-zones")[1]
    options = zones.expand(cfg, cfg["options"])
    query = load_json(workspace.ROOT / "examples/optimization/dwelling-available.json")
    domains = {k: list(v) for k, v in options.items()}
    conditions = option_rules.rules(query, domains)
    assert option_rules.space_size(domains, conditions) == 16
    for k, v in options.items():
        if k == "equipment":
            continue
        assert set(query["allowed_choices"][k]) == {key for key, t in v.items() if (2 * t).is_integer()}


def test_controller_grid_counts_and_missing_commands(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCHMARK))
    check = runpy.run_path(str(BENCHMARK / "controller.py"))["screen"]
    monkeypatch.setitem(check.__globals__, "observe", lambda pair: pair[0])
    for half in (False, True):
        heat = [22.5 if half else 22.8, 23.]
        cool = [24., 24.5, 25., 25.5] + ([] if half else [24.75])
        data = {}
        for h in product(heat, repeat=7):
            for a, b in product(cool, repeat=2):
                uid = len(data) + 1
                row = dict(id=f"C{uid:05d}", primary=uid, sensitivity=uid, electricity_kwh=10)
                data[h, (a, a, a, a, b, a, b)] = row, dict(feasible=True)
        results = check(data, half)["steps"]
        assert results["0.5"]["combinations"] == (2048 if half else 16)
        if not half:
            assert results["0.1"]["under_cap"] == 2048
            assert results["0.25"]["under_cap"] == 25
            assert results["1"]["under_cap"] == 4
            assert results["all"]["under_cap"] == 3200
        data.popitem()
        with pytest.raises(ValueError, match="incomplete controller"):
            check(data, half)
