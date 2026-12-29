"""One real source brief, a small synthetic L and optional local native fixtures."""

import csv
import json
import os
import shutil
from pathlib import Path

import pytest
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash

from bsa import work_area, workspace
from bsa.roomair.optimization import build, choices, metrics, planning

REPO = workspace.ROOT
DEMO = REPO / "examples/optimization/roomair-config.json"


@pytest.fixture
def config():
    return load_json(DEMO)


def model():
    return dict(
        building="fixture",
        site="example",
        credit="Synthetic BSA regression",
        source="L-shaped room",
        units="metres, +X east +Y north +Z up",
        elements=[
            dict(
                id="1",
                z=0,
                h=2.7,
                unit="U",
                floor="F",
                category="area",
                usage="RESIDENTIAL",
                kind="ROOM",
                wkt="POLYGON ((0 0, 4 0, 4 3, 3 3, 3 4, 0 4, 0 0))",
            )
        ],
    )


def _trial(config, **kwargs):
    brief, rank = choices.resolve(config, dict(config["baseline"], **kwargs))
    return planning.plan(model(), brief, rank)


def test_brief_unchanged_and_distinct_equipment(config):
    assert config["brief"] == load_json(REPO / "benchmarks/roomair/brief.json")
    choices.validate(config)
    rooms, a = _trial(config)
    _, b = _trial(config, equipment="reserve")
    assert len(rooms) == 1 and a["scope"]["source_net_m2"] == 15
    unit = a["rooms"][0]
    larger = b["rooms"][0]
    assert unit["indoor"] == "FDXM25F9" and larger["indoor"] == "FDXM35F9"
    assert larger["skipped_eligible"] == [unit["indoor"]]
    assert unit["capacity_pass"] and larger["capacity_pass"]
    assert 0 < larger["spare_pa"] < unit["spare_pa"]
    assert unit["q_lps"] < larger["q_lps"]
    assert unit["heating_w"] > _trial(config, heating="reference")[1]["rooms"][0]["heating_w"]
    assert config == load_json(DEMO)


@pytest.mark.parametrize(
    "change", ["source", "command", "missing", "deadband", "bool", "infinite", "policy", "unknown"]
)
def test_configuration_failures(config, change):
    invalid = {
        "source": lambda: config["brief"]["limits"].update(maximum_speed=30),
        "command": lambda: config.update(command="host"),
        "missing": lambda: config["options"].pop("heating"),
        "deadband": lambda: config["options"]["heating"].update(high=25),
        "bool": lambda: config["options"]["equipment"].update(reserve=True),
        "infinite": lambda: config["options"]["heating"].update(other=float("inf")),
        "policy": lambda: config.update(warning_policy="ignore"),
        "unknown": lambda: config["baseline"].update(equipment="none"),
    }
    invalid[change]()
    with pytest.raises(ValueError):
        choices.validate(config)


def test_scope_and_candidates(config):
    source = model()
    for data in [dict(source, scope_ids=["1"]), dict(source, units="mm"), dict(source, elements=[])]:
        with pytest.raises(ValueError):
            planning.measure(data, config["brief"])
    for trial in [{}, dict(config["baseline"], equipment="fake"), dict(config["baseline"], heating=22)]:
        with pytest.raises(ValueError):
            choices.resolve(config, trial)


