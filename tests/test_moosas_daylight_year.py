"""Annual weather, evidence and real-host replay from the two saved model interfaces."""

import csv
import os

import numpy as np
import pytest
from bsa.annual_daylight import schedule
from bsa.moosas_sun import climate, evidence, manifest, profiles
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

from bsa import daylight_year, work_area, workspace

EXAMPLE = workspace.ROOT / "examples/model-readback"
CASE = EXAMPLE / "moosas-glazing.json"
MODEL = EXAMPLE / "glazed-office.json"
SHIFT = EXAMPLE / "glazed-office-shift.json"
SETTINGS = EXAMPLE / "daylight-year.json"


def epw(path, *, index=None, value=None, count=8760):
    with path.open("w", encoding="utf8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            ["LOCATION", "Test city !", "REG", "XXX", "Test", 123, 12.34567, 81.53425, 5.75, 1200.3]
        )
        writer.writerows([["Header"]] * 6)
        writer.writerow(["DATA PERIODS", 1, 1])
        for i in range(count):
            stamp = schedule.clock(i)
            row = [
                1999,
                stamp.month,
                stamp.day,
                stamp.hour + 1,
                30,
                0,
                *([0] * 8),
                i / 10.0,
                i / 100.0,
                *([0] * 19),
            ]
            if index is not None and i == 1:
                row[index] = value
            writer.writerow(row)


def test_wea_preserves_hourly_radiation_local_midpoints_and_fractional_zones(tmp_path):
    src = tmp_path / "solar.epw"
    epw(src)
    site = climate.convert(src)
    assert site["minute_field"] == 30 and site["hours"] == 8760 and site["utc_offset_hours"] == 5.75
    data = (tmp_path / "weather.wea").read_text().splitlines()
    assert data[:6] == [
        "place BSA",
        "latitude 12.34567",
        "longitude -81.53425",
        "time_zone -86.25",
        "site_elevation 1200.3",
        "weather_data_file_units 1",
    ]
    assert len(data) == 8766 and data[6] == "1 1 0.500 0.0 0.0" and data[-1] == "12 31 23.500 875.9 87.59"
    for i, row in enumerate(data[6:]):
        stamp = schedule.clock(i)
        assert list(map(float, row.split())) == [stamp.month, stamp.day, stamp.hour + 0.5, i / 10, i / 100]


def test_unexpected_hour_missing_solar_values_or_mixed_minute_are_rejected(tmp_path):
    src = tmp_path / "weather.epw"
    for index, value in ((2, 2), (3, 1), (4, 60), (14, 9999), (15, "nan"), (15, -1), (None, None)):
        epw(src, index=index, value=value, count=3)
        with pytest.raises(ValueError):
            climate.convert(src)
    assert not (tmp_path / "weather.wea").exists()


def test_solar_warning_traces_correct_local_time_and_unknown_diagnostic_fails(tmp_path):
    src = tmp_path / "weather.epw"
    epw(src)
    climate.convert(src)
    wea = (tmp_path / "weather.wea").read_bytes()
    mask = schedule.mask(load_json(SETTINGS)["occupancy"])
    issues = climate.warnings(["gendaymtx: warning - unusually bright at 5.5 on 8-18"], wea, mask)
    assert issues[0]["local_midpoint"] == "2001-08-18T05:30:00" and not issues[0]["occupied"]
    assert issues[0]["direct_normal_wh_m2"] == issues[0]["hour_index"] / 10
    for text in ("fatal", "gendaymtx: warning - unusually bright at 25.5 on 8-18", "unknown tool"):
        with pytest.raises(ValueError):
            climate.warnings([text], wea, mask)


def test_reject_unknown_solver_and_unexpected_precision_before_accepting_results(tmp_path):
    hashes = {"bin/" + tool + ".exe": "test" for tool in manifest.TOOLS}
    data = dict(
        tools={
            name: dict(path=str(tmp_path / "bin" / (name + ".exe")), sha256="test") for name in manifest.TOOLS
        },
        commands=[dict(command=["gendaymtx", "-m", "1"], returncode=0, stderr="")],
    )
    with pytest.raises(ValueError, match="gendaymtx"):
        manifest._check_run(
            data, tmp_path, hashes, 2, profiles.options(load_json(SETTINGS))["passes"]["coarse"], False
        )
    data["tools"]["oconv"]["sha256"] = "changed"
    with pytest.raises(ValueError, match="identity"):
        manifest._check_run(data, tmp_path, hashes, 2, {}, False)


def test_reject_transposed_foreign_or_trailing_illuminance(tmp_path):
    path = tmp_path / "readings.npy"
    for shape, dtype in [((8760, 2), "f4"), ((2, 8759), "f4"), ((2, 8760), "f8"), ((2, 8760), ">f4")]:
        np.save(path, np.zeros(shape, dtype=dtype))
        with pytest.raises(ValueError):
            evidence._array(path, 2)
    np.save(path, np.zeros((2, 8760), dtype="<f4"))
    assert evidence._array(path, 2).size == 17520
    with path.open("ab") as stream:
        stream.write(b"x")
    with pytest.raises(ValueError):
        evidence._array(path, 2)


def test_wrong_room_and_grid_fail_before_solving(monkeypatch, tmp_path):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    config = tmp_path / "settings.json"
    dump_json(config, dict(load_json(SETTINGS), coarse_spacing_m=0.1))
    with pytest.raises(ValueError, match="wider spacing"):
        daylight_year.run(MODEL, CASE, config, tmp_path / "run", frame="office-local")
    assert not (tmp_path / "run").exists()
    case = tmp_path / "other.json"
    dump_json(case, dict(load_json(CASE), space_uid="different"))
    with pytest.raises(ValueError, match="room UID"):
        daylight_year.run(MODEL, case, SETTINGS, tmp_path / "run", frame="office-local")


@pytest.mark.skipif(os.getenv("BSA_TEST_MOOSAS_RUNTIME") != "1", reason="Requires verified Windows MOOSAS")
def test_issue_relocate_recompute_and_reject_edited_hour(monkeypatch):
    with work_area.scratch() as project:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(project))
        settings = project / "settings.json"
        dump_json(settings, dict(load_json(SETTINGS), coarse_spacing_m=2))
        args = dict(source=MODEL, scenario=CASE, settings=settings, frame="office-local", compare=SHIFT)
        out = project / "issued"
        result = daylight_year.run(**args, out=out)
        assert not result["design_accepted"] and not result["replayed"]
        assert result["comparison"]["changed_windows"] == ["W-East"]
        assert result["cases"]["baseline"]["grids"]["refined"]["points"] == 48
        assert result["cases"]["alternative"]["grids"]["coarse"]["occupied_hours"] == 3650
        receipt = load_json(out / "daylight-year.json")
        assert all(file_hash(out / k) == v for k, v in receipt["files"].items())
        folder = out.rename(project / "review")
        assert daylight_year.verify(**args, run_dir=folder)["replayed"]
        target = folder / "alternative/refined/illuminance_direct.npy"
        data = np.load(target, allow_pickle=False)
        data[1, -1] += 1
        np.save(target, data)
        with pytest.raises(ValueError, match="illuminance_direct"):
            daylight_year.verify(**args, run_dir=folder)
