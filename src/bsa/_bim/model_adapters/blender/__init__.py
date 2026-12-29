"""Blender exchange via separate, background, factory-startup processes."""

import os
from functools import partial
from pathlib import Path

from .. import isolated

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
    return isolated.execute(
        job,
        "Blender",
        args,
        extra=dict(
            BLENDER_USER_RESOURCES=str(job / "user"),
            BLENDER_USER_CONFIG=str(job / "config"),
            BLENDER_USER_SCRIPTS=str(job / "scripts"),
            BLENDER_USER_EXTENSIONS=str(job / "extensions"),
        ),
    )


def write(model, target, *, host):
    isolated.write(model, target, filename="model.blend", launch=partial(_launch, host))


def read(source, *, frame, host):
    return isolated.read(
        source,
        frame=frame,
        filename="model.blend",
        launch=partial(_launch, host),
        limitations=(
            "Only tagged BSA objects in the saved scene are read. Generic meshes and external libraries do not establish engineering identity.",
            "Straight envelopes and vertical space profiles are exchange geometry. Flexible paths, fittings, accessories and equipment have no inferred manufacturer bodies.",
        ),
    )
