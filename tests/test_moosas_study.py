"""Run trusted native engines only with an explicitly provisioned host."""

import csv
import json
import os
import shutil
import subprocess
import sys

import pytest
from bsa.readback.codec import dump_json, load_json

from bsa import moosas_study, work_area, workspace

DEMO = workspace.ROOT / "examples/model-readback"
pytestmark = pytest.mark.skipif(
    os.getenv("BSA_TEST_MOOSAS_RUNTIME") != "1", reason="Optional native MOOSAS host"
)


@pytest.fixture
def folder(monkeypatch):
    with work_area.scratch() as root:
        for name in ("model.json", "moosas-study.json"):
            shutil.copyfile(DEMO / name, root / name)
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


def _run(folder, cmd):
    p = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "bsa.cli",
            "moosas",
            "study",
            "model.json",
            "--frame",
            "office-local",
            "--scenario",
            "moosas-study.json",
            cmd,
            "products",
        ],
        cwd=folder,
        text=True,
        capture_output=True,
        timeout=190,
    )
    assert p.returncode == 0, p.stderr or p.stdout
    return json.loads(p.stdout)


def test_single_room_relocation_and_forged_csv(folder):
    summary = _run(folder, "--out")
    assert summary["metrics"]["hours"] == 8760
    assert not summary["design_accepted"] and not summary["metrics"]["idf"]["solver_executed"]
    assert _run(folder, "--verify")["replayed"]
    dest = folder / "products"
    results = load_json(dest / "results.json")
    assert results["idf"]["upstream_window_m2"]["W-East"] == pytest.approx(1.4)
    assert results["idf"]["net_window_m2"]["W-West"] == pytest.approx(1.92)
    assert results["thermal"]["annual"]["lighting_kwh"] == pytest.approx(907.2)
    assert results["thermal"]["annual"]["equipment_kwh"] == pytest.approx(1593)
    assert results["thermal"]["max_balance_residual_w"] < 1e-5
    assert results["daylight"]["point_count"] == 12 and results["daylight"]["mean_lux"] > 0
    assert results["airflow"]["paths"]["W-East"]["opening"]["area_m2"] == pytest.approx(0.192, abs=1e-6)
    assert results["airflow"]["inflow_m3_h"] == pytest.approx(689.02, abs=0.2)
    assert abs(results["airflow"]["mass_imbalance_kg_s"]) < 1e-7
    for name, n in (("hourly", 8760), ("monthly", 12), ("daylight", 12)):
        with (dest / (name + ".csv")).open(newline="") as f:
            assert len(list(csv.DictReader(f))) == n
    moved = folder / "moved"
    dest.rename(moved)
    paths = (folder / "model.json", folder / "moosas-study.json", moved)
    assert moosas_study.verify(*paths, frame="office-local")["replayed"]
    with (moved / "monthly.csv").open("a") as f:
        f.write("13,0,0,0,0\n")
    with pytest.raises(ValueError, match="monthly.csv"):
        moosas_study.verify(*paths, frame="office-local")


@pytest.mark.parametrize("mode", ["reverse", "neutral", "closed", "adjacent"])
def test_physical_controls(folder, mode):
    case = load_json(folder / "moosas-study.json")
    for w in case["windows"]:
        if mode == "reverse":
            w["pressure_pa"] *= -1
        elif mode == "neutral":
            w["pressure_pa"] = 0
        elif mode == "closed":
            w["open_area_fraction"] = 0
    if mode == "adjacent":
        case["windows"][0].update(sill_center_m=[8, 4.1, 1.14], pressure_pa=-2.5)
        case["windows"][1]["sill_center_m"] = [3, 0, 0.98]
    dump_json(folder / "control.json", case)
    out = folder / "study"
    moosas_study.run(folder / "model.json", folder / "control.json", out, frame="office-local")
    results = load_json(out / "results.json")
    flow = results["airflow"]
    if mode == "reverse":
        assert flow["paths"]["W-East"]["inflow_m3_h"] == pytest.approx(689.02, abs=0.2)
        assert flow["paths"]["W-West"]["outflow_m3_h"] == pytest.approx(689.02, abs=0.2)
    elif mode == "adjacent":
        assert flow["paths"]["W-East"]["applied_pa"] == -2.5
        assert results["daylight"]["maximum_lux"] > 0
        assert results["thermal"]["annual"]["cooling_input_kwh"] != pytest.approx(415.92436)
    else:
        assert flow["inflow_m3_h"] == flow["outflow_m3_h"] == 0
