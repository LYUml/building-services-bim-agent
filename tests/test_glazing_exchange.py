"""Measure real native objects in fresh processes with opt-in host runtimes."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from bsa.model_adapters import read_model
from bsa.readback.codec import dump_json, load_json
from bsa.readback.comparison import glazing_differences
from bsa.source_refs import file_hash

from bsa import model_conversion, moosas_study, readback, work_area, workspace

EXAMPLES = workspace.ROOT / "examples/model-readback"
FRAME = "office-local"
SKP = pytest.mark.skipif(os.getenv("BSA_TEST_SKETCHUP") != "1", reason="Requires signed SketchUp C API")
MOOSAS = pytest.mark.skipif(
    os.getenv("BSA_TEST_MOOSAS_RUNTIME") != "1", reason="Requires MOOSAS installation"
)


@pytest.fixture
def project(monkeypatch):
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


@SKP
def test_measure_native_faces_and_retain_them_in_exchange(project):
    fixture = Path(__file__).with_name("fixtures").resolve() / "sketchup_glazing.py"
    subprocess.run(
        [sys.executable, "-B", "-I", str(fixture)],
        check=True,
        cwd=project,
        timeout=120,
        env={**os.environ, **work_area.environment(project)},
    )

    def raw(name):
        return read_model("sketchup", project / (name + ".skp"), frame=FRAME)

    base = raw("office")
    assert base.evidence["profile"] == "A-ROOM"
    assert base.evidence["measured_glazing_faces"] == 2
    assert base.native["W-East"]["measured_net_m2"] == pytest.approx(1.92)
    assert all(g.space_uid == base.model.spaces[0].uid for g in base.model.glazing)
    initial = {g.uid: g for g in base.model.glazing}
    changed = {g.uid: g for g in raw("shift").model.glazing}
    assert changed["W-East"].sill_center_m == pytest.approx((8, 3.125, 1.1))
    assert initial["W-East"].sill_center_m == pytest.approx((8, 3, 1.1))
    for key in ("outside", "trapezoid"):
        with pytest.raises(ValueError, match="vertical rectangle"):
            raw(key)
    source = project / "mixed.json"
    data = load_json(EXAMPLES / "model.json")
    data["glazing"] = load_json(EXAMPLES / "glazed-office.json")["glazing"]
    dump_json(source, data)
    output = project / "native"
    args = dict(frame=FRAME, targets=["sketchup"], brief=EXAMPLES / "duties.json")
    result = model_conversion.run(source, output, **args)
    assert result["complete"], result
    reopened = read_model("sketchup", output / "sketchup/model.skp", frame=FRAME)
    assert reopened.evidence["connectors"] == 12
    assert not glazing_differences(readback.read(source), reopened.model, tolerance=1e-7)
    assert model_conversion.verify(source, output, **args)["replayed"]


@MOOSAS
def test_native_parent_and_window_identity_must_agree(project):
    src = project / "window.json"
    doc = load_json(EXAMPLES / "glazed-office.json")
    doc["glazing"][1]["uid"] = "Survey west / net 2"
    dump_json(src, doc)
    out = project / "rdf"
    args = dict(frame=FRAME, targets=["moosas_rdf"])
    report = model_conversion.run(src, out, **args)
    assert report["complete"], report
    comparison = load_json(out / "moosas_rdf/comparison.json")
    assert comparison["glazing"]["count"] == 2 and "glazing" not in comparison["omitted"]
    assert model_conversion.verify(src, out, **args)["replayed"]
    file = out / "moosas_rdf/model.ttl"
    obs = read_model("moosas_rdf", file, frame=FRAME)
    assert not glazing_differences(readback.read(src), obs.model, tolerance=1e-6)
    hosts = obs.native["room-a"]["glazing_parents"]
    assert len(set(hosts.values())) == 2
    data = file.read_text(encoding="utf8")
    for key, old, new in [
        ("missing", "bsa:netGlazingCount 2", "bsa:netGlazingCount 1"),
        ("parent", hosts["W-East"], hosts["Survey west / net 2"]),
    ]:
        if key == "parent":
            lines = [s.replace(old, new) if "bsa:identity " in s else s for s in data.splitlines()]
            edited = "\n".join(lines) + "\n"
        else:
            edited = data.replace(old, new)
        assert edited != data
        invalid = project / (key + ".ttl")
        invalid.write_text(edited, encoding="utf8")
        with pytest.raises(ValueError, match="parent wall|inventory"):
            read_model("moosas_rdf", invalid, frame=FRAME)


@MOOSAS
def test_study_replays_with_byte_identical_solver_input(project):
    src = project / "sample.json"
    scenario = project / "case.json"
    dump_json(src, load_json(EXAMPLES / "glazed-office.json"))
    dump_json(scenario, load_json(EXAMPLES / "moosas-glazing.json"))
    out = project / "study"
    result = moosas_study.run(src, scenario, out, frame=FRAME)
    assert not result["design_accepted"]
    assert result["metrics"]["idf"]["net_window_m2"] == pytest.approx({"W-East": 1.92, "W-West": 1.92})
    assert load_json(out / "inputs.json")["geometry"]["glazing_source"] == "model"
    previous = file_hash(out / "annual.idf")
    assert moosas_study.verify(src, scenario, out, frame=FRAME)["replayed"]
    assert file_hash(out / "annual.idf") == previous
