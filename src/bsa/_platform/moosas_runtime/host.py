"""Use one versioned runtime below the host work area, outside the selected model."""

import hashlib
import json
import os
import stat
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from pathlib import Path

from .. import work_area
from ..source_refs import file_hash

LOCK = Path(__file__).with_name("release.json")
RECEIPT = "installed.json"
SEARCH = "python312.zip\n.\nLib\nLib/site-packages\n..\n"
HINT = "Run bsa moosas install with 64-bit Windows CPython 3.12 to provision the optional host."


def release():
    return json.loads(LOCK.read_text(encoding="utf8"))


def identity():
    # The same versioned name on LF and CRLF checkouts.
    payload = json.dumps(release(), sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def directory():
    return work_area.runtime("moosas-" + identity()[:12])


def _plain(path):
    info = path.stat(follow_symlinks=False)
    if (
        stat.S_ISLNK(info.st_mode)
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError("Linked files are not permitted in the MOOSAS runtime")
    return info


def inventory(root):
    """Hash relative names and bytes including native engines and packaged resources."""
    digest = hashlib.sha256()
    count = 0

    def walk(folder):
        # Use each DirEntry's no-follow metadata. Traverse in the original
        # depth-first order so existing installations keep the same receipt.
        with os.scandir(folder) as stream:
            entries = sorted(stream, key=lambda p: p.name)
        for item in entries:
            info = _plain(item)
            path = Path(item.path)
            if stat.S_ISDIR(info.st_mode):
                yield from walk(path)
            elif stat.S_ISREG(info.st_mode):
                if path != root / RECEIPT:
                    yield path
            else:
                raise ValueError("Unexpected MOOSAS runtime entry")

    _plain(root)
    paths = walk(root)
    # Read every file every time. Bound queued work and consume in path
    # order, even when the native engines and small resources finish out of order.
    with ThreadPoolExecutor(max_workers=8) as pool:
        while batch := list(islice(paths, 512)):
            for file, checksum in zip(batch, pool.map(file_hash, batch), strict=True):
                name = file.relative_to(root).as_posix()
                digest.update(name.encode("utf8") + b"\x00" + bytes.fromhex(checksum))
                count += 1
    return dict(files=count, sha256=digest.hexdigest())


def locate(host=None):
    """Check presence only. Discovery never invokes an executable."""
    if os.name != "nt":
        raise ValueError(HINT)
    folder = directory()
    for name in (*release()["entrypoints"], RECEIPT):
        path = folder / name
        if not path.is_file():
            raise ValueError(HINT)
    return folder / "python/python.exe"


def verify(folder):
    _plain(folder)
    receipt = folder / RECEIPT
    _plain(receipt)
    data = json.loads(receipt.read_text(encoding="utf8"))
    pin = release()
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("probe"), dict)
        or data.get("schema") != pin["schema"]
        or data.get("release") != identity()
        or data.get("inventory") != inventory(folder)
        or any(file_hash(folder / name) != expected for name, expected in pin["entrypoints"].items())
        or (folder / "python/python312._pth").read_text(encoding="ascii") != SEARCH
    ):
        raise ValueError("MOOSAS runtime differs from its verified installation")
    return data


def status():
    from .. import ubuntu_energyplus

    pin = release()
    report = dict(
        schema=pin["schema"],
        release=identity(),
        revisions={k: pin["archives"][k]["url"].rsplit("/", 1)[1] for k in ("core", "addon")},
        annual_engine=ubuntu_energyplus.status(),
        scope="Offline standalone workers. Desktop extension activation is separate.",
    )
    try:
        folder = locate().parents[1]
        data = verify(folder)
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        return dict(report, ready=False, reason=str(exc))
    return dict(report, ready=True, inventory=data["inventory"], probe=data["probe"])


def command(worker, action):
    """Only trusted package resources may choose the Python entry point."""
    executable = locate()
    verify(executable.parents[1])
    script = Path(worker).resolve()
    if not script.is_relative_to(Path(__file__).resolve().parents[2]) or script.suffix != ".py":
        raise ValueError("Expected an installed MOOSAS worker")
    return [str(executable), "-I", "-B", "-X", "utf8", str(script), action]
