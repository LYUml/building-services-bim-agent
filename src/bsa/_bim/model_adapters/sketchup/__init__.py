"""SketchUp model exchange through the installed standalone C API. No desktop extension loading."""

import sys
from dataclasses import replace
from functools import partial

from ...readback.codec import dump_json
from .. import isolated
from .host import library, verified

__all__ = ["PRECISION", "library", "read", "write"]

PRECISION = dict(
    origin_m=1e-7, axis_m=1e-7, loops_m=1e-7, height_m=1e-7, normal=2e-6, width_axis=2e-6, size_m=1e-7
)


def _launch(job, action, *, frame=None):
    path, hashes = verified()
    if action in ("read", "read-map"):
        dump_json(job / "selection.json", dict(frame=frame))
    return isolated.execute(
        job,
        "SketchUp",
        [
            sys.executable,
            "-I",
            "-B",
            "-X",
            "utf8",
            "-m",
            "bsa.model_adapters.sketchup.worker",
            action,
            str(path),
            *hashes,
        ],
    )


def write(model, target, *, host):
    isolated.write(model, target, filename="model.skp", launch=_launch)


def read(source, *, frame, host):
    obs = isolated.read(
        source,
        frame=frame,
        filename="model.skp",
        launch=partial(_launch, frame=frame),
        limitations=(
            "Only BSA groups or explicit A-ROOM groups establish engineering identity. Other context is excluded.",
            "Measured room faces, port profiles and supported straight runs do not establish equipment, fitting or flexible duct bodies.",
        ),
    )
    if obs.evidence.get("native_instance_paths_checked"):
        return replace(
            obs,
            limitations=(
                "Only explicit A-ROOM and A-GLAZ occurrences supply independent geometry. Untagged context and display visibility do not define engineering scope.",
                "Rigid paths and measured faces do not establish frame area, operability or performance ratings.",
                *obs.limitations[1:],
            ),
        )
    if obs.model.glazing:
        return replace(
            obs,
            limitations=(
                "BSA roots or explicit A-ROOM and A-GLAZ groups identify the measured geometry. Other context is excluded.",
                "Net glass faces do not establish operability, frame area or thermal properties.",
                *obs.limitations[1:],
            ),
        )
    return obs
