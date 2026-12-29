"""Explicit host setup. No paths or downloads are selected by a study."""

import os
import shutil
import tarfile
from pathlib import Path
from urllib.request import Request, urlopen

from .. import work_area
from ..source_refs import file_hash
from . import host, release


def _download(job):
    archive = job / release.ARCHIVE
    with urlopen(Request(release.URL, headers={"User-Agent": "BSA-EnergyPlus/1"}), timeout=120) as response:
        if not response.url.startswith("https://"):
            raise ValueError("Expected HTTPS for the EnergyPlus package")
        with archive.open("xb") as out:
            while chunk := response.read(1024 * 1024):
                out.write(chunk)
                if out.tell() > release.SIZE:
                    raise ValueError("Oversized EnergyPlus archive")
    return archive


def _extract(archive, root):
    if (
        not archive.is_file()
        or archive.stat().st_size != release.SIZE
        or file_hash(archive) != release.SHA256
    ):
        raise ValueError("Expected the official " + release.ARCHIVE + " archive and checksum")
    root.mkdir()
    expected = {release.BASENAME + "/" + name: name for name in release.FILES}
    with tarfile.open(archive, mode="r|gz") as tar:
        for item in tar:
            if item.name in expected:
                if not item.isfile():
                    raise ValueError("Non-file EnergyPlus archive member")
                with tar.extractfile(item) as src, (root / expected[item.name]).open("xb") as dst:
                    shutil.copyfileobj(src, dst)
    for alias, name in release.ALIASES.items():
        with (root / name).open("rb") as src, (root / alias).open("xb") as dst:
            shutil.copyfileobj(src, dst)
    if os.name != "nt":
        (root / "energyplus").chmod(0o755)
    release.verify(root)


def install(*, archive=None):
    dest = release.directory()
    with work_area.scratch() as job:
        if not dest.exists():
            src = Path(archive).resolve() if archive is not None else _download(job)
            root = job / "distribution"
            _extract(src, root)
            host.probe(job, root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest != release.directory() or dest.exists():
                raise ValueError("Installation destination changed")
            root.rename(dest)
        host.probe(job, dest)
    return dict(ready=True, build=release.BUILD, archive_sha256=release.SHA256)
