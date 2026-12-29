"""Explicit host installation. Build and probe privately before publishing a new folder."""

import json
import os
import struct
import subprocess
import sys
from pathlib import Path

from .. import work_area
from . import host, sources

PROBE = """
import json,sys
from importlib import import_module
import MoosasPy
from MoosasPy.model.io import load_model
from MoosasPy.model.io.gbxml import convert_gbxml_to_rdf
from MoosasPy.simulation.radiation import RadianceRunner
from MoosasPy.simulation.airflow.runner import AirflowRunner
from MoosasPy.simulation.energy import EnergyRunner
modules=("transform_job","render_space_svg","idf_export","space_settings","airflow_job","surface_analysis_job","import_station","workspace")
for name in modules: import_module("skp.scripts."+name)
print(json.dumps(dict(python=sys.version.split()[0],moosas=MoosasPy.__version__,scripts=modules)))
"""


def _run(job, cmd):
    keep = {
        "SYSTEMROOT",
        "SYSTEMDRIVE",
        "WINDIR",
        "PATH",
        "PROGRAMDATA",
        "PROGRAMFILES",
        "COMSPEC",
        "PROCESSOR_ARCHITECTURE",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "NUMBER_OF_PROCESSORS",
        "HTTPS_PROXY",
        "NO_PROXY",
    }
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    env.update(work_area.environment(job))
    env.update(PIP_CONFIG_FILE=os.devnull, MPLCONFIGDIR=str(job / "plot"), PIP_NO_INPUT="1")
    try:
        result = subprocess.run(
            cmd,
            env=env,
            cwd=job,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=900,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError("MOOSAS setup timed out") from exc
    text = result.stdout.decode("utf8", errors="replace")
    if result.returncode:
        raise ValueError("Failed MOOSAS install step: " + text[-1600:])
    return text


def _packages(job, packages, root):
    pip = [
        sys.executable,
        "-I",
        "-B",
        "-m",
        "pip",
        "--isolated",
        "--disable-pip-version-check",
        "--no-cache-dir",
    ]
    common = ["--no-index", "--no-deps", "--find-links", str(packages)]
    archives = sorted(packages.glob("*.tar.gz"))
    builds = job / "built"
    _run(job, [*pip, "wheel", *common, "--wheel-dir", str(builds), *map(str, archives)])
    wheels = sorted(packages.glob("*.whl")) + sorted(builds.glob("*.whl"))
    if len(wheels) != len(host.release()["distributions"]) + len(host.release()["bundled"]):
        raise ValueError("Incomplete MOOSAS dependency set")
    _run(
        job,
        [
            *pip,
            "install",
            *common,
            "--no-compile",
            "--ignore-installed",
            "--only-binary=:all:",
            "--target",
            str(root / "python/Lib/site-packages"),
            *map(str, wheels),
        ],
    )


def install(*, offline=None):
    if os.name != "nt" or sys.version_info[:2] != (3, 12) or struct.calcsize("P") != 8:
        raise ValueError(host.HINT)
    pin = host.release()
    dest = host.directory()
    if dest.exists():
        host.verify(dest)
        return host.status()
    with work_area.scratch() as job:
        root = job / "host"
        packages = job / "packages"
        sources.collect(pin, packages, Path(offline).resolve() if offline else None)
        sources.unpack(pin, packages, job, root)
        (root / "python/python312._pth").write_text(host.SEARCH, encoding="ascii", newline="\n")
        _packages(job, packages, root)
        probe = json.loads(
            _run(job, [str(root / "python/python.exe"), "-I", "-B", "-X", "utf8", "-c", PROBE]).splitlines()[
                -1
            ]
        )
        if (probe["moosas"], probe["python"]) != ("1.3.5", "3.12.10"):
            raise ValueError("Unexpected MOOSAS runtime version")
        receipt = dict(
            schema=pin["schema"], release=host.identity(), inventory=host.inventory(root), probe=probe
        )
        (root / host.RECEIPT).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf8")
        host.verify(root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest != host.directory() or dest.exists():
            raise ValueError("MOOSAS runtime path changed during installation")
        root.rename(dest)
    return host.status()
