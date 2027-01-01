"""Multizone controls, measured geometry and native annual replay."""

import csv
import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from bsa.annual_evaluator import build, options, replay
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

from bsa import work_area, workspace

EXAMPLES = workspace.ROOT / "examples"
DEMO = EXAMPLES / "optimization"
EPW = EXAMPLES / "annual-energy/USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw.gz"
ENGINE = os.getenv("BSA_TEST_ENERGYPLUS")
native = pytest.mark.skipif(not ENGINE, reason="Explicit EnergyPlus 25.2 installation required")


@pytest.fixture
def folder(monkeypatch):
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


@pytest.fixture
def config():
    return load_json(DEMO / "annual-config.json")


def test_choices_are_independent_and_do_not_mutate_inputs(config, folder):
    e = build(config, epw=EPW, energyplus=Path(sys.executable))
    base = e.baseline
    config["options"].clear()
    e.variables["heating"].clear()
    e.units.clear()
    assert e.variables["heating"] == ["base", "setback"]
    assert e.units["electricity_kwh"] == "kWh"
    assert e.baseline == dict(heating="base", cooling="base", lighting="base")
    for candidate in [{}, dict(base, lighting=6), dict(base, heating="extra"), dict(base, cmd=1)]:
        with pytest.raises(ValueError, match="exactly one"):
            e.evaluate(candidate, folder / "new")
        assert not (folder / "new").exists()
    with pytest.raises(ValueError, match="fresh"):
        e.evaluate(base, folder)


@pytest.mark.parametrize(
    "field",
    [
        "choice",
        "overlap",
        "baseline",
        "source",
        "band",
        "empty",
        "unknown",
        "injection",
        "pressure",
        "infinite",
    ],
)
def test_strict_inputs(config, field):
    building = config["project"]["building"]
    op = building["operation"]
    changes = {
        "choice": lambda: config["options"]["lighting"].update(low=True),
        "overlap": lambda: config["options"]["heating"].update(high=24),
        "baseline": lambda: config["baseline"].update(heating="setback"),
        "source": lambda: config.update(source=" "),
        "band": lambda: config.update(occupied_band_c=[25, 24]),
        "empty": lambda: op["people"].update(people_per_m2=0),
        "unknown": lambda: config["options"].update(flow={}),
        "injection": lambda: config.update(energyplus="different.exe"),
        "pressure": lambda: op["ventilation"].update(fan_pressure_rise_pa=-1),
        "infinite": lambda: config["options"]["cooling"].update(high=float("inf")),
    }
    changes[field]()
    with pytest.raises(ValueError):
        options.prepare(config, None)


def test_bound_observations_require_complete_geometry_and_consistent_inputs(config, folder):
    config["binding"] = load_json(DEMO / "annual-rooms.json")
    source = DEMO / "annual-spaces.json"
    project, audit = options.prepare(config, source)
    assert audit["adapter"] == "exchange" and audit["complete_observed_space_coverage"]
    assert project["building"]["spaces"][0]["size_m"] == [8, 6, 3]
    with pytest.raises(ValueError, match="binding"):
        options.prepare(config, None)
    config["binding"]["north_axis_deg"] = 0
    with pytest.raises(ValueError, match="north"):
        options.prepare(config, source)
    config["binding"]["north_axis_deg"] = 30
    for room in config["project"]["building"]["spaces"]:
        room["size_m"][2] = 2.8
    with pytest.raises(ValueError, match="differs"):
        options.prepare(config, source)
    config["project"]["building"].pop("spaces")
    options.prepare(config, source)
    config["binding"]["spaces"].pop()
    with pytest.raises(ValueError, match="every"):
        options.prepare(config, source)


@pytest.mark.parametrize("label", ["hole", "skew", "height", "area", "slope", "missing"])
def test_never_substitute_bounding_box_or_invent_height(config, folder, label):
    config["binding"] = load_json(DEMO / "annual-rooms.json")
    data = load_json(DEMO / "annual-spaces.json")
    room = data["spaces"][0]
    ring = room["loops_m"][0]
    x, y, z = ring[0]
    if label == "hole":
        room["loops_m"].append([[x + 1, y + 1, z], [x + 2, y + 1, z], [x + 2, y + 2, z]])
    if label == "skew":
        ring[0][0] += 0.01
    if label == "height":
        room["height_m"] = None
    if label == "area":
        room["area_m2"] += 0.5
    if label == "slope":
        ring[0][2] += 0.05
    if label == "missing":
        room["loops_m"] = []
    dump_json(folder / "changed.json", data)
    with pytest.raises(ValueError):
        options.prepare(config, folder / "changed.json")


def test_input_change_before_run(config, folder):
    config["binding"] = load_json(DEMO / "annual-rooms.json")
    source = folder / "source.json"
    shutil.copyfile(DEMO / "annual-spaces.json", source)
    e = build(config, epw=EPW, energyplus=Path(sys.executable), model=source)
    with source.open("a") as f:
        f.write("\n")
    with pytest.raises(ValueError, match="changed"):
        e.evaluate(e.baseline, folder / "new")
    assert not (folder / "new").exists()


