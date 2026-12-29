"""A fixed Linux command line for a newly generated model in a host job."""

import os
import subprocess
import sys
from pathlib import Path

from . import release


def linux_path(p):
    path = p.resolve()
    if os.name == "nt":
        if len(path.drive) != 2 or not path.drive[0].isalpha() or not path.is_absolute():
            raise ValueError(release.HINT)
        value = "/mnt/" + path.drive[0].lower() + "/" + path.relative_to(path.anchor).as_posix()
    elif sys.platform == "linux":
        value = path.as_posix()
    else:
        raise ValueError(release.HINT)
    if any(c in value for c in ":;\r\n"):
        raise ValueError("Unsupported Linux working directory")
    return value


def _invoke(job, root, args, timeout):
    cwd, base = linux_path(job), linux_path(root)
    prefix = []
    if os.name == "nt":
        wsl = Path(os.environ["SystemRoot"]) / "System32/wsl.exe"
        if not wsl.is_file():
            raise ValueError(release.HINT)
        prefix = [str(wsl), "-d", "Ubuntu-24.04", "--cd", cwd, "--exec"]
    cmd = [
        *prefix,
        "/usr/bin/env",
        "-i",
        "PATH=/usr/bin:/bin",
        "LANG=C.UTF-8",
        "HOME=" + cwd,
        "TMPDIR=" + cwd,
        "LD_LIBRARY_PATH=" + base,
        "OMP_NUM_THREADS=1",
        base + "/energyplus",
        *args,
    ]
    return subprocess.run(
        cmd,
        cwd=job,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        timeout=timeout,
    )


def probe(job, root):
    release.verify(root)
    p = _invoke(job, root, ["--version"], 60)
    if p.returncode != 0 or p.stdout.decode("utf8", errors="replace").strip() != release.VERSION:
        raise ValueError("Unexpected EnergyPlus host response. " + release.HINT)
    return release.VERSION


def run(folder):
    root = release.directory()
    probe(folder, root)
    out = folder / "solver"
    out.mkdir()
    p = _invoke(folder, root, ["-w", "climate.epw", "-d", "solver", "products/annual.idf"], 300)
    with (out / "engine.log").open("xb") as log:
        log.write(p.stdout)
    release.verify(root)
    return p.returncode
