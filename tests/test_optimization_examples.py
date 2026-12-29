"""Exercise the local example generators without any private survey or native engine."""

import csv
from copy import deepcopy
import runpy
from types import SimpleNamespace

import pytest

from bsa import workspace
from bsa.optimization import solve
from bsa.readback.codec import dump_json, load_json

EXAMPLES = workspace.ROOT / "benchmarks/optimization"


def test_control_catalogues(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    script = runpy.run_path(str(EXAMPLES / "zoned.py"))
    prepare = script["prepare"]
    folder = tmp_path / "decisions"
    prepare(folder)
    with pytest.raises(FileExistsError):
        prepare(folder)
    with pytest.raises(ValueError, match="fresh directory"):
        prepare(tmp_path.parent / "elsewhere")

    survey = load_json(workspace.ROOT / "examples/optimization/roomair-config.json")
    for name, method, count, group_count in [
        ("grouped", "adaptive", 27, 3), ("independent", "adaptive", 36, 7),
        ("binary", "exact", 128, 7), ("ternary", "exact", 2187, 7),
    ]:
        problem = load_json(folder / (name + ".json"))
        config = load_json(folder / (name + "-config.json"))
        assert problem["policy"]["search"] == dict(method=method, max_evaluations=count)
        bound, = problem["policy"]["constraints"]
        assert (bound["metric"], bound["op"], bound["unit"], bound["value"]) == (
            "min_sensitivity_fraction", ">=", "1", survey["brief"]["simulation"]["comfort_fraction"])
        assert config["brief"] == survey["brief"] and config["baseline"] == survey["baseline"]
        for key in ("equipment", "cooling"):
            assert list(config["options"][key]) == [config["baseline"][key]]
        assert list(config["options"]["heating"].values()) == (
            [22.8, 23] if name == "binary" else [22, 22.8, 23])
        groups = config["heating_groups"]
        assert len(groups) == group_count
        assert sorted(z for room_ids in groups.values() for z in room_ids) == [f"Z{i:03d}" for i in range(1, 8)]
    assert (folder / "ternary-config.json").read_bytes() == (folder / "independent-config.json").read_bytes()


def test_trace_matches_a_separate_search_and_rejects_different_priorities(monkeypatch):
    monkeypatch.syspath_prepend(str(EXAMPLES))
    viewer = runpy.run_path(str(EXAMPLES / "compare.py"))
    domain = SimpleNamespace(variables={"choice": list("ABCDE")}, baseline={"choice": "C"}, units={"load": "kWh"})

    def observe(uid, choices):
        value = ord(choices["choice"]) - ord("A")
        return dict(metrics={"load": value}, failures=["Rejected"] if not value else [], details={})

    def search(method, count):
        p = dict(source="example", objectives={"load": dict(weight=1, scale=1, sense="min", unit="kWh")},
                 constraints=[], search=dict(method=method, max_evaluations=count))
        r = dict(solve(p, domain, observe), policy=p, inputs={"problem": method, "weather": "one"})
        r["trace"] = viewer["progression"](r, {c["id"]: c for c in r["candidates"]}, domain)
        return r

    full = search("exact", 5)
    limited = search("adaptive", 3)
    assert full["trace"]["order"][:3] == ["C00001", "C00004", "C00003"]
    assert full["trace"]["changes"] == [[1, "C00001"], [3, "C00003"]]
    assert limited["trace"] is None
    pair = viewer["compare_trials"]
    assert pair(full, limited) == 3
    for field in ("inputs", "policy", "units"):
        other = deepcopy(limited)
        other[field]["unexpected"] = 1
        with pytest.raises(ValueError):
            pair(full, other)
    limited["candidates"][1]["metrics"]["load"] += 1
    with pytest.raises(ValueError, match="differs"):
        pair(full, limited)


def test_example_checker_reconstructs_zone_failures(tmp_path):
    flags = runpy.run_path(str(EXAMPLES / "check.py"))["dwelling"]
    sources = dict(model="m", epw="w", energyplus="e")
    row = dict(choices={"heating": "base"}, metrics=dict(electricity_kwh=36, hvac_kwh=36, warning_count=0))
    sim = dict(awake_hours=[9], comfort_fraction=0.8, unmet_h_limit=20)
    cfg = dict(brief=dict(simulation=sim), warning_policy="review")
    dump_json(tmp_path / "source.json", dict(configuration=cfg, choices=row["choices"],
                                               inputs=dict(model="m", epw="w", engine="e")))
    hours = dict(inside_hours=280, unavailable_hours=0)
    zone = dict(comfort=hours, sensitivity=hours)
    meters = {n + ":Electricity": dict(kwh=12, monthly_kwh=[1] * 12) for n in ("Heating", "Cooling", "Fans")}
    dump_json(tmp_path / "annual.json", dict(base=dict(zones=dict(Z001=zone), meters=meters, warnings=[])))
    fields = dict(zone="Z001", awake_h=365, comfort_fraction=280/365, sensitivity_fraction=280/365,
                  comfort_status="fail", sensitivity_status="fail", outside_or_unavailable_h=85,
                  unmet_heating_h=19, unmet_cooling_h=2, capacity_pass=True, geometry_pass=True, spare_pa=3)

    def save():
        with (tmp_path / "zones.csv").open("w", encoding="utf8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerow(fields)

    save()
    assert flags(tmp_path, row, sources) == ["Z001 failed annual unmet time", "Z001 failed awake thermal comfort"]
    fields["comfort_status"] = "pass"
    save()
    with pytest.raises(ValueError, match="comfort screen"):
        flags(tmp_path, row, sources)
    with pytest.raises(ValueError, match="source"):
        flags(tmp_path, row, dict(sources, epw="second weather"))
