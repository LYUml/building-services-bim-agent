"""Acquire only the release's pinned archives. Never follow a URL supplied by a model."""

import json
import shutil
import stat
import zipfile
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from pathlib import PurePosixPath
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from ..source_refs import file_hash

HOSTS = {"pypi.org", "files.pythonhosted.org", "www.python.org", "codeload.github.com"}


def _trusted(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in HOSTS:
        raise ValueError("Unexpected MOOSAS download host")
    return url


def _open(url):
    req = Request(_trusted(url), headers={"User-Agent": "BSA-Moosas-Setup/1"})
    response = urlopen(req, timeout=180)
    try:
        _trusted(response.geturl())
    except ValueError:
        response.close()
        raise
    return response


def _distribution(name, digest):
    project, version = name.split("-")[:2]
    version = version.removesuffix(".tar.gz")
    with _open(f"https://pypi.org/pypi/{project}/{version}/json") as response:
        files = json.load(response)["urls"]
    for row in files:
        if row["filename"] == name and row["digests"]["sha256"] == digest:
            return row["url"]
    raise ValueError("Pinned package unavailable on PyPI: " + name)


def _acquire(item, folder, offline):
    name, digest, url = item
    target = folder / name
    if offline:
        shutil.copyfile(offline / name, target)
        if file_hash(target) != digest:
            raise ValueError("Release SHA-256 mismatch for " + name)
        return
    # Some servers close a long response without signalling an incomplete
    # read to copyfileobj. Retrying a fresh fetch never changes the pin.
    for attempt in range(3):
        try:
            with _open(url or _distribution(name, digest)) as response, target.open("wb") as stream:
                shutil.copyfileobj(response, stream)
            if file_hash(target) == digest:
                return
            if attempt == 2:
                raise ValueError(f"Release SHA-256 mismatch for {name} ({target.stat().st_size} bytes)")
        except (OSError, HTTPException) as exc:
            if attempt == 2:
                raise ValueError("Cannot download pinned MOOSAS input: " + name) from exc


def collect(pin, folder, offline=None):
    folder.mkdir()
    items = [(k + ".zip", v["sha256"], v["url"]) for k, v in pin["archives"].items()]
    items.extend((k, v, None) for k, v in pin["distributions"].items())
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda item: _acquire(item, folder, offline), items))


def _extract(archive, dest, prefix):
    with zipfile.ZipFile(archive) as z:
        for entry in z.infolist():
            name = entry.filename
            if entry.is_dir():
                continue
            if (
                not name.startswith(prefix)
                or "\\" in name
                or ":" in name
                or name.removeprefix(prefix).startswith("/")
                or ".." in PurePosixPath(name).parts
                or stat.S_ISLNK(entry.external_attr >> 16)
            ):
                raise ValueError("Unexpected archive path")
            target = dest / name.removeprefix(prefix)
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as source, target.open("xb") as stream:
                shutil.copyfileobj(source, stream)


def unpack(pin, folder, job, root):
    for key, repo in (("addon", "MOOSAS-Sketchup"), ("core", "MOOSAS")):
        revision = pin["archives"][key]["url"].rsplit("/", 1)[1]
        _extract(folder / (key + ".zip"), job / key, repo + "-" + revision + "/")
    _extract(folder / "py312.zip", root / "python", "")
    for key, source, dest in (("core", "MoosasPy", "MoosasPy"), ("addon", "skp/scripts", "skp/scripts")):
        shutil.copytree(job / key / source, root / dest)
        shutil.copyfile(job / key / "LICENSE", root / ("LICENSE-" + key))
    for name, digest in pin["bundled"].items():
        source = job / "addon/setup" / name
        if file_hash(source) != digest:
            raise ValueError("Bundled dependency changed: " + name)
        shutil.copyfile(source, folder / name)
