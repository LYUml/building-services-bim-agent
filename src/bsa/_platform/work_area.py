"""Host-owned disposable work, independent of the project and its evidence."""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import sys
import tempfile
import time
import warnings


def _link(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _plain(path):
    """Refuse to traverse links, junctions, mount points or network aliases."""
    # On Windows resolve(strict=False) can return a malformed path when another
    # process creates a missing ancestor mid-resolution. Check the existing
    # prefix strictly, then check the whole path again after mkdir.
    checked = False
    for directory in (path, *path.parents):
        try:
            linked = _link(directory)
        except FileNotFoundError:
            continue
        if linked:
            raise ValueError(f"Linked work directory: {directory}")
        if not checked:
            if directory.resolve(strict=True) != directory:
                raise ValueError(f"Non-canonical work directory: {directory}")
            checked = True
    if not checked:
        raise ValueError("No accessible work directory ancestor")
    return path


def root():
    """Only a host setting can choose this location. No argument comes from a brief."""
    configured = os.environ.get("BSA_WORK_ROOT")
    path = Path(configured) if configured else Path.home() / "Desktop" / "BSA-Work"
    if not path.is_absolute() or not path.name or ".." in path.parts or path == Path.home():
        raise ValueError("BSA_WORK_ROOT requires a dedicated absolute directory")
    if os.name == "nt" and path.drive.startswith("\\\\"):
        raise ValueError("Use a local work directory")
    from .workspace import protected
    if protected(path):
        raise ValueError("Read-only historical workspace")
    return _plain(path)


def _area(name):
    folder = _plain(root() / name)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return _plain(folder)


def runs():
    """Give each source installation a private default MCP project under Runs."""
    from .workspace import ROOT
    install = os.path.normcase(str(ROOT.resolve())).encode()
    name = "bsa-" + hashlib.sha256(install).hexdigest()[:12]
    return _area(Path("Runs") / name)


def runtime(name):
    """Address a fixed host-owned runtime without creating it during discovery."""
    if not isinstance(name,str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,71}",name):
        raise ValueError("Invalid runtime directory name")
    return _plain(root() / "Runtime" / name)


def tests():
    return _area("Tests")


def status():
    """Inspect without acquiring ownership of any old files."""
    base = root()
    temp = _plain(base / "Temp")
    return dict(root=str(base), runs=str(base / "Runs"), tests=str(base / "Tests"),
                temporary=str(temp), temporary_directories=len(list(temp.iterdir())) if temp.is_dir() else 0,
                keep_energy_raw=os.environ.get("BSA_KEEP_ENERGY_RAW") == "1")


def resolve_archive(original):
    """Locate a moved artifact without changing a sealed receipt or creating a link."""
    old = Path(original)
    if not old.is_absolute() or ".." in old.parts:
        raise ValueError("Expected an absolute historical path")
    base = root()
    index = _plain(base / "Archive" / "locations.json")
    if not index.is_file() or index.stat().st_size > 65536:
        raise ValueError("No local archive index")
    mapping = json.loads(index.read_text(encoding="utf-8-sig"))
    if not isinstance(mapping, dict) or not all(isinstance(v, str) for v in mapping.values()):
        raise ValueError("Invalid archive index")
    # A relocated runtime can have its own entry below a larger study directory.
    for source, relative in sorted(mapping.items(), key=lambda item: -len(item[0])):
        prefix = Path(source)
        if not prefix.is_absolute() or not old.is_relative_to(prefix):
            continue
        target = Path(relative) / old.relative_to(prefix)
        if (target.anchor or ".." in target.parts or not target.parts
                or target.parts[0] not in {"Archive", "Runtime", "Tests", "Runs"}
                or any(":" in part for part in target.parts)):
            raise ValueError("Invalid archive destination")
        located = _plain(base / target)
        if not located.exists():
            raise ValueError("The archived item is unavailable")
        return located
    raise ValueError("No matching historical path in the local archive index")


def retire_copy(path, identity, digest, *, source=None):
    """Remove one producer-owned file only if it still matches the retained content."""
    try:
        _plain(path)
        if source is not None:
            if source.resolve(strict=True) == path:
                return False
            with source.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                    return False
        before = path.lstat()
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or not os.path.samestat(identity, before)
            or before.st_mtime_ns != identity.st_mtime_ns
        ):
            return False
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                return False
        after = _plain(path).lstat()
        if (not os.path.samestat(before, after) or after.st_nlink != 1
                or after.st_mtime_ns != before.st_mtime_ns):
            return False
        path.unlink()
        return True
    except (OSError, ValueError):
        return False


_RELEASED = ".bsa-released"
_AUTODESK_LOCKS = (
    "adsk_adp_ipm_ipc_channel.lock",
    "adsk_adp_sdk_ipc_channel.lock",
    "adsk_odis_sdk.lock",
)


def _release_id(path, identity):
    return f"{path.name}:{identity.st_dev}:{identity.st_ino}"


