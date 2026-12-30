"""Independent reproduction of every saved result map from the original inputs."""

import csv
import os

import pytest
from bsa.readback.codec import dump_json, load_json, parse_json
from bsa.source_refs import file_hash

from bsa import daylight_year, moosas_daylight, work_area, workspace

EXAMPLE = workspace.ROOT / "examples/model-readback"
NATIVE = pytest.mark.skipif(
    os.environ.get("BSA_TEST_MOOSAS_RUNTIME") != "1", reason="Verified MOOSAS and Radiance required"
)


@pytest.mark.parametrize(
    "run,settings", [(daylight_year, "daylight-year.json"), (moosas_daylight, "daylight-review.json")]
)
def test_do_not_issue_an_assumed_window_as_a_measured_surface(run, settings, tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    out = tmp_path / "unexpected"
    with pytest.raises(ValueError, match="measured model glazing"):
        run.run(
            EXAMPLE / "model.json",
            EXAMPLE / "moosas-study.json",
            EXAMPLE / settings,
            out,
            frame="office-local",
            map_targets=["exchange"],
        )
    assert not out.exists()


@NATIVE
@pytest.mark.parametrize("year", [False, True])
def test_issue_and_replay_maps(year, monkeypatch):
    with work_area.scratch() as project:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(project))
        out = project / "study"
        settings = project / "settings.json"
        base = load_json(EXAMPLE / ("daylight-year.json" if year else "daylight-review.json"))
        if year:
            base["check_profile"] = "review"
        dump_json(settings, dict(base, profile="screen", coarse_spacing_m=2.0))
        args = dict(
            source=EXAMPLE / "glazed-office.json",
            scenario=EXAMPLE / "moosas-glazing.json",
            settings=settings,
            frame="office-local",
            map_targets=["exchange"],
        )
        run = daylight_year if year else moosas_daylight
        result = run.run(**args, out=out)
        assert not result["design_accepted"] and not result["replayed"]
        maps = result["maps"]
        case = maps["cases"]["baseline"]
        assert case["readings"] == ("check/baseline/refined/points.csv" if year else "baseline/readings.csv")
        with (out / case["readings"]).open(encoding="utf8") as stream:
            source = {
                row["sensor"]: row
                for row in csv.DictReader(stream)
                if row.get("pass", "refined") == "refined"
            }
        viewer = out / maps["viewer"]
        html = viewer.read_text(encoding="utf8")
        pages = parse_json(html.split('id="records">')[1].split("</script>")[0])
        assert len(pages) == (2 if year else 1)
        for page in pages:
            field = page["field"]
            assert field["status"] == result["status"] and field["design_accepted"] is False
            assert field["profile"] == ("review" if year else "screen")
            assert field["readings_sha256"] == file_hash(out / case["readings"])
            assert page["sources"]["csv"] == case["readings"]
            assert len(source) == len(page["cells"]) == 48 and page["area_m2"] == pytest.approx(48)
            assert not page["files"]
            metric = field["metric"]
            assert page["table"] == case["layers"][metric]["file"]
            for cell in page["cells"]:
                row = source[cell["sensor"]]
                if metric == "daylight-factor":
                    expected = (
                        100 * float(row["illuminance_lux"]) / field["parameters"]["diffuse_horizontal_lux"]
                    )
                elif metric == "daylight-autonomy":
                    expected = 100 * float(row["da"])
                else:
                    expected = float(row["direct_exceedance_hours"])
                assert cell["value"] == pytest.approx(expected)
        saved = out.rename(project / "relocated")
        before = {p: (file_hash(p), p.stat().st_mtime_ns) for p in saved.rglob("*") if p.is_file()}
        assert run.verify(**args, run_dir=saved)["replayed"]
        assert before == {p: (file_hash(p), p.stat().st_mtime_ns) for p in before}
        if not year:
            (saved / maps["viewer"]).write_bytes(b"modified")
            with pytest.raises(ValueError, match="result map"):
                run.verify(**args, run_dir=saved)
