"""Blender exchange via separate, background, factory-startup processes."""

import os
from dataclasses import replace
from functools import partial
from pathlib import Path

from ...readback.codec import dump_json
from ...readback.glazing import locate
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


def _launch(host, job, action, *, frame=None, panes=None):
    if panes:
        dump_json(job / "glazing.json", panes)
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
    result = isolated.execute(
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
    if action in ("read", "read-map") and "net_faces" in result:
        from .survey import bind

        return bind(result, frame)
    return result


def write(model, target, *, host):
    # The Blender Python installation need not contain Shapely.
    plain = replace(model, glazing=()) if model.glazing else model
    isolated.write(plain, target, filename="model.blend", launch=partial(_launch, host, panes=locate(model)))


def read(source, *, frame, host):
    obs = isolated.read(
        source,
        frame=frame,
        filename="model.blend",
        launch=partial(_launch, host, frame=frame),
        limitations=(
            "Only tagged BSA objects in the saved scene are read. Generic meshes and external libraries do not establish engineering identity.",
            "Straight envelopes and vertical space profiles are exchange geometry. Flexible paths, fittings, accessories and equipment have no inferred manufacturer bodies.",
        ),
    )
    if obs.evidence.get("profile") == "A-ROOM":
        return replace(
            obs,
            limitations=(
                "Only closed A-ROOM meshes and optional A-GLAZ quadrilaterals are measured. Other objects and services are excluded.",
                "Survey geometry provides no wall construction, frame properties or exposure.",
            ),
        )
    if obs.model.glazing:
        return replace(
            obs,
            limitations=(
                *obs.limitations,
                "The glass mesh establishes net area only. Check frame, operation and materials independently.",
            ),
        )
    return obs
