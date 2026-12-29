"""Optional study binding via the installed MOOSAS and annual EnergyPlus hosts."""

import csv
import os

import pytest
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash

from bsa import glazing_review, moosas_study, work_area, workspace

EXAMPLES = workspace.ROOT / "examples/model-readback"


@pytest.mark.skipif(os.getenv("BSA_TEST_MOOSAS_RUNTIME") != "1", reason="Requires the checked MOOSAS runtime")
def test_replay_study_and_refuse_changed_daylight_file(monkeypatch):
    source = EXAMPLES / "glazed-office.json"
    scenario = EXAMPLES / "moosas-glazing.json"
    flags = dict(frame="office-local", annual=os.getenv("BSA_TEST_MOOSAS_UBUNTU") == "1")
    with work_area.scratch() as project:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(project))
        study = project / "study"
        result = moosas_study.run(source, scenario, study, **flags)
        options = dict(study=study, scenario=scenario, **flags)
        root = project / "review"
        report = glazing_review.run(source, root, **options)
        assert report["sheet_set"]["pages"] == 5
        assert report["north_clockwise_deg"] == 0 and report["north_basis"]
        assert report["study"]["energyplus"] == flags["annual"]
        assert report["study"]["sha256"] == file_hash(study / "study.json")
        analysis = load_json(root / "analysis.json")
        assert analysis["warnings"] == result["warnings"]
        assert analysis["daylight"]["mean_lux"] == result["metrics"]["mean_lux"]
        with (root / "monthly.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == 12 and sum(int(q["hours"]) for q in rows) == 8760
        assert sum(float(q["cooling_input_kwh"]) for q in rows) == pytest.approx(
            result["metrics"]["annual"]["cooling_input_kwh"]
        )
        if flags["annual"]:
            assert sum(float(q["total_cooling_kwh"]) for q in rows) == pytest.approx(
                result["energyplus"]["ideal_loads_thermal_kwh"]["total_cooling"]
            )
        else:
            assert "total_cooling_kwh" not in rows[0]
        assert glazing_review.verify(source, root, **options)["replayed"]
        with (study / "daylight.csv").open("ab") as f:
            f.write(b"1,2,3,1000\r\n")
        with pytest.raises(ValueError, match="daylight"):
            glazing_review.run(source, project / "invalid", **options)
        assert not (project / "invalid").exists()
