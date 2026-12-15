"""Native launch boundary regressions. No design calls or access to a live station."""

import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

import pytest


@pytest.fixture()
def launcher(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import transport

    project = tmp_path.resolve()
    (project / "scratch").mkdir()
    (project / "draft").mkdir()
    monkeypatch.setenv("TEMP", str(project / "draft"))
    return transport, project


def test_fresh_host_cache_between_attempts(launcher):
    transport, project = launcher
    first, second = [transport._environment(project) for _ in range(2)]
    assert first["TEMP"] != second["TEMP"]
    assert first["TEMP"] == first["TMP"] == first["TMPDIR"]
    assert Path(first["TEMP"]).parent == project / "scratch"
    assert Path(first["TEMP"]).is_dir()
    assert transport.os.environ["TEMP"] == str(project / "draft")
    assert not list((project / "draft").iterdir())


def test_missing_and_aliased_scratch_rejected(launcher, monkeypatch):
    transport, project = launcher
    scratch = project / "scratch"
    scratch.rmdir()
    with pytest.raises(ValueError, match="private scratch"):
        transport._environment(project)
    scratch.mkdir()
    resolve = Path.resolve
    monkeypatch.setattr(
        Path,
        "resolve",
        lambda p, *a, **kw: project / "draft" if p == scratch else resolve(p, *a, **kw),
    )
    with pytest.raises(ValueError, match="private scratch"):
        transport._environment(project)


@pytest.mark.parametrize(
    "status,returned", [(0, True), (0, False), (3, False), (None, False)]
)
def test_inner_result_survives_nonzero_or_unconfirmed_exit(
    launcher, monkeypatch, status, returned
):
    transport, project = launcher
    journal = project / "draft" / "invoke.txt"

    class Child:
        pid = 9825

        def wait(self, timeout):
            assert timeout == 1080
            if status is None:
                raise subprocess.TimeoutExpired("test", timeout)
            if returned:
                (journal.parent / "script-returned.txt").write_bytes(b"Closed")
            return status

    def start(cmd, cwd, env):
        assert cmd == [sys.executable, str(journal)] and cwd == journal.parent
        assert Path(env["TEMP"]).parent == project / "scratch"
        return Child()

    monkeypatch.setattr(transport.subprocess, "Popen", start)
    if status == 0 and returned:
        assert transport._launch(project, sys.executable, journal) == 0
    else:
        with pytest.raises(
            RuntimeError if status is not None else subprocess.TimeoutExpired
        ):
            transport._launch(project, sys.executable, journal)
    data = json.loads((journal.parent / "transport-result.json").read_text())
    assert data["confirmed_exit"] == (status is not None)
    assert data["script_returned_without_documents"] == returned
    assert data["exit_code"] == status and data["pid"] == 9825
    assert data["elapsed_s"] >= 0
    assert (project / "scratch" / data["scratch"]).is_dir()


@pytest.mark.skipif(
    not (os.environ.get("BSA_TEST_REVIT") and os.environ.get("BSA_TEST_PYREVIT")),
    reason="Requires a fresh licensed Revit process and the reviewed runner",
)
def test_private_host_cache_does_not_break_draft_seal(launcher, monkeypatch):
    transport, project = launcher
    import seals

    monkeypatch.chdir(project)
    (project / "sentinel").write_text("development host test", encoding="ascii")
    config = {
        "revit": os.environ["BSA_TEST_REVIT"],
        "runner": os.environ["BSA_TEST_PYREVIT"],
    }
    (project / "host.json").write_text(json.dumps(config), encoding="utf8")
    source = project / "draft" / "inspect.py"
    target = project / "draft" / "journal"
    source.write_text(
        "from System import Environment\n"
        "from System.IO import File,Path\n"
        "if __revit__.Application.Documents.Size: raise RuntimeError('Expected no documents')\n"
        "File.WriteAllText(Path.Combine(PROJECT, 'draft', 'observed.txt'), Environment.GetEnvironmentVariable('TEMP'))\n",
        encoding="utf-8",
    )
    assert transport.revit(source, target) == 0
    outcome = json.loads((target / "transport-result.json").read_text())
    assert outcome["confirmed_exit"] and outcome["script_returned_without_documents"]
    observed = Path(
        (project / "draft" / "observed.txt").read_text(encoding="utf-8-sig")
    )
    root = project / "scratch" / outcome["scratch"]
    # Revit may redirect its own TEMP once more into a per-session UUID.
    if observed != root:
        assert (
            observed.parent == root and str(uuid.UUID(observed.name)) == observed.name
        )
    assert observed.resolve().is_relative_to(root) and root.resolve(strict=True) == root
    assert "journal/transport-result.json" in seals.index(project / "draft")
