"""Issue an editable floor sheet bound to the verified native readback."""
from pathlib import Path

from . import drawing_document, workspace
from .floor_network_check import verified_floor
from .floor_network_drawing import duct_marks as duct_marks, recipe, reconcile, size_text as size_text
from .floor_sources import check_inputs, write
from .source_refs import file_hash as digest


def run(inventory, reopened, brief, model, out, *, autocad=None):
    out = Path(out).resolve()
    if not workspace.intake_output(out):
        raise ValueError("Expected a new project drawing output")
    native, verified, source_hash, inputs = verified_floor(inventory, reopened, brief, model)
    spec = recipe(native, verified)
    out.mkdir(parents=True, exist_ok=False)
    project = out / "drawing.json"
    write(project, spec)
    drawing = drawing_document.run(project, out / "sheet", autocad=autocad)
    result = dict(model=verified, drawing=drawing, source_readback_sha256=source_hash)
    if autocad:
        result["native_sheet_correspondence"] = reconcile(native, verified, spec, out / "sheet/reopened/source-export.dxf")
    if digest(reopened) != source_hash:
        raise ValueError("Native readback changed during floor sheet generation")
    check_inputs(inputs)
    write(out / "floor-sheet.json", result)
    return result
