"""Inspect host faces, materials, view and labels separately from the solver."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from bsa.model_adapters import read_model
from bsa.model_adapters.sketchup import PRECISION, maps
from bsa.readback.comparison import compare
from bsa.source_refs import file_hash
from test_result_grid import overcast, sample

from bsa import work_area

pytestmark = pytest.mark.skipif(
    os.getenv("BSA_TEST_SKETCHUP") != "1", reason="Signed SketchUp C API required"
)


def test_workplane_edits_and_reanalysis(monkeypatch):
    model, grid = overcast(sample())
    with work_area.scratch() as job:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(job))
        path = job / "original.skp"
        maps.write(model, grid, path)
        digest = file_hash(path)
        check = maps.reopen(model, grid, path)
        report = check["evidence"]
        assert len(check["ids"]) == len(grid["cells"])
        assert report["labels"] == 5 and report["legend_patches"] == 11
        assert report["projected_glazing"] == len(model.glazing)
        assert report["geometry"]["max_corner_error_m"] < 1e-9
        room = read_model("sketchup", path, frame=model.frame).model
        assert compare(model, room, precision=PRECISION)["status"] == "preserved"
        assert not room.architecture and not room.elements
        with pytest.raises(ValueError):
            maps.write(model, grid, path)
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                str(Path(__file__).with_name("fixtures").resolve() / "sketchup_result_edits.py"),
            ],
            check=True,
            cwd=job,
            timeout=100,
            env={**os.environ, **work_area.environment(job)},
        )
        for edit, fragment in (
            ("relocated", "faces overlap"),
            ("changed", "changed on"),
            ("repainted", "colour"),
            ("hidden", "Hidden result"),
            ("label", "label"),
            ("angle", "orthographic"),
        ):
            with pytest.raises(ValueError, match=fragment):
                maps.reopen(model, grid, job / (edit + ".skp"))
        assert digest == file_hash(path)


def test_preserve_hole_and_trimmed_faces():
    model, grid = overcast(sample(irregular=True))
    with work_area.scratch() as job:
        path = job / "hole.skp"
        maps.write(model, grid, path)
        check = maps.reopen(model, grid, path)
        assert check["evidence"]["geometry"]["area_m2"] == pytest.approx(45.91)
        assert any(len(r["loops_m"]) == 2 for r in check["grid"]["cells"])
