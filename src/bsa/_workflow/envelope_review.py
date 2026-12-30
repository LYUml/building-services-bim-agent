"""Build one editable OSM and replay the import in scratch without running a simulation."""

import shutil
from pathlib import Path

from . import work_area
from .exchange_files import artifact, record, write_or_check
from .exchange_session import directory
from .model_adapters import Host, osm, read_model
from .model_adapters.gbxml.profile import ENVELOPE
from .model_adapters.osm.comparison import check
from .osm_records import normalized
from .readback import to_document
from .sheet_templates.schedule_csv import csv_table
from .source_refs import file_hash


def _transfer(path, source, root, verify):
    """Check both a newly imported model and the actual delivered file."""
    saved = root / "model.osm"
    with work_area.scratch() as job:
        fresh = job / "model.osm"
        translator = osm.translate(path, fresh, source=source)
        inspection = osm.read(fresh, frame=source.model.frame, host=Host())
        calculated = check(source, inspection)
        expected = normalized(fresh.read_text(encoding="utf8"))
        if not verify:
            root.mkdir(parents=True, exist_ok=False)
            with fresh.open("rb") as f, saved.open("xb") as out:
                shutil.copyfileobj(f, out)
        if artifact(root, "model.osm") != saved:
            raise ValueError("Redirected OpenStudio model")
    reopened = read_model("openstudio", saved, frame=source.model.frame)
    verified = check(source, reopened)
    if calculated != verified or inspection.native != reopened.native:
        raise ValueError("Saved OSM differs from a clean OpenStudio import")
    # Include all SDK fields, including any unrequested objects outside the neutral geometry.
    if normalized(saved.read_text(encoding="utf8")) != expected:
        raise ValueError("The OSM records differ from a fresh translation")
    return reopened, translator, verified


def _execute(xml, folder, frame, verify):
    path = Path(xml).resolve()
    root = directory(folder, verify)
    source = read_model("gbxml", path, frame=frame)
    if source.evidence["exchange_profile"] != ENVELOPE:
        raise ValueError("Select a 7.03 study generated with declared gbXML target options")
    observed, translator, result = _transfer(path, source, root, verify)
    digest = observed.evidence["source_sha256"]
    files = {"model.osm": digest}
    for key, data in [
        (
            "source.json",
            dict(
                model=to_document(source.model),
                native=source.native,
                evidence=source.evidence,
                limitations=source.limitations,
            ),
        ),
        ("reopened.json", to_document(observed.model)),
        (
            "quality.json",
            dict(native=observed.native, evidence=observed.evidence, limitations=observed.limitations),
        ),
        ("comparison.json", result),
    ]:
        files[key] = record(root, key, data, verify)
    for group in ("faces", "windows", "layers"):
        rows = result[group]
        key = group + ".csv"
        files[key] = write_or_check(
            root, key, csv_table(list(rows[0]), rows), verify, label="OpenStudio schedule"
        )
    if digest != file_hash(root / "model.osm") or source.evidence["source_sha256"] != file_hash(path):
        raise ValueError("Changed gbXML or OpenStudio file during checks")
    summary = dict(
        schema="bsa.envelope-review/1",
        frame=frame,
        source_sha256=source.evidence["source_sha256"],
        model="model.osm",
        translator=translator,
        quantities=result["quantities"],
        limitations=source.limitations + observed.limitations,
        simulation_executed=False,
        design_accepted=False,
    )
    record(root, "envelope.json", dict(summary, files=files), verify)
    return dict(summary, replayed=verify, artifacts=sorted([*files, "envelope.json"]))


def run(source, out, *, frame):
    return _execute(source, out, frame, False)


def verify(source, run_dir, *, frame):
    return _execute(source, run_dir, frame, True)