def test_random_handles_preserve_reference_topology():
    a, b, c = ("{" + x * 8 + "-2222-4444-8888-888888888888}" for x in "abc")
    assert replay.osm(a + b + a) == replay.osm(c + a + c)
    assert replay.osm(a + b + a) != replay.osm(c + a + a)


def _seal(root, name):
    index = root / "evidence.json"
    record = load_json(index)
    record["files"][name] = file_hash(root / name)
    index.write_text(json.dumps(record), encoding="utf8")


@native
def test_baseline_can_move_and_resealed_results_fail(config, folder):
    config["binding"] = load_json(DEMO / "annual-rooms.json")
    e = build(config, epw=EPW, energyplus=ENGINE, model=DEMO / "annual-spaces.json")
    saved = folder / "stored"
    result = e.evaluate(e.baseline, saved)
    moved = saved.rename(folder / "relocated")
    assert result == e.verify(e.baseline, moved)
    assert result["failures"] == []
    assert result["details"]["hours"] == 8760
    assert not result["details"]["design_accepted"]
    assert result["details"]["floor_area_m2"] == 102
    assert result["metrics"].keys() == e.units.keys()
    assert result["metrics"]["electricity_kwh"] == pytest.approx(12569.214616, rel=1e-6)
    with (moved / "hourly.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 8760
    meter = [float(r["facility_w"]) for r in rows]
    assert max(meter) / 1000 == pytest.approx(result["metrics"]["peak_electric_kw"])
    assert sum(meter) / 1000 == pytest.approx(result["metrics"]["electricity_kwh"])
    assert result["details"]["max_meter_gap_w"] < 1e-5
    with pytest.raises(ValueError, match="inputs"):
        e.verify(dict(e.baseline, heating="setback"), moved)
    for name, match in [("hourly.csv", "Hourly"), ("result.json", "result"), ("model.idf", "IDF")]:
        p = moved / name
        before = p.read_bytes()
        if name == "result.json":
            p.write_text("{}", encoding="utf8")
        else:
            p.write_bytes(before + b"\n")
        with pytest.raises(ValueError, match="hash"):
            e.verify(e.baseline, moved)
        _seal(moved, name)
        with pytest.raises(ValueError, match=match):
            e.verify(e.baseline, moved)
        p.write_bytes(before)
        _seal(moved, name)


@native
def test_pressure_is_simulated_once_with_measured_ifc_and_thermal_feedback(config, folder):
    from bsa.bim import run

    fixture = EXAMPLES / "thermal-ifc"
    run(fixture / "bim.json", folder / "ifc")
    config["binding"] = load_json(fixture / "binding.json")
    config["project"]["building"]["operation"]["ventilation"]["fan_pressure_rise_pa"] = 275
    e = build(config, epw=EPW, energyplus=ENGINE, model=folder / "ifc/model.ifc")
    r = e.evaluate(e.baseline, folder / "candidate")
    assert r == e.verify(e.baseline, folder / "candidate")
    m = r["metrics"]
    assert m["ventilation_fan_kwh"] == pytest.approx(34.6035 * 275 / 150)
    assert m["electricity_kwh"] == pytest.approx(
        sum(m[k] for k in ("ventilation_fan_kwh", "ptac_kwh", "equipment_kwh", "lighting_kwh"))
    )
    assert m["electricity_kwh"] == pytest.approx(12590.496502, rel=1e-6)


@native
def test_unmet_constraint_is_a_retained_failure(config, folder):
    config["project"]["building"]["hvac"]["zones"][0]["heating_capacity_w"] = 900
    e = build(config, epw=EPW, energyplus=ENGINE)
    r = e.evaluate(e.baseline, folder / "undersized")
    assert r == e.verify(e.baseline, folder / "undersized")
    assert r["metrics"]["max_zone_unmet_h"] > 800
    assert len(r["failures"]) == 1 and "OFFICE" in r["failures"][0]


@native
def test_compact_native_replay(config, folder, monkeypatch):
    import runpy
    from bsa.annual_evaluator.evidence import ARTIFACTS

    monkeypatch.delenv("BSA_KEEP_ENERGY_RAW", raising=False)
    engine = build(config, epw=EPW, energyplus=ENGINE)
    saved = folder / "compact"
    expected = engine.evaluate(engine.baseline, saved)
    size = sum((saved / name).stat().st_size for name in ARTIFACTS.files)
    ARTIFACTS.retire_native(saved)
    packed = sum(p.stat().st_size for p in saved.iterdir())
    print(f"Candidate bytes before={size}, after={packed}")
    assert packed < size
    checker = runpy.run_path(str(workspace.ROOT / "benchmarks/optimization/check.py"))
    checker["annual"](saved, expected["metrics"], residential=False)
    assert not (saved / "eplusout.sql").exists()
    assert engine.verify(engine.baseline, saved) == expected
    assert not (saved / "eplusout.sql").exists()
