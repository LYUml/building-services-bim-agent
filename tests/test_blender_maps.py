"""Editable native Blender workplanes and direct edits to separate test copies."""

import os
import subprocess
from pathlib import Path

import pytest
from bsa.model_adapters import Host, blender, read_model
from bsa.model_adapters.blender import maps
from bsa.readback.comparison import compare
from bsa.source_refs import file_hash
from test_result_grid import overcast, sample

from bsa import work_area


def test_collapsed_binary32_vertices_must_fail():
    model, grid = overcast(sample())
    for row in grid["cells"]:
        for p in row["loops_m"][0]:
            p[0] += 1.0e10
    with pytest.raises(ValueError, match="preserve distinct"):
        maps._vertices(grid)


@pytest.mark.skipif(os.getenv("BSA_TEST_BLENDER") != "1", reason="Requires Blender background host")
def test_reopen_coloured_triangles_camera_and_raw_samples(monkeypatch):
    model, grid = overcast(sample(irregular=True))
    with work_area.scratch() as job:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(job))
        path = job / "original.blend"
        maps.write(model, grid, path)
        before = file_hash(path)
        with pytest.raises(ValueError, match="new Blender"):
            maps.write(model, grid, path)
        check = maps.reopen(model, grid, path)
        report = check["evidence"]
        assert report["tessellated_triangles"] == 38 and report["labels"] == 5
        assert report["geometry"]["area_m2"] == pytest.approx(45.91)
        assert 0 < report["geometry"]["max_corner_error_m"] <= report["binary32_error_m"] < 1e-6
        assert len(check["ids"]) == 16
        room = read_model("blender", path, frame=model.frame).model
        assert compare(model, room, precision=blender.PRECISION)["status"] == "preserved"
        assert not room.elements and not room.architecture
        fixture = Path(__file__).with_name("fixtures").resolve() / "blender_result_edits.py"
        settings = {
            key: str(job / key)
            for key in (
                "BLENDER_USER_RESOURCES",
                "BLENDER_USER_CONFIG",
                "BLENDER_USER_SCRIPTS",
                "BLENDER_USER_EXTENSIONS",
            )
        }
        subprocess.run(
            [
                str(blender.executable(Host())),
                "--background",
                "--factory-startup",
                "--disable-autoexec",
                "--offline-mode",
                "--python-exit-code",
                "71",
                "--python",
                str(fixture),
            ],
            check=True,
            timeout=180,
            cwd=job,
            env={**os.environ, **work_area.environment(job), **settings},
        )
        for name, fragment in (
            ("moved", "vertex"),
            ("repainted", "colour"),
            ("reading", "changed on"),
            ("hidden", "Hidden"),
            ("view", "camera|label"),
            ("north", "projected pane"),
            ("lighting", "shading"),
        ):
            with pytest.raises(ValueError, match=fragment):
                maps.reopen(model, grid, job / (name + ".blend"))
        assert before == file_hash(path)
