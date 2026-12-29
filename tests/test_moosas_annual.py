"""Window normals, coincident loads, optional real Ubuntu run and independent replay."""

import csv
import json
import os
import shutil
import sqlite3
from contextlib import closing

import pytest
from bsa.model_adapters import read_model
from bsa.moosas_annual import geometry, profiles, replay
from bsa.moosas_case import inputs
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash
from bsa.ubuntu_energyplus import host

from bsa import moosas_study, ubuntu_completion, work_area, workspace

DEMO = workspace.ROOT / "examples/model-readback"
LIVE = pytest.mark.skipif(
    os.getenv("BSA_TEST_MOOSAS_UBUNTU") != "1", reason="MOOSAS and Ubuntu 26.1 engine required"
)


@pytest.fixture
def surfaces():
    observation = read_model("exchange", DEMO / "model.json", frame="office-local")
    expected = inputs.bind(observation, load_json(DEMO / "moosas-study.json"), external=False)
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
         CREATE TABLE Zones (ZoneIndex,ZoneName,FloorArea,Volume);
         INSERT INTO Zones VALUES(1,'SPACE-1',48,144);
         CREATE TABLE Surfaces (SurfaceName,SurfaceIndex,BaseSurfaceIndex,ZoneIndex,ClassName,
                                Area,GrossArea,Azimuth,Tilt,Width,Height);
        """)
        for i, (role, area, net, az, tilt) in enumerate(
            [
                ("Floor", 48, 48, 270, 180),
                ("Roof", 48, 48, 90, 0),
                ("Wall", 24, 24, 180, 90),
                ("Wall", 18, 16.08, 90, 90),
                ("Wall", 24, 24, 0, 90),
                ("Wall", 18, 16.08, 270, 90),
            ]
        ):
            db.execute(
                "INSERT INTO Surfaces VALUES(?,?,?,1,?,?,?,?,?,0,0)",
                [f"SPACE-1-FACE-SPACE-1-{i}", i + 1, i + 1, role, net, area, az, tilt],
            )
        for key, face, az in [("EAST", 3, 90), ("WEST", 5, 270)]:
            db.execute(
                "INSERT INTO Surfaces VALUES(?,?,?,1,'Window',1.92,1.92,?,90,1.6,1.2)",
                [f"SPACE-1-FACE-SPACE-1-{face}-W-{key}-0", face + 7, face + 1, az],
            )
        yield db, expected


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE Zones SET Volume=48",
        "UPDATE Surfaces SET BaseSurfaceIndex=4 WHERE ClassName='Window'",
        "UPDATE Surfaces SET Height=1.6,Width=1.2 WHERE ClassName='Window'",
        "UPDATE Surfaces SET Azimuth=(Azimuth+180)%360 WHERE ClassName='Window'",
        "UPDATE Surfaces SET Area=GrossArea WHERE ClassName='Wall'",
        "UPDATE Surfaces SET GrossArea=1.4 WHERE ClassName='Window'",
        "DELETE FROM Surfaces WHERE ClassName='Roof'",
    ],
)
def test_native_receiving_geometry_is_checked_not_just_total_glass(surfaces, change):
    db, shape = surfaces
    assert geometry.measure(db, shape)["net_wall_m2"] == pytest.approx(80.16)
    db.execute(change)
    with pytest.raises(ValueError):
        geometry.measure(db, shape)


@pytest.mark.parametrize(
    "fault",
    [
        "UPDATE Zones SET CeilingHeight=4",
        "UPDATE Zones SET OriginZ=0",
        "UPDATE Zones SET MinimumZ=3,MaximumZ=6,CentroidZ=4.5",
        "UPDATE Zones SET Multiplier=2",
        "UPDATE Zones SET MaximumX=7",
        "UPDATE Surfaces SET ExtSolar=1 WHERE ClassName='Floor'",
        "UPDATE Surfaces SET ExtBoundCond=0 WHERE ClassName='Floor'",
        "UPDATE Surfaces SET ExtWind=0 WHERE ClassName='Window'",
    ],
)
def test_ground_contact_in_solver_sql_keeps_zone_and_exposures(surfaces, fault):
    db, shape = surfaces
    shape = dict(shape, floor_m=3, idf_zone_origin_z_m=-3)
    db.executescript("""
        ALTER TABLE Zones ADD OriginX REAL DEFAULT 0;
        ALTER TABLE Zones ADD OriginY REAL DEFAULT 0;
        ALTER TABLE Zones ADD OriginZ REAL DEFAULT -3;
        ALTER TABLE Zones ADD MinimumX REAL DEFAULT 0;
        ALTER TABLE Zones ADD MaximumX REAL DEFAULT 8;
        ALTER TABLE Zones ADD MinimumY REAL DEFAULT 0;
        ALTER TABLE Zones ADD MaximumY REAL DEFAULT 6;
        ALTER TABLE Zones ADD MinimumZ REAL DEFAULT 0;
        ALTER TABLE Zones ADD MaximumZ REAL DEFAULT 3;
        ALTER TABLE Zones ADD CentroidZ REAL DEFAULT 1.5;
        ALTER TABLE Zones ADD CeilingHeight REAL DEFAULT 3;
        ALTER TABLE Zones ADD Multiplier REAL DEFAULT 1;
        ALTER TABLE Zones ADD ListMultiplier REAL DEFAULT 1;
        ALTER TABLE Zones ADD RelNorth REAL DEFAULT 0;
        ALTER TABLE Surfaces ADD ExtWind INTEGER DEFAULT 1;
        ALTER TABLE Surfaces ADD ExtSolar INTEGER DEFAULT 1;
        ALTER TABLE Surfaces ADD ExtBoundCond INTEGER DEFAULT 0;
        UPDATE Surfaces SET ExtWind=0,ExtSolar=0,ExtBoundCond=-1 WHERE ClassName='Floor';
    """)
    report = geometry.measure(db, shape)
    assert report["ceiling_height_m"] == 3 and report["zone_origin_z_m"] == -3
    db.execute(fault)
    with pytest.raises(ValueError, match="EnergyPlus"):
        geometry.measure(db, shape)


def test_hourly_mismatch_hidden_by_equal_annual_totals(tmp_path):
    csv_path = tmp_path / "hourly.csv"
    data = {"lighting_kwh": [0.0, 1.0] * 4380, "equipment_kwh": [0.125] * 8760}
    with csv_path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["hour_ending", "lighting_kwh", "equipment_kwh"])
        w.writerows([i + 1, v, 0.125] for i, v in enumerate(data["lighting_kwh"]))
    assert profiles.check_schedules(csv_path, data) == {"lighting_kwh": 0, "equipment_kwh": 0}
    data["lighting_kwh"].reverse()
    with pytest.raises(ValueError, match="hour 1"):
        profiles.check_schedules(csv_path, data)


def test_temperature_and_load_comparison_bounds(tmp_path):
    p, q = tmp_path / "actual.csv", tmp_path / "rerun.csv"
    row = "year,month,day,hour_ending,zone_c\n2006,1,1,1,"
    p.write_text(row + "24.0")
    q.write_text(row + "24.0000001")
    replay.compare_hourly(p, q)
    q.write_text(row + "23.99")
    with pytest.raises(ValueError):
        replay.compare_hourly(p, q)


@LIVE
def test_failed_energyplus_never_uses_initial_flag_exception():
    from bsa.moosas_case.job import climate

    with work_area.scratch() as job:
        (job / "products").mkdir()
        (job / "products/annual.idf").write_text("Version,26.1;\nInvalidObject,fail;\n")
        shutil.copyfile(climate(None), job / "climate.epw")
        code = host.run(job)
        assert code != 0
        assert not ubuntu_completion.inspect(job / "solver", code)["completion_verified"]


@LIVE
def test_relocate_replay_and_reject_resealed_energy_table(monkeypatch):
    with work_area.scratch() as project:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(project))
        scenario = load_json(DEMO / "moosas-study.json")
        scenario["windows"][1]["sill_center_m"] = [3, 0, 0.98]
        dump_json(project / "case.json", scenario)
        params = dict(
            source=DEMO / "model.json", scenario=project / "case.json", frame="office-local", annual=True
        )
        r = moosas_study.run(**params, out=project / "sim")
        base = r["energyplus"]
        assert r["metrics"]["idf"]["solver_executed"] is True
        assert r["warnings"]["energyplus"] == base["warnings"]["messages"]
        assert base["completion_verified"] and base["hours"] == 8760
        assert base["geometry"]["windows"]["W-West"]["azimuth_deg"] == pytest.approx(180)
        assert base["electric_kwh"]["lighting"] == pytest.approx(907.2, abs=1e-4)
        assert max(base["maximum_schedule_gap_kwh"].values()) < 1e-6
        assert not r["design_accepted"]
        moved = (project / "sim").rename(project / "relocated")
        assert moosas_study.verify(**params, run_dir=moved)["energyplus"] == base
        folder = moved / "energyplus"
        p = folder / "hourly.csv"
        with p.open("a") as f:
            f.write("altered\n")
        seal = load_json(folder / "evidence.json")
        seal["files"][p.name] = file_hash(p)
        (folder / "evidence.json").write_text(json.dumps(seal))
        with pytest.raises(ValueError, match="differs from its SQL"):
            moosas_study.verify(**params, run_dir=moved)
