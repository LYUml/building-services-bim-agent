"""Third-party test code and caches stay in the test job, even on failure."""

import os
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

from bsa import cli, upstream_tests


@pytest.fixture
def local_checkout(tmp_path, monkeypatch):
    checkout = tmp_path / "upstream"
    (checkout / ".git").mkdir(parents=True)
    (checkout / "original").write_text("preserve")
    root = tmp_path / "BSA-Work"
    active = root / "Temp" / "other" / "live.rvt"
    active.parent.mkdir(parents=True)
    active.write_bytes(b"still active")
    monkeypatch.setenv("BSA_WORK_ROOT", str(root))
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(checkout))
    monkeypatch.setenv("GIT_DIR", str(checkout / ".git"))
    yield checkout
    assert (checkout / "original").read_text() == "preserve"
    assert list(active.parent.parent.iterdir()) == [active.parent]
    assert active.read_bytes() == b"still active"
    assert os.environ["BSA_PROJECT_ROOT"] == str(checkout)
    assert os.environ["GIT_DIR"] == str(checkout / ".git")


@pytest.mark.parametrize("result", [0, 1])
def test_pytest_cli_isolates_real_child_and_propagates_result(local_checkout, monkeypatch, result):
    execute = subprocess.run

    def stage(args, **kwargs):
        if args[0] != "git":
            return execute(args, **kwargs)
        assert "GIT_DIR" not in kwargs["env"]
        with zipfile.ZipFile(args[args.index("--output") + 1], "w") as archive:
            archive.writestr("test_demo.py", """
import os, tempfile
from pathlib import Path
def test_scope():
    root = Path.cwd().parent
    assert Path(tempfile.gettempdir()) == root
    for key in ('TEMP', 'TMP', 'LOCALAPPDATA', 'HOME', 'NUGET_PACKAGES',
                'DOTNET_CLI_HOME', 'APPDATA', 'PIP_CACHE_DIR', 'BSA_PROJECT_ROOT'):
        assert Path(os.environ[key]).is_relative_to(root)
    Path('runs').mkdir()
    (Path(os.environ['LOCALAPPDATA']) / 'unused.cache').touch()
    assert %d == 0
""" % result)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(upstream_tests.subprocess, "run", stage)
    monkeypatch.setattr(sys, "argv", ["bsa", "test-upstream", "pytest", "--source", str(local_checkout)])
    assert cli.main() == result


@pytest.mark.parametrize("filename, code", [
    ("test_bad.py", r'path = "C:\\runs\\lost"'),
    ("test_bad.py", 'path = "C:/temp/cache"'),
    ("../outside.py", "pass"),
])
def test_unexpected_paths_stop_before_launch(local_checkout, monkeypatch, filename, code):
    def stage(args, **kwargs):
        assert args[0] == "git"
        with zipfile.ZipFile(args[args.index("--output") + 1], "w") as archive:
            archive.writestr(filename, code)

    monkeypatch.setattr(upstream_tests.subprocess, "run", stage)
    with pytest.raises(ValueError, match="fixed root path|Unsafe"):
        upstream_tests.run("pytest", local_checkout)


def test_runner_fails_closed_on_changed_source(local_checkout, monkeypatch):
    def stage(args, **kwargs):
        assert args[0] == "git" and upstream_tests.TEST_RUNNER_COMMIT in args
        with zipfile.ZipFile(args[args.index("--output") + 1], "w") as archive:
            archive.writestr("src/Revit.TestRunner.Test/Communication/CommunicationTest.cs", "changed")

    monkeypatch.setattr(upstream_tests.subprocess, "run", stage)
    with pytest.raises(ValueError, match="Unexpected test runner"):
        upstream_tests.run("revit-testrunner", local_checkout)
