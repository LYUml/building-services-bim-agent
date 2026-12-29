"""One disposable working directory per external model operation."""

import os
import shutil
import subprocess

from .. import work_area
from ..readback import from_document, to_document
from ..readback.codec import dump_json, load_json
from ..readback.primitives import ensure_writable
from ..source_refs import file_hash
from .base import Observation


def execute(job, application, args, *, extra=None, timeout=180):
    keep = {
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
    env = {key: value for key, value in os.environ.items() if key.upper() in keep}
    env.update(work_area.environment(job))
    env.update(extra or {})
    with (job / "worker.log").open("w+b") as log:
        try:
            process = subprocess.run(
                args,
                cwd=job,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as error:
            limit = "three minutes" if timeout == 180 else f"{timeout} seconds"
            raise ValueError(f"The isolated {application} job exceeded {limit}") from error
        if process.returncode or not (job / "result.json").is_file():
            log.seek(max(0, log.tell() - 1400))
            detail = log.read().decode("utf8", errors="replace")
            raise ValueError(f"{application} exchange failed ({process.returncode}): {detail}")
    return load_json(job / "result.json")


def write(model, target, *, filename, launch):
    if target.exists():
        raise ValueError("Use a new model path")
    ensure_writable(model)
    with work_area.scratch() as job:
        dump_json(job / "input.json", to_document(model))
        launch(job, "write")
        with (job / filename).open("rb") as source, target.open("xb") as dest:
            shutil.copyfileobj(source, dest)


def read(source, *, frame, filename, launch, limitations):
    with work_area.scratch() as job:
        staged = job / filename
        before = file_hash(source)
        shutil.copyfile(source, staged)
        if file_hash(staged) != before:
            raise ValueError("Source changed during model staging")
        result = launch(job, "read")
        if file_hash(staged) != before:
            raise ValueError("Inspection modified the staged model")
    model = from_document(result["model"])
    if model.frame != frame:
        raise ValueError("Selected frame differs from saved model")
    return Observation(model, dict(result["evidence"], source_sha256=before), result["native"], limitations)
