"""OpenStudio is an optional, process-isolated reader. No workflow or measure is run."""

import shutil
import sys
from importlib.util import find_spec

from ... import work_area
from ...readback import from_document
from ...readback.codec import dump_json
from ...source_refs import file_hash
from .. import isolated
from ..base import Observation


def _invoke(job, action):
    if find_spec("openstudio") is None:
        raise ImportError("Install the energy extra for the OpenStudio 3.11.0 reader", name="openstudio")
    return isolated.execute(
        job,
        "OpenStudio",
        [sys.executable, "-I", "-B", "-X", "utf8", "-m", "bsa.model_adapters.osm.worker", action],
    )


def _stage(source, job, name):
    staged = job / name
    digest = file_hash(source)
    shutil.copyfile(source, staged)
    if file_hash(staged) != digest:
        raise ValueError("Input changed during OpenStudio staging")
    return staged, digest


def translate(xml, target, *, source):
    """Translate only the previously measured and validated envelope bytes."""
    with work_area.scratch() as job:
        staged, digest = _stage(xml, job, "envelope.xml")
        if source.evidence["source_sha256"] != digest:
            raise ValueError("The gbXML source changed before import")
        dump_json(job / "selection.json", dict(frame=source.model.frame))
        result = _invoke(job, "translate")
        if file_hash(staged) != digest or file_hash(xml) != digest:
            raise ValueError("Changed gbXML source during import")
        with (job / "model.osm").open("rb") as f, target.open("xb") as out:
            shutil.copyfileobj(f, out)
    return result


def read(source, *, frame, host):
    with work_area.scratch() as job:
        staged, digest = _stage(source, job, "model.osm")
        dump_json(job / "selection.json", dict(frame=frame))
        result = _invoke(job, "read")
        if file_hash(staged) != digest:
            raise ValueError("Changed staged OSM while inspecting")
    return Observation(
        from_document(result["model"]),
        dict(result["evidence"], source_sha256=digest),
        result["native"],
        tuple(result["limitations"]),
    )