def test_failure_and_sensitivity_are_separate(config):
    rooms, p = _trial(config)
    c = dict(hours=100, inside_hours=86, unavailable_hours=0, fraction=0.86, status="pass")
    z = dict(
        comfort=c,
        sensitivity=dict(c, fraction=0.65, status="fail"),
        heat_c=22.8,
        cool_c=24.5,
        energyplus_m2=15,
        unmet_heating_h=1,
        unmet_cooling_h=2,
        unmet_pass=True,
        heating_thermal_kwh=95,
        cooling_thermal_kwh=164,
        awake_rh_outside_30_70_h=12,
    )
    a = dict(
        base=dict(
            area_m2=15,
            hours=8760,
            zones={"Z001": z},
            total_kwh=100,
            hvac_kwh=70,
            peak_hour_kw=1.3,
            warnings=[],
        )
    )
    r, _ = metrics.score(rooms, p, a, config["warning_policy"])
    assert r["metrics"]["awake_discomfort_h"] == 14
    assert r["metrics"]["max_zone_unmet_h"] == 3
    assert r["details"]["sensitivity_review"] == ["Z001"]
    assert r["failures"] == []
    c.update(inside_hours=79, fraction=0.79, unavailable_hours=4, status="fail")
    z.update(unmet_heating_h=200, unmet_pass=False)
    a["base"]["warnings"].append("Coil:Heating:DX rated air flow is out of range")
    r, _ = metrics.score(rooms, p, a, config["warning_policy"])
    assert r["metrics"]["awake_discomfort_h"] == 21
    assert len(r["failures"]) == 3
    assert len(metrics.score(rooms, p, a, "review")[0]["failures"]) == 2
    assert not r["details"]["design_accepted"]


@pytest.mark.skipif(
    not (os.getenv("BSA_TEST_ROOM_AIR_DATA") and os.getenv("BSA_TEST_ENERGYPLUS")),
    reason="Local normalized Swiss Dwellings 14870, Zurich weather and EnergyPlus 25.2 required",
)
def test_actual_survey_native_and_resealed_forgery(config, monkeypatch):
    source = Path(os.environ["BSA_TEST_ROOM_AIR_DATA"])
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        for name in ("building.json", "Zurich.epw"):
            shutil.copyfile(source / name, root / name)
        e = build(
            config,
            model=root / "building.json",
            epw=root / "Zurich.epw",
            energyplus=Path(os.environ["BSA_TEST_ENERGYPLUS"]),
        )
        assert e.variables["equipment"] == ["minimum", "reserve"]
        before = e.evaluate(e.baseline, root / "a")
        p = (root / "a").rename(root / "moved")
        assert e.verify(e.baseline, p) == before
        assert before["failures"] == [] and before["details"]["scope"]["served_rooms"] == 7
        assert before["metrics"]["awake_discomfort_h"] == 2232
        assert before["metrics"]["installed_cooling_kw"] == 16.45
        assert before["metrics"]["electricity_kwh"] == pytest.approx(13431.33936, rel=1e-6)
        assert set(before["metrics"]) == set(e.units)
        with (p / "zones.csv").open(encoding="utf8") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == 7
        assert sum(int(r["outside_or_unavailable_h"]) for r in rows) == 2232
        with pytest.raises(ValueError, match="inputs"):
            e.verify(dict(e.baseline, heating="reference"), p)
        with (p / "zones.csv").open("a", encoding="utf8") as f:
            f.write("fake\n")
        with pytest.raises(ValueError, match="hash"):
            e.verify(e.baseline, p)
        receipt = load_json(p / "evidence.json")
        receipt["files"]["zones.csv"] = file_hash(p / "zones.csv")
        (p / "evidence.json").write_text(json.dumps(receipt))
        with pytest.raises(ValueError, match="zones.csv"):
            e.verify(e.baseline, p)
        low = e.evaluate(dict(e.baseline, heating="reference"), root / "low")
        assert len(low["failures"]) == 3
        assert low["metrics"]["electricity_kwh"] < before["metrics"]["electricity_kwh"]
        higher = e.evaluate(dict(e.baseline, equipment="reserve"), root / "larger")
        assert higher["metrics"]["installed_cooling_kw"] == 23.24
        assert len(higher["failures"]) == higher["metrics"]["warning_count"] == 7
        (root / "building.json").write_text("{}")
        with pytest.raises(ValueError, match="inputs"):
            e.evaluate(e.baseline, root / "changed")