def _retry_locks(parent):
    """Retry only zero-byte Autodesk locks from explicitly retired jobs."""
    for job in parent.glob("j-*"):
        try:
            if _link(job) or not job.is_dir():
                continue
            marker = job / _RELEASED
            if not marker.is_file() or _link(marker) or marker.stat().st_size > 128:
                continue
            if marker.read_bytes() != _release_id(job, job.lstat()).encode():
                continue
            _plain(job)
            for folder in job.iterdir():
                if (not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", folder.name)
                        or _link(folder) or not folder.is_dir()):
                    continue
                for name in _AUTODESK_LOCKS:
                    lock = folder / name
                    if lock.is_file() and not _link(lock) and lock.stat().st_size == 0:
                        lock.unlink()
                folder.rmdir()  # Never remove unexpected contents.
            if list(job.iterdir()) == [marker]:
                marker.unlink()
                job.rmdir()
        except (OSError, ValueError):
            continue  # Still locked, concurrently reclaimed or no longer owned.


def _remove_private(parent, path, identity, *, scratch_job=False):
    """Only retire the directory this process created. No age-based sweep."""
    try:
        if (path.parent != parent or _plain(path) != path
                or not os.path.samestat(identity, path.lstat())):
            raise ValueError("Temporary directory changed ownership")
        # shutil never follows symlinks. Refuse reparse trees as well, including
        # Windows junctions into user projects. Never change filesystem ACLs.
        for directory, dirs, files in os.walk(path, onerror=_raise_error):
            if any(_link(Path(directory) / name) for name in dirs + files):
                raise ValueError("Temporary tree contains links")
        if not scratch_job:
            shutil.rmtree(path)
            return
        # A short-lived Autodesk lock must not strand other files (including
        # the MCP response) or turn a completed calculation into a failure.
        for wait in (0, 0.15, 0.5):
            if wait:
                time.sleep(wait)
            if _plain(path) != path or not os.path.samestat(identity, path.lstat()):
                raise ValueError("Temporary directory changed during retirement")
            shutil.rmtree(path, ignore_errors=True)
            if not path.exists():
                return
        if os.path.samestat(identity, path.lstat()) and _plain(path) == path:
            with (path / _RELEASED).open("xb") as marker:
                marker.write(_release_id(path, identity).encode())
        raise OSError("Files still in use. Released Autodesk locks will be retried.")
    except (OSError, ValueError) as exc:
        warnings.warn(f"BSA kept temporary files in {path}: {exc}", RuntimeWarning)


def retire_installation(path, identity, *, local_identity=None):
    """Retire only generated engines from a *fresh* successful test installation."""
    if _plain(path) != path or not os.path.samestat(identity, path.lstat()):
        raise ValueError("Test installation moved")
    retained = []
    targets = [(path / part, part) for part in (
        ".bsa/venv", ".bsa/cadquery", ".bsa/web-ifc", ".bsa/pyrevit-runner",
        "tools/downloads", "tools/roomair-energyplus-25.2",
    )]
    if local_identity is not None:
        local = path.parent / "local"
        if _plain(local) != local or not os.path.samestat(local_identity, local.lstat()):
            raise ValueError("Test profile moved")
        targets.extend((local / part, "local/" + part) for part in (
            "BSA/runtimes", "Programs/Horizun/MCP",
        ))
        # clean_release sets BSA_WORK_ROOT to the fresh test installation's
        # parent. The host's shared interpreter must remain independent of it.
        targets.append((path.parent / "Runtime" / "Python", "Runtime/Python"))
    for folder, part in targets:
        if folder.exists():
            _remove_private(folder.parent, folder, folder.lstat())
            if folder.exists():
                retained.append(part)
    return retained


def _raise_error(exc):
    raise exc


def _new_job(parent):
    # On Windows tempfile.mkdtemp can retry an ACL denial as a name collision
    # billions of times. Retry only genuine collisions, with the same short names.
    for _ in range(16):
        path = parent / ("j-" + secrets.token_urlsafe(6))
        try:
            path.mkdir(mode=0o700)
        except FileExistsError:
            continue
        return _plain(path)
    raise FileExistsError(f"Unable to allocate a unique job in {parent}")


@contextmanager
def scratch():
    """One short, private path per process/call. Exits also cover errors and Ctrl+C."""
    parent = _area("Temp")
    _retry_locks(parent)
    path = _new_job(parent)
    identity = path.lstat()
    try:
        yield path
    finally:
        _remove_private(parent, path, identity, scratch_job=True)


def environment(job):
    """Pass only to a new child process, never patch a concurrent MCP server."""
    return dict(TEMP=str(job), TMP=str(job), TMPDIR=str(job),
                PIP_CACHE_DIR=str(job / "pip"), PYTHONDONTWRITEBYTECODE="1")


@contextmanager
def command(*, needs_scratch=True):
    """For single-use CLI and Setup processes, including their child processes."""
    if not needs_scratch:
        _plain(root() / "Temp")  # Discovery still rejects unsafe host settings.
        yield None
        return
    with scratch() as job:
        values = environment(job)
        previous = {key: os.environ.get(key) for key in values}
        previous_temp, previous_bytecode = tempfile.tempdir, sys.dont_write_bytecode
        try:
            os.environ.update(values)
            tempfile.tempdir, sys.dont_write_bytecode = str(job), True
            yield job
        finally:
            tempfile.tempdir, sys.dont_write_bytecode = previous_temp, previous_bytecode
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
