import json
import sys
from types import SimpleNamespace
from pathlib import Path

import pytest

from bsa import revit_batch
from bsa._native_receipt import require_native_path, write_native_receipt


class Boxed:
    def __init__(self, n):
        self.n = n

    def __str__(self):
        return str(self.n)


def test_private_document_identity(tmp_path):
    expected = str(tmp_path / "Air.rvt")
    require_native_path(expected, expected)
    for other in ("", "Air.rvt", expected + ".bak", str(tmp_path / "else" / "Air.rvt")):
        with pytest.raises(ValueError, match="path"):
            require_native_path(other, expected)


@pytest.mark.parametrize(
    "program",
    [
        "import os\na=os.path.commonpath(paths)",
        "from os import path as p\nprint(p.commonpath(xs))",
        "from ntpath import commonpath as parent",
        "import os.path as folder\nx=folder.commonpath",
        "from os.path import commonpath",
        "name = f'Room {n}'",
        "if (x := 3): pass",
    ],
)
def test_incompatible_job_fails_before_revit(tmp_path, monkeypatch, program):
    runner = tmp_path / "runner" / "bin" / "runner.dll"
    (tmp_path / "pyRevitLabs.PyRevit.dll").touch()
    host = tmp_path / "Revit.exe"
    host.touch()
    monkeypatch.setattr(revit_batch, "file_hash", lambda _: revit_batch.RUNNER_SHA256)
    monkeypatch.setattr(
        revit_batch.subprocess, "Popen", lambda *a, **k: pytest.fail("Host launched")
    )
    with pytest.raises(ValueError, match="IronPython"):
        revit_batch.start(tmp_path / "job", host, runner, {}, program)
    assert not (tmp_path / "job").exists()


def test_fixed_native_programs_can_be_preflighted():
    root = Path(revit_batch.__file__).parent
    for p in [
        root / "_native_receipt.py",
        root / "_read_services.py",
        *(
            root.parent / job / "_revit.py"
            for job in ("plant", "roomair", "split_system")
        ),
        root.parent / "plant" / "_reconcile.py",
        root.parent / "plant" / "_join_job.py",
    ]:
        revit_batch.check_program(p.read_text("utf8"))
    revit_batch.check_program("print('os.path.commonpath')\nreport.commonpath(x)")


def test_clr_integers_survive_as_integers(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "System", SimpleNamespace(Int64=Boxed))
    path = tmp_path / "result.json"
    values = [-(2**63), -1, 0, 41, 2**53 + 1, 2**63 - 1]
    write_native_receipt(str(path), dict(items=[Boxed(x) for x in values]))
    with pytest.raises(ValueError, match="Preserve"):
        write_native_receipt(str(path), {})
    saved = json.loads(path.read_text())["items"]
    assert saved == values and all(type(n) is int for n in saved)


@pytest.mark.parametrize("invalid", [object(), float("inf"), float("nan")])
def test_unreadable_result_returns_diagnostic_only(tmp_path, invalid):
    path = tmp_path / "result.json"
    write_native_receipt(str(path), dict(elements=[1, invalid]))
    assert set(json.loads(path.read_text())) == {"error"}
    with pytest.raises(ValueError, match="receipt encoding failed"):
        revit_batch.wait(path, None)
    assert not path.with_suffix(".json.tmp").exists()


def test_refuse_stale_partial(tmp_path):
    partial = tmp_path / "result.json.tmp"
    partial.write_text("previous")
    result = tmp_path / "result.json"
    with pytest.raises(FileExistsError):
        write_native_receipt(str(result), dict(status="ok"))
    assert not result.exists() and partial.read_text() == "previous"
