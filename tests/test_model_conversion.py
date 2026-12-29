"""Exercise a single portable inspection shared across independent native outputs."""

import json
import shutil
import subprocess
import sys

import pytest
from bsa.model_adapters import ADAPTERS, TARGETS
from bsa.model_adapters.catalogue import detect, formats
from bsa.readback.codec import load_json

from bsa import exchange_session, model_conversion, workspace

DEMO = workspace.ROOT / "examples/model-readback"
OPTIONS = dict(frame="office-local", brief=DEMO / "duties.json", targets=["exchange", "dxf"])


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    return tmp_path


def test_detect_before_open(project):
    for name, adapter in (
        ("x.DXF", "dxf"),
        ("office.moosas.JSON", "moosas"),
        ("floor.JSON", "exchange"),
        ("source.ifc", "ifc"),
        ("scene.BLEND", "blender"),
        ("wing.3DM", "rhino"),
        ("wing.SKP", "sketchup"),
        ("study.TTL", "moosas_rdf"),
        ("spaces.gbXML", "gbxml"),
    ):
        p = project / name
        p.touch()
        assert detect(p) == adapter
    with pytest.raises(ValueError, match="folder"):
        detect(project)
    (project / "capture.json").touch()
    assert detect(project) == "revit"
    (project / "reopen.json").touch()
    with pytest.raises(ValueError, match="folder"):
        detect(project)
    (project / "raw.rvt").touch()
    with pytest.raises(ValueError, match="raw RVT"):
        detect(project / "raw.rvt")
    with pytest.raises(ValueError):
        model_conversion.run(project / "floor.JSON", project / "invalid", **OPTIONS)
    assert not (project / "invalid").exists()


def test_catalogue_does_not_run_an_application(project, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("Application launched"))
    records = formats(blender=project / "no-executable")["formats"]
    assert set(records) == set(ADAPTERS)
    assert not records["blender"]["dependencies_detected"]
    assert all(records[k]["writes"] == (k in TARGETS) for k in records)
    assert not records["revit"]["writes"] and records["moosas"]["projection"]
    assert records["exchange"]["filename"] == "model.json"


@pytest.mark.parametrize("targets", [[], ["dxf", "dxf"], ["revit"], ["../x"], "dxf"])
def test_explicit_targets_only(project, targets):
    with pytest.raises(ValueError):
        model_conversion.run(DEMO / "model.json", project / "invalid", **(OPTIONS | dict(targets=targets)))
    assert not (project / "invalid").exists()


def test_one_source_many_writers_and_replay(project, monkeypatch):
    src = DEMO / "model.json"
    out = project / "set"
    calls = []
    native = exchange_session.read_model

    def observe(name, path, **kwargs):
        calls.append(path)
        return native(name, path, **kwargs)

    monkeypatch.setattr(exchange_session, "read_model", observe)
    initial = model_conversion.run(src, out, **OPTIONS)
    assert initial["complete"] and initial["air"] == "pass" and not initial["design_accepted"]
    assert calls == [src, out / "dxf/model.dxf", out / "exchange/model.json"]
    assert all(initial["targets"][key]["status"] == "preserved" for key in OPTIONS["targets"])
    assert model_conversion.verify(src, out, **OPTIONS)["replayed"] and calls.count(src) == 2
    shutil.copytree(out, project / "relocated")
    assert model_conversion.verify(src, project / "relocated", **OPTIONS)["replayed"]
    with pytest.raises(ValueError, match="fresh"):
        model_conversion.run(src, out, **OPTIONS)
    with pytest.raises(ValueError, match="differs"):
        model_conversion.verify(src, out, **(OPTIONS | dict(targets=["dxf"])))
    (out / "dxf/reopened.json").write_text("{}")
    with pytest.raises(ValueError, match="dxf"):
        model_conversion.verify(src, out, **OPTIONS)


def test_partial_failure_retains_verified_target(project):
    dest = project / "part"
    opts = OPTIONS | dict(blender=project / "missing-blender", targets=["blender", "dxf"])
    res = model_conversion.run(DEMO / "model.json", dest, **opts)
    assert res["complete"] is False and res["targets"]["blender"]["status"] == "failed"
    assert res["targets"]["dxf"]["status"] == "preserved"
    assert load_json(dest / "dxf/comparison.json")["same_air_decisions"]
    with pytest.raises(ValueError, match="blender"):
        model_conversion.verify(DEMO / "model.json", dest, **opts)


def test_convert_command(project):
    def cli(*args):
        return subprocess.run(
            [sys.executable, "-B", "-m", "bsa.cli", *args],
            cwd=project,
            text=True,
            capture_output=True,
            timeout=90,
        )

    listing = cli("readback", "formats")
    assert listing.returncode == 0 and set(json.loads(listing.stdout)["formats"]) == set(ADAPTERS)
    shutil.copyfile(DEMO / "model.json", project / "test.json")
    args = ("convert", "test.json", "--frame", "office-local", "--to", "dxf", "exchange")
    for flag in ("--out", "--verify"):
        run = cli(*args, flag, "outputs")
        assert run.returncode == 0, run.stderr
        summary = json.loads(run.stdout)
        assert summary["complete"] and summary["replayed"] == (flag == "--verify")
    blocked = cli(
        "convert",
        "test.json",
        "--to",
        "blender",
        "dxf",
        "--frame",
        "office-local",
        "--blender",
        "missing",
        "--out",
        "part",
    )
    assert blocked.returncode == 2 and not json.loads(blocked.stdout)["complete"]
