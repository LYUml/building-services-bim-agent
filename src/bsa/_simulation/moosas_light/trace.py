"""Run fixed Radiance commands against a freshly generated, inspected private scene."""

import os
import subprocess

from .. import moosas_runtime, work_area
from ..daylight_analysis import grid
from ..moosas_runtime.host import verify
from ..source_refs import file_hash
from . import profiles


def _execute(folder, binary, args, *, stdin=b"", timeout=1800):
    root = binary.parent
    env = {k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE"}}
    env.update(work_area.environment(folder))
    env.update(PATH=str(root), RAYPATH=str(root.parent / "lib"))
    try:
        task = subprocess.run(
            [str(binary), *args],
            cwd=folder,
            env=env,
            input=stdin,
            capture_output=True,
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"Daylight calculation timed out in {binary.name}") from error
    diagnostic = task.stderr.decode("utf8", errors="replace").strip()
    if task.returncode or not task.stdout or diagnostic:
        raise ValueError(f"Unresolved {binary.name} diagnostic ({task.returncode}): {diagnostic[-1200:]}")
    return task.stdout


def _identity(path):
    files = ("bin/rtrace.exe", "bin/oconv.exe", "bin/gensky.exe", "lib/skybright.cal")
    return {name: file_hash(path / name) for name in files}


def calculate(folder, scene, sensors, profile):
    """Run each pass in a separate process with no ambient cache shared between passes."""
    home = moosas_runtime.locate().parents[1]
    verify(home)
    host = home / "MoosasPy/libs/radiance/windows-x86_64"
    hashes = _identity(host)
    folder.mkdir()
    (folder / "model.rad").write_bytes(scene)
    octree = _execute(folder, host / "bin/oconv.exe", ["model.rad"], timeout=90)
    (folder / "model.oct").write_bytes(octree)
    outputs, passes = {}, {}
    for key, points in sensors.items():
        order = tuple(reversed(points)) if key == "refined_reverse" else points
        args = profiles.arguments(profile, checked=key != "coarse")
        rays = grid.rays(order)
        rgb = _execute(folder, host / "bin/rtrace.exe", [*args, "model.oct"], stdin=rays)
        outputs[key + ".input"] = rays
        outputs[key + ".rgb"] = rgb
        passes[key] = dict(arguments=args, count=len(order), reverse_order=key == "refined_reverse")
    if _identity(host) != hashes or (folder / "model.rad").read_bytes() != scene:
        raise ValueError("Daylight runtime or optical input changed during calculation")
    return outputs, dict(engine_sha256=hashes, passes=passes)
