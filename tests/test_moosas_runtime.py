"""Host-only acquisition, verification and discovery without starting an engine."""

import hashlib
import io
import json
import re
import subprocess
import zipfile

import pytest
from bsa.moosas_runtime import host, sources

from bsa import work_area


def test_release_is_explicit_and_full():
    pin = host.release()
    assert set(pin["archives"]) == {"core", "py312", "addon"}
    assert len(pin["distributions"]) == 82
    assert len(pin["bundled"]) == 2
    for info in pin["archives"].values():
        sources._trusted(info["url"])
        assert re.fullmatch("[0-9a-f]{64}", info["sha256"])
    for section in ("distributions", "bundled", "entrypoints"):
        assert all(re.fullmatch("[0-9a-f]{64}", s) for s in pin[section].values())
    assert len(host.identity()) == 64


@pytest.mark.parametrize("name", ["..", "/tmp", "relative/elsewhere", "CON:", "", None])
def test_runtime_paths_are_fixed(name):
    with pytest.raises(ValueError):
        work_area.runtime(name)


@pytest.mark.parametrize(
    "url",
    ["file:///install", "http://pypi.org/package", "https://pypi.org.other/", "https://pypi.org@elsewhere/"],
)
def test_no_external_source(url):
    with pytest.raises(ValueError):
        sources._trusted(url)


@pytest.mark.parametrize("member", ["package/../escape", "package//escape"])
def test_offline_source_digest_and_archive_path(tmp_path, monkeypatch, member):
    monkeypatch.setattr(sources, "_open", lambda *a: pytest.fail("Unexpected network access"))
    path = tmp_path / "case.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(member, b"invalid")
    target = tmp_path / "target"
    target.mkdir()
    with pytest.raises(ValueError, match="SHA-256"):
        sources._acquire((path.name, "0" * 64, None), target, tmp_path)
    with pytest.raises(ValueError, match="archive path"):
        sources._extract(path, target, "package/")
    assert not (tmp_path / "escape").exists()


def test_receipt_covers_new_and_modified_files(tmp_path, monkeypatch):
    root = tmp_path / "host"
    exe = root / "python/python.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"fixture")
    (exe.parent / "python312._pth").write_text(host.SEARCH, encoding="ascii")
    release = dict(schema="test", entrypoints={"python/python.exe": hashlib.sha256(b"fixture").hexdigest()})
    monkeypatch.setattr(host, "release", lambda: release)
    receipt = dict(schema="test", release=host.identity(), inventory=host.inventory(root), probe={})
    (root / host.RECEIPT).write_text(json.dumps(receipt))
    assert host.verify(root) == receipt
    extra = root / "code.py"
    extra.write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="differs"):
        host.verify(root)
    # A new receipt cannot bless a replacement interpreter with a different digest.
    exe.write_bytes(b"edited")
    receipt["inventory"] = host.inventory(root)
    (root / host.RECEIPT).write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="differs"):
        host.verify(root)


def test_missing_runtime_status_never_installs(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_WORK_ROOT", str(tmp_path / "work"))
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("Attempted to launch"))
    assert host.status()["ready"] is False
    assert not (tmp_path / "work").exists()


def test_partial_transfers_retry_without_weakening_the_pin(tmp_path, monkeypatch):
    item = ("release.zip", hashlib.sha256(b"complete").hexdigest(), "https://codeload.github.com/test")
    data = iter((b"truncated", b"complete", b"bad", b"bad", b"bad"))
    monkeypatch.setattr(sources, "_open", lambda _: io.BytesIO(next(data)))
    sources._acquire(item, tmp_path, None)
    assert (tmp_path / item[0]).read_bytes() == b"complete"
    with pytest.raises(ValueError, match="SHA-256"):
        sources._acquire(item, tmp_path, None)
