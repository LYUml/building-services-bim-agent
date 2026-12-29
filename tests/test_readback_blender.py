"""Background Blender round trips and independent edits, gated by host opt-in."""

import os
import subprocess
from pathlib import Path

import pytest
from bsa.model_adapters import Host, blender, read_model
from bsa.observed_air import review
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

from bsa import model_exchange, work_area, workspace

NATIVE = pytest.mark.skipif(
    os.environ.get("BSA_TEST_BLENDER") != "1", reason="Explicit background Blender runtime required"
)
EXAMPLE = workspace.ROOT / "examples/model-readback"
BRIEF = EXAMPLE / "duties.json"
FRAME = "office-local"


def test_blender_is_host_selected(monkeypatch):
    monkeypatch.setenv("BSA_BLENDER", "relative/blender.exe")
    with pytest.raises(ValueError, match="absolute"):
        blender.executable(Host())
    with pytest.raises(ValueError, match="executable"):
        blender.executable(Host(Path(__file__).resolve()))


@NATIVE
def test_native_room_hole_and_terminal_edits(monkeypatch):
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        data = load_json(EXAMPLE / "model.json")
        room = data["spaces"][0]
        room["loops_m"].append([[1, 1, 0], [1, 2, 0], [2, 2, 0], [2, 1, 0]])
        room["area_m2"] = 47.0
        source = root / "document.json"
        dump_json(source, data)
        run = root / "export"
        args = dict(adapter="exchange", target="blender", frame=FRAME, brief=BRIEF)
        summary = model_exchange.run(source, run, **args)
        assert summary["conversion"]["status"] == "preserved"
        assert model_exchange.verify(source, run, **args)["conversion"]["air"] == "pass"
        evidence = load_json(run / "reopened-quality.json")["evidence"]
        assert evidence["swept_envelopes_checked"] == 3
        saved = run / "model.blend"
        digest = file_hash(saved)
        script = Path(__file__).parent / "fixtures/readback_blender_edit.py"
        command = [
            str(blender.executable(Host())),
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "--offline-mode",
            "--python-exit-code",
            "73",
            "--python",
            str(script.resolve()),
        ]
        subprocess.run(
            command,
            check=True,
            cwd=run,
            env={
                **os.environ,
                **work_area.environment(root),
                "BLENDER_USER_RESOURCES": str(root / "test-user"),
            },
            timeout=120,
        )
        assert load_json(run / "volume.json") == pytest.approx(141.0, rel=1e-5)
        changed = read_model("blender", run / "moved.blend", frame=FRAME)
        checked = review(changed.model, load_json(BRIEF))
        assert checked["status"] == "fail"
        assert any(
            "displaced_joint" in f["evidence"].get("failures", ()) for f in checked["branches"][0]["findings"]
        )
        with pytest.raises(ValueError, match="run mesh"):
            read_model("blender", run / "mesh.blend", frame=FRAME)
        with pytest.raises(ValueError, match="tagged BSA"):
            read_model("blender", run / "untagged.blend", frame=FRAME)
        assert file_hash(saved) == digest


@NATIVE
def test_ifc_blender_ifc_without_sidecar(monkeypatch):
    pytest.importorskip("ifcopenshell")
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        source = EXAMPLE / "model.json"
        for step, (adapter, target) in enumerate(
            (("exchange", "ifc"), ("ifc", "blender"), ("blender", "ifc"))
        ):
            run = root / f"step-{step}"
            report = model_exchange.run(source, run, adapter=adapter, target=target, frame=FRAME, brief=BRIEF)
            assert report["conversion"]["status"] == "preserved"
            assert report["conversion"]["air"] == "pass"
            assert report["counts"]["reciprocal_pairs"] == 6
            source = run / report["conversion"]["file"]
