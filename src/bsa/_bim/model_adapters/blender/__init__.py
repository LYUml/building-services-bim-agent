"""Blender exchange via separate, background, factory-startup processes."""

import os
import shutil
import subprocess
from pathlib import Path

from ... import work_area
from ...readback import from_document, to_document
from ...readback.codec import dump_json, load_json
from ...readback.primitives import ensure_writable
from ...source_refs import file_hash
from ..base import Observation

PRECISION = dict(origin_m=1e-5, axis_m=1e-5, loops_m=1e-5, normal=2e-6, width_axis=2e-6, height_m=1e-5)


def executable(host):
    value = host.blender or os.environ.get("BSA_BLENDER")
    if not value and os.name == "nt":
        value = (
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "Blender Foundation"
            / "Blender 5.2"
            / "blender.exe"
        )
    if not value or not Path(value).is_absolute() or not Path(value).is_file():
        raise ValueError("Set BSA_BLENDER to a trusted absolute Blender executable. Blender 5.2 is tested.")
    path = Path(value).resolve()
    if path.name.lower() not in ("blender.exe", "blender"):
        raise ValueError("Use the installed Blender executable")
    return path


def _launch(host, job, action):
    worker = Path(__file__).with_name("worker.py")
    args = [
        str(executable(host)),
        "--background",
        "--factory-startup",
        "--disable-autoexec",
        "--offline-mode",
        "--python-exit-code",
        "73",
        "--python",
        str(worker),
        "--",
        action,
    ]
    env = {
        key: os.environ[key]
        for key in os.environ
        if key.upper()
        in {
            "PATH",
            "SYSTEMROOT",
            "WINDIR",
            "USERPROFILE",
            "APPDATA",
            "LOCALAPPDATA",
            "HOME",
            "SYSTEMDRIVE",
            "PROGRAMFILES",
            "PROGRAMDATA",
            "LANG",
            "LC_ALL",
            "NUMBER_OF_PROCESSORS",
            "COMSPEC",
        }
    }
    env.update(work_area.environment(job))
    env.update(
        BLENDER_USER_RESOURCES=str(job / "user"),
        BLENDER_USER_CONFIG=str(job / "config"),
        BLENDER_USER_SCRIPTS=str(job / "scripts"),
        BLENDER_USER_EXTENSIONS=str(job / "extensions"),
    )
    with (job / "worker.log").open("w+b") as log:
        try:
            process = subprocess.run(
                args,
                cwd=job,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=180,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as error:
            raise ValueError("The isolated Blender job exceeded three minutes") from error
        if process.returncode or not (job / "result.json").is_file():
            log.seek(max(0, log.tell() - 1400))
            raise ValueError("Blender exchange failed: " + log.read().decode("utf8", errors="replace"))
    return load_json(job / "result.json")


def write(model, target, *, host):
    if target.exists():
        raise ValueError("Use a new Blender model path")
    ensure_writable(model)
    with work_area.scratch() as job:
        dump_json(job / "input.json", to_document(model))
        _launch(host, job, "write")
        with (job / "model.blend").open("rb") as source, target.open("xb") as dest:
            shutil.copyfileobj(source, dest)


def read(source, *, frame, host):
    with work_area.scratch() as job:
        staged = job / "model.blend"
        shutil.copyfile(source, staged)
        before = file_hash(source)
        if file_hash(staged) != before:
            raise ValueError("Blender source changed during staging")
        result = _launch(host, job, "read")
        if file_hash(staged) != before:
            raise ValueError("Blender inspection modified the staged model")
    model = from_document(result["model"])
    if model.frame != frame:
        raise ValueError("Selected frame differs from Blender scene")
    return Observation(
        model,
        dict(result["evidence"], source_sha256=before),
        result["native"],
        (
            "Only tagged BSA objects in the saved scene are read. Generic meshes and external libraries do not establish engineering identity.",
            "Straight envelopes and vertical space profiles are exchange geometry. Flexible paths, fittings, accessories and equipment have no inferred manufacturer bodies.",
        ),
    )
