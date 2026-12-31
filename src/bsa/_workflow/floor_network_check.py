"""Verify a saved native floor, including its capture receipt when supplied."""
from pathlib import Path

from .floor_network_audit import compare, connected as connected, require
from .floor_sources import read_bound
from .source_refs import file_hash as digest


def verified_floor(inventory, reopened, brief, model):
    """Return the exact native record used by the comparison and bound to the drawing."""
    saved, source_hash = read_bound(reopened)
    model = Path(model).resolve()
    inputs = {}
    if saved.get("schema") == "bsa.air-design-observation/1":
        from .model_adapters.revit_receipts import read_case
        folder = Path(reopened).resolve().parent
        capture = folder / "capture.json"
        observation, receipt = read_case(folder)
        observed_receipt, inputs[capture] = read_bound(capture)
        require(observed_receipt == receipt and saved == observation and source_hash == receipt["observed_sha256"],
                "Expected the native design observation in its case directory")
        inputs[folder / receipt["link"]] = receipt["link_sha256"]
        saved_path = folder / receipt["model"]
    else:
        saved_path = Path(saved["document"])
    require(saved_path.resolve() == model and digest(model) == saved["model_sha256"],
            "Readback does not match the selected saved RVT")
    inputs[model] = saved["model_sha256"]
    inventory, brief = Path(inventory), Path(brief)
    source, inputs[inventory] = read_bound(inventory)
    work, inputs[brief] = read_bound(brief)
    return saved, compare(source, saved, work), source_hash, inputs


def check(inventory, reopened, brief, model):
    return verified_floor(inventory, reopened, brief, model)[1]
