"""Independent design and thermostat checks for crossed heating and cooling groups."""

import csv
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from bsa.readback.codec import load_json

from bsa import work_area, workspace
from bsa.roomair import design, energy
from bsa.roomair.optimization import build, choices, planning, sizing, zones

SOURCE = workspace.ROOT / "examples/optimization"


def options():
    return dict(
        load_json(SOURCE / "roomair-config.json"),
        cooling_groups={"outer": ["Z001"], "inner": ["Z002"]},
    )


def test_cooling_only_and_two_independent_partitions():
    cfg = options()
    choices.validate(cfg)
    survey = load_json(SOURCE / "dwelling.json")
    base = zones.expand(cfg, cfg["baseline"])
    assert "cooling" not in base and "heating" in base
    usual, _, original, rows, *_ = sizing.prepare(survey, cfg, base)
    assert "_room_cool_c" not in usual and [r["cool_c"] for r in rows] == [24.5, 24.5]
    cooling = {**base, "cooling.outer": "relaxed"}
    adjusted, _, revised, records, *_ = sizing.prepare(survey, cfg, cooling)
    assert adjusted["_room_cool_c"] == {"Z001": 25.5}
    assert adjusted["loads"]["cool_c"] == 24.5
    assert revised["rooms"][1] == original["rooms"][1]
    assert [r["cool_c"] for r in records] == [25.5, 24.5]
    assert records[0]["load_cooling_w"] < rows[0]["load_cooling_w"]
    for key in ("load_heating_w", "load_latent_w"):
        assert records[0][key] == rows[0][key]
    rooms, _ = planning.measure(survey, adjusted)
    # Compare to the exact same zone with a common cooling setting.
    common = dict(usual, loads=dict(usual["loads"], cool_c=25.5))
    assert design.duty(rooms[0], common) == design.duty(rooms[0], adjusted)
    assert design.duty(rooms[1], usual) == design.duty(rooms[1], adjusted)

    cfg["heating_groups"] = {"outer": ["Z001", "Z002"]}
    selected = {**zones.expand(cfg, cfg["baseline"]), "heating.outer": "warm", "cooling.inner": "relaxed"}
    brief, _, mixed, _, *_ = sizing.prepare(survey, cfg, selected)
    model = energy.idf(rooms, mixed["rooms"], brief, ("test", 0, 0, 0, 0), brief["simulation"]["shgc"])
    definitions = [s for s in model.splitlines() if s.startswith("HVACTemplate:Thermostat,")]
    assert definitions == [
        "HVACTemplate:Thermostat,Control,,22.8,,24.5;",
        "HVACTemplate:Thermostat,Z001Control,,23.0,,24.5;",
        "HVACTemplate:Thermostat,Z002Control,,23.0,,25.5;",
    ]
    for z in ("Z001", "Z002"):
        assert model.count("HVACTemplate:Zone:PTHP," + z + "," + z + "Control,") == 1
    with pytest.raises(ValueError, match="verified plan"):
        design.validate(dict(usual, _room_cool_c={"Z001": 25.5}))
    with pytest.raises(ValueError, match="deadband"):
        energy.idf(rooms, mixed["rooms"], dict(brief, _room_cool_c={"Z002": 23}), ("test", 0, 0, 0, 0), 0.5)
    with pytest.raises(ValueError, match="Unknown"):
        energy.idf(rooms, mixed["rooms"], dict(brief, _room_cool_c={"Z999": 25}), ("test", 0, 0, 0, 0), 0.5)
    with pytest.raises(ValueError, match="one declared"):
        choices.resolve(cfg, dict(selected, cooling="base"))


@pytest.mark.parametrize(
    "groups",
    [
        None,
        {},
        {"a": []},
        {"a": ["Z001"]},
        {"a": ["Z001", "Z002", "Z003"]},
        {"first": ["Z001", "Z002"], "more": ["Z002"]},
        {"same": ["Z001"], "SAME": ["Z002"]},
        {"a.b": ["Z001", "Z002"]},
        {"a": "Z001", "b": ["Z002"]},
    ],
)
def test_valid_heating_partition_cannot_mask_an_invalid_cooling_group(groups):
    cfg = dict(options(), cooling_groups=groups, heating_groups={"a": ["Z001", "Z002"]})
    with pytest.raises(ValueError, match="group"):
        zones.validate(cfg, [dict(key="Z001"), dict(key="Z002")])


@pytest.mark.skipif(
    not (os.getenv("BSA_TEST_ROOM_AIR_DATA") and os.getenv("BSA_TEST_ENERGYPLUS")),
    reason="Local Swiss Dwellings 14870 and EnergyPlus required",
)
def test_joint_setpoints_match_all_hourly_readings_and_room_table(monkeypatch):
    cfg = load_json(SOURCE / "roomair-low-static.json")
    cfg["cooling_groups"] = {"day": ["Z001", "Z003", "Z006"], "rest": ["Z002", "Z004", "Z005", "Z007"]}
    cfg["options"]["cooling"] = {"base": 24.5, "relaxed": 25.5}
    source = Path(os.environ["BSA_TEST_ROOM_AIR_DATA"])
    with work_area.scratch() as folder:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(folder))
        for name in ("building.json", "Zurich.epw"):
            shutil.copyfile(source / name, folder / name)
        evaluator = build(
            cfg,
            model=folder / "building.json",
            epw=folder / "Zurich.epw",
            energyplus=Path(os.environ["BSA_TEST_ENERGYPLUS"]),
        )
        selection = {
            **evaluator.baseline,
            "cooling.day": "relaxed",
            "heating.Z001": "warm",
            "heating.Z002": "warm",
        }
        assert evaluator.variables["cooling.rest"] == ["base", "relaxed"]
        out = folder / "candidate"
        result = evaluator.evaluate(selection, out)
        assert evaluator.verify(selection, out) == result
        received = load_json(out / "source.json")
        assert received["cool_c"] == 24.5 and received["heat_c"] == 22.8
        temp = {
            key: (
                23 if key in ("Z001", "Z002") else 22.8,
                25.5 if key in cfg["cooling_groups"]["day"] else 24.5,
            )
            for key in received["zone_ids"]
        }
        with (out / "zones.csv").open(encoding="utf8") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == len(temp) == 7
        assert {r["zone"]: (float(r["heat_c"]), float(r["cool_c"])) for r in rows} == temp
        with closing(sqlite3.connect((out / "base/eplusout.sql").as_uri() + "?mode=ro", uri=True)) as db:
            for i, name in enumerate(("heating", "cooling")):
                declared = received[name + "_c_by_zone"]
                assert declared == {key: val[i] for key, val in temp.items()}
                stats = db.execute(
                    "SELECT d.KeyValue,COUNT(r.Value),COUNT(DISTINCT r.TimeIndex),MIN(r.Value),MAX(r.Value) "
                    "FROM ReportDataDictionary d JOIN ReportData r USING(ReportDataDictionaryIndex) "
                    "WHERE d.Name=? AND d.ReportingFrequency='Hourly' GROUP BY d.KeyValue",
                    ("Zone Thermostat " + name.title() + " Setpoint Temperature",),
                ).fetchall()
                assert len(stats) == 7
                for key, n, times, low, high in stats:
                    assert n == times == 8760
                    assert max(abs(low - declared[key]), abs(high - declared[key])) < 1e-9
        with pytest.raises(ValueError, match="inputs"):
            evaluator.verify({**selection, "cooling.day": "base"}, out)
