"""Explicit assumptions, geometry, annual calendar and physical file checks."""

import csv
from dataclasses import replace

import pytest
from bsa.model_adapters import read_model
from bsa.model_adapters.moosas_rdf import staging
from bsa.moosas_case import inputs, products, weather
from bsa.moosas_case.native.schedules import calendar
from bsa.readback.codec import load_json

from bsa import moosas_study, workspace

DEMO = workspace.ROOT / "examples/model-readback"


@pytest.fixture
def study():
    model = read_model("exchange", DEMO / "model.json", frame="office-local")
    return model, load_json(DEMO / "moosas-study.json")


def test_assumptions_are_separate_and_do_not_move_the_model(study, tmp_path):
    pytest.importorskip("shapely")
    obs, case = study
    original = obs.model.spaces[0].loops_m
    binding = inputs.bind(obs, case, external=False)
    assert binding["volume_m3"] == 144 and binding["omitted_service_ports"] == 12
    east = binding["openings"]["W-East"]
    assert east["area_m2"] == pytest.approx(1.92)
    assert east["polygon_m"][0] == [8, 2.2, 1.1]
    staging.prepare(tmp_path, obs.model, openings=binding["openings"])
    text = (tmp_path / "surfaces.gbxml").read_text()
    assert text.count("<Opening ") == 2 and 'id="W-West"' in text
    assert obs.model.spaces[0].loops_m == original
    with pytest.raises(ValueError, match="glazing"):
        inputs.bind(replace(obs, native={"room-a": {"glazing": 1}}), case, external=False)


@pytest.mark.parametrize(
    "edit",
    [
        dict(frame="local"),
        dict(space_uid="Z"),
        dict(area_m2=49),
        dict(height_m=4),
        dict(weather="project_epw"),
        dict(template="unknown"),
        dict(executable="worker.py"),
        dict(idf_ground_c=[18] * 11),
        dict(north="-X"),
        dict(windows=[]),
        dict(basis=" "),
        dict(airflow={"isothermal_c": 25, "leakage_pressure_pa": 0.0001}),
    ],
)
def test_no_implicit_changes_of_scope(study, edit):
    pytest.importorskip("shapely")
    obs, case = study
    with pytest.raises(ValueError):
        inputs.bind(obs, dict(case, **edit), external=False)


@pytest.mark.parametrize(
    "edit",
    [
        dict(uid="W-west"),
        dict(uid="W-../file"),
        dict(width_m=0.2),
        dict(width_m=True),
        dict(sill_center_m=[7.95, 3, 1]),
        dict(sill_center_m=[0, 3, 1]),
        dict(sill_center_m=[8, 0.7, 1]),
        dict(sill_center_m=[8, 3, -1]),
        dict(height_m=2),
        dict(pressure_pa=float("nan")),
        dict(open_area_fraction=1.2),
    ],
)
def test_reject_bad_glazing_or_forcing(study, edit):
    pytest.importorskip("shapely")
    obs, case = study
    case["windows"][0].update(edit)
    with pytest.raises(ValueError):
        inputs.bind(obs, case, external=False)


def test_schedule_preserves_first_and_last_hour_and_nonrepeating_days():
    expected = [i % 24 if i // 24 % 7 < 5 else 24 for i in range(8760)]
    expected[2411] = 42
    expected[-1] = 100
    actual = []
    groups = calendar(expected)
    for days, start, end in groups:
        assert len(days) == 7 and all(len(day) == 24 for day in days)
        for n in range((end - start).days + 1):
            actual.extend(days[n % 7])
    assert expected == actual and len(groups) == 4
    for bad in (expected[:-1], expected + [0], [float("inf")] * 8760):
        with pytest.raises(ValueError):
            calendar(bad)


def test_weather_must_have_exactly_one_hourly_year(tmp_path):
    source = tmp_path / "weather.epw"
    with source.open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["LOCATION", "Test", "A", "CN", "T", "ABC", 20, 105, 8, 25])
        w.writerows([["header"]] * 2)
        w.writerow(["GROUND TEMPERATURES", 1, 0.5, "", "", "", *([15] * 12)])
        w.writerows([["header"]] * 3)
        w.writerow(["DATA PERIODS", 1, 1])
        w.writerow([2006, 1, 1, 1, "", "", 25, 16, 60, 101325, *([0] * 25)])
    with pytest.raises(ValueError, match="8760"):
        weather.inspect(source)
    with source.open("a") as f:
        f.write(",".join(["2006", "1", "1", "1"] + ["0"] * 31))
    with pytest.raises(ValueError, match="contiguous"):
        weather.inspect(source)


def test_replay_permits_reordered_idf_objects_but_checks_every_field(tmp_path):
    job = tmp_path / "job"
    folder = job / "products"
    folder.mkdir(parents=True)
    root = tmp_path / "saved"
    root.mkdir()
    raw = "A,\n B;\n\nC,\n D;\n"
    for name in products.FILES:
        ((job if name == "geometry.ttl" else folder) / name).write_text(raw)
    products.save(job, root, False)
    (root / "annual.idf").write_text("C,\n D;\n\nA,\n B;\n")
    products.save(job, root, True)
    (root / "annual.idf").write_text("C,\n D;\n\nA,\n E;\n")
    with pytest.raises(ValueError, match="annual.idf"):
        products.save(job, root, True)


def test_input_scope_and_output_are_checked_before_launch(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    with pytest.raises(ValueError, match="fresh"):
        moosas_study.run("file", "case", tmp_path, frame="local")
    with pytest.raises(ValueError, match="project study"):
        moosas_study.run("file", tmp_path / "not-found.json", tmp_path / "out", frame="local")
    assert not (tmp_path / "out").exists()
