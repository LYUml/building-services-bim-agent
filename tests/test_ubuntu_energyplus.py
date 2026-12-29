"""Bounded installation, invocation and completion checks for the Ubuntu engine."""

import hashlib
import sqlite3
from contextlib import closing

import pytest
from bsa.ubuntu_energyplus import host, release
from bsa.ubuntu_energyplus.install import _extract

from bsa import energy_completion, ubuntu_completion, ubuntu_energyplus


def test_status_never_installs_or_executes(tmp_path, monkeypatch):
    base = tmp_path / "host"
    monkeypatch.setenv("BSA_WORK_ROOT", str(base))
    monkeypatch.setattr(host, "_invoke", lambda *a: pytest.fail("Status ran a process"))
    assert not ubuntu_energyplus.status()["ready"]
    assert not base.exists()


def test_altered_archive_is_rejected_before_unpack(tmp_path):
    archive = tmp_path / release.ARCHIVE
    archive.write_bytes(b"unverified input")
    root = tmp_path / "host"
    with pytest.raises(ValueError, match="official"):
        _extract(archive, root)
    assert not root.exists()


@pytest.mark.parametrize("changed", ["engine", "library", "idd", "extra"])
def test_receipt_cannot_authorize_changed_binaries(tmp_path, monkeypatch, changed):
    files = {name: hashlib.sha256(name.encode()).hexdigest() for name in ("engine", "library", "idd")}
    monkeypatch.setattr(release, "FILES", files)
    monkeypatch.setattr(release, "ALIASES", {})
    for name in files:
        (tmp_path / name).write_bytes(name.encode())
    assert release.verify(tmp_path) == tmp_path
    (tmp_path / changed).write_bytes(b"unverified")
    with pytest.raises(ValueError):
        release.verify(tmp_path)


def _completion(root, flags):
    with closing(sqlite3.connect(root / "eplusout.sql")) as db:
        db.execute("CREATE TABLE Simulations (EnergyPlusVersion,Completed,CompletedSuccessfully)")
        db.execute("INSERT INTO Simulations VALUES(?,?,?)", [release.VERSION, *flags])
        db.commit()
    (root / "engine.log").write_text("EnergyPlus Completed Successfully.")
    (root / "eplusout.end").write_text("EnergyPlus Completed Successfully-- 0 Warning; 0 Severe Errors;")
    (root / "eplusout.err").write_text(release.VERSION)


@pytest.mark.parametrize("reason", ["ok", "integer", "partial", "exit", "severe", "other", "unknown"])
def test_only_pinned_text_defaults_with_complete_diagnostics(monkeypatch, tmp_path, reason):
    flags = {"integer": [0, 0], "partial": [1, 0], "other": ["FALSE", "TRUE"], "unknown": [None, None]}.get(
        reason, ["FALSE", "FALSE"]
    )
    _completion(tmp_path, flags)
    if reason == "severe":
        (tmp_path / "eplusout.err").write_text("** Severe ** error")
    code = int(reason == "exit")
    monkeypatch.setattr(release, "verify", lambda p: p)
    monkeypatch.setattr(release, "directory", lambda: tmp_path)
    actual = ubuntu_completion.inspect(tmp_path, code)
    assert actual["completion_verified"] == (reason == "ok")
    assert actual["known_unwritten_initial_flags"] == (reason == "ok")
    assert actual["sql_flags_raw"] == flags
    assert not actual["native_sql_success_flags_true"]
    strict = energy_completion.inspect(tmp_path, code, release.VERSION, release.FILES[release.EXECUTABLE])
    assert not strict["completion_verified"]


def test_default_flags_cannot_bypass_missing_host(monkeypatch, tmp_path):
    _completion(tmp_path, ["FALSE", "FALSE"])
    monkeypatch.setattr(release, "directory", lambda: tmp_path / "missing")
    with pytest.raises(ValueError, match="installation"):
        ubuntu_completion.inspect(tmp_path, 0)


def test_unsafe_dynamic_loader_separator_rejected(tmp_path):
    with pytest.raises(ValueError, match="directory"):
        host.linux_path(tmp_path / "unexpected;path")
