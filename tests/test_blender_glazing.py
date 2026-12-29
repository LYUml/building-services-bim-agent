"""Real Blender reopens for tagged services, net panes and a plain metric survey."""

import os
import subprocess
from pathlib import Path

import pytest
from bsa.model_adapters import Host, blender, read_model
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

from bsa import model_exchange, work_area, workspace

pytestmark = pytest.mark.skipif(os.getenv("BSA_TEST_BLENDER") != "1", reason="Optional installed Blender")
DEMO = workspace.ROOT / "examples/model-readback"
FRAME = "office-local"


def _models(project):
    script = Path(__file__).parent / "fixtures/blender_glazing.py"
    cmd = [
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
    with work_area.scratch() as root:
        subprocess.run(
            cmd,
            check=True,
            cwd=project,
            env={
                **os.environ,
                **work_area.environment(root),
                "BLENDER_USER_RESOURCES": str(root / "test-user"),
            },
            timeout=120,
        )


def test_reopen_edited_blender_quads_and_independent_survey(monkeypatch):
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        data = load_json(DEMO / "model.json")
        data["glazing"] = load_json(DEMO / "glazed-office.json")["glazing"]
        src = root / "input.json"
        dump_json(src, data)
        out = root / "blender"
        options = dict(frame=FRAME, adapter="exchange", target="blender", brief=DEMO / "duties.json")
        assert model_exchange.run(src, out, **options)["conversion"]["status"] == "preserved"
        assert model_exchange.verify(src, out, **options)["conversion"]["air"] == "pass"
        original = out / "model.blend"
        digest = file_hash(original)
        _models(out)
        assert file_hash(original) == digest

        def read(name):
            return read_model("blender", out / (name + ".blend"), frame=FRAME)

        survey = read("survey")
        assert survey.evidence["profile"] == "A-ROOM" and not survey.model.elements
        assert survey.evidence["measured_glazing_faces"] == 2
        assert survey.native["room-a"]["measured_volume_m3"] == pytest.approx(144.0)
        assert survey.native["W-East"]["measured_net_m2"] == pytest.approx(1.92)
        moved = read("moved")
        assert moved.evidence["swept_envelopes_checked"] == 3
        east = next(w for w in moved.model.glazing if w.uid == "W-East")
        assert east.sill_center_m == pytest.approx((8, 3.125, 1.1))
        for name, reason in [
            ("invalid", "vertical rectangle"),
            ("orphan", "room parent"),
            ("missing", "unexpected Blender glazing"),
            ("scaled", "scaling"),
        ]:
            with pytest.raises(ValueError, match=reason):
                read(name)
