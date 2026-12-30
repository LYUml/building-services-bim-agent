"""Write only to a fresh file. Inspect geometry and display data after reopening it."""

import shutil

from .... import work_area
from ....readback import from_document, result_grid, to_document
from ....readback.codec import dump_json
from ....readback.comparison import compare
from ....source_refs import file_hash
from ... import result_layout as layout
from .. import PRECISION, _launch

ATTRIBUTES = b"BSA.Analysis"


def write(model, grid, target, *, host=None):
    if target.exists():
        raise ValueError("Use a new map path")
    result_grid.inspect(model, grid)
    with work_area.scratch() as job:
        dump_json(job / "input.json", to_document(model))
        dump_json(job / "grid.json", grid)
        _launch(job, "write-map")
        with (job / "model.skp").open("rb") as source, target.open("xb") as dest:
            shutil.copyfileobj(source, dest)


def reopen(model, grid, source, *, host=None):
    before = file_hash(source)
    with work_area.scratch() as job:
        path = job / "model.skp"
        shutil.copyfile(source, path)
        if file_hash(path) != before:
            raise ValueError("Staged map differs from its source")
        result = _launch(job, "read-map", frame=model.frame)
        if file_hash(path) != before or file_hash(source) != before:
            raise ValueError("Analysis map changed during inspection")
    observed = from_document(result["model"])
    check = compare(model, observed, precision=PRECISION)
    if check["status"] != "preserved":
        raise ValueError("Result map differs from the original room and net glass")
    mapped = result["map"]
    saved = mapped["grid"]
    geometry = result_grid.compare(observed, grid, saved)
    layout.check(layout.plan(model, grid["field"]), mapped["plan"])
    ids = mapped["persistent_ids"]
    if len(set(ids.values())) != geometry["cells"] or any(not i for i in ids.values()):
        raise ValueError("Expected a unique native group for each result face")
    return dict(
        grid=saved,
        ids=ids,
        evidence=dict(
            model_sha256=before,
            host=result["evidence"],
            geometry=geometry,
            room=check,
            projected_glazing=len(mapped["plan"]["panes"]),
            camera=mapped["plan"]["camera"],
            labels=len(mapped["plan"]["labels"]),
            legend_patches=len(grid["field"]["legend"]),
        ),
    )
