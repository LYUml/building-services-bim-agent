"""Retire only unconsumed EnergyPlus side files of an owned, successful run."""

import hashlib
import os
from pathlib import Path
import stat
import subprocess
import warnings

from .work_area import _link, _plain


def compact_simulations(paths):
    """Compress only producer-owned simulation files. Preserve names and bytes."""
    if os.name != "nt" or os.environ.get("BSA_KEEP_ENERGY_RAW") == "1":
        return
    try:
        executable = Path(os.environ["SystemRoot"]) / "System32" / "compact.exe"
        targets = []
        for path in paths:
            if path.name not in ("eplusout.sql", "climate.epw"):
                continue
            _plain(path)
            info = path.lstat()
            if (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                    and info.st_size >= 1024 ** 2
                    and not info.st_file_attributes & (
                        stat.FILE_ATTRIBUTE_COMPRESSED | stat.FILE_ATTRIBUTE_ENCRYPTED
                    )):
                targets.append(str(path))
        for start in range(0, len(targets), 16):
            subprocess.run(
                [str(executable), "/C", "/Q", *targets[start:start + 16]],
                check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=90,
            )
    except (KeyError, OSError, ValueError, subprocess.SubprocessError) as exc:
        warnings.warn(f"Could not compress simulation files: {exc}", RuntimeWarning)


def finish(folder, completion):
    """Producer-only hook. Never invoked on imported folders or by verification."""
    if os.environ.get("BSA_KEEP_ENERGY_RAW") == "1":
        return
    folder = Path(folder).absolute()
    recorded = completion.get("artifacts", {})
    if completion.get("completion_verified") is not True or not recorded.get("eplusout.sql"):
        return
    try:
        _plain(folder)
        db = folder / "eplusout.sql"
        if not db.is_file() or _link(db) or db.stat().st_nlink != 1:
            return
        with db.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != recorded[db.name]:
                return
        for name in ("eplusout.eso", "eplusout.mtr", "eplusout.bnd", "eplusout.mdd",
                     "eplusout.mtd", "eplusout.rdd", "eplusout.shd"):
            item = folder / name
            if name not in recorded and item.is_file() and not _link(item) and item.stat().st_nlink == 1:
                item.unlink()
        weather = folder / "climate.epw"
        compact_simulations([db, weather] if weather.is_file() else [db])
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        warnings.warn(f"EnergyPlus housekeeping incomplete in {folder}: {exc}", RuntimeWarning)
