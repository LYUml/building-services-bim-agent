"""Reopen evidence shared by the Revit reader and the detailed air design review."""

from pathlib import Path

from ..readback.codec import load_json
from ..source_refs import file_hash


def read_case(root):
    root = Path(root).resolve()
    receipt = load_json(_file(root, "capture.json"))
    observed = _file(root, "reopened.json")
    if (
        receipt.get("schema") != "bsa.air-design-capture/1"
        or receipt.get("saved_closed_reopened") is not True
        or type(receipt.get("revit_exit_code")) is not int
        or receipt["revit_exit_code"] != 0
        or file_hash(observed) != receipt["observed_sha256"]
    ):
        raise ValueError("A completed native reopen receipt matching this observation is required")
    for key in ("model", "link"):
        if file_hash(_file(root, receipt[key])) != receipt[key + "_sha256"]:
            raise ValueError("The selected saved " + key + " differs from the native observation")
    data = load_json(observed)
    if (
        file_hash(observed) != receipt["observed_sha256"]
        or data.get("schema") != "bsa.air-design-observation/1"
        or data.get("action") != "inspect"
        or data.get("model_modified") is not False
        or any(data.get(k) != receipt[k] for k in ("model_sha256", "link_sha256", "application"))
    ):
        raise ValueError("Expected an unmodified native inspection of the selected RVT and link")
    return data, receipt


def _file(root, name):
    if not isinstance(name, str) or not name or Path(name).is_absolute() or Path(name).drive:
        raise ValueError("Relative evidence path required")
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Missing or external Revit evidence: " + name)
    return path


def _services(root):
    receipt = _file(root, "reopen.json")
    retained = _file(root, "services.json")
    rvt = _file(root, "submitted.rvt")
    bound = file_hash(receipt)
    record = load_json(receipt)
    meta = record["model"]
    if (
        record["schema"] != "bsa.hvac-reopen/1"
        or type(meta.get("revit_exit_code")) is not int
        or meta["revit_exit_code"] != 0
        or file_hash(retained) != meta["capture_sha256"]
        or file_hash(rvt) != meta["sha256"]
    ):
        raise ValueError("Standalone Revit receipt disagrees with saved RVT or services")
    data = load_json(retained)
    if (
        file_hash(receipt) != bound
        or file_hash(retained) != meta["capture_sha256"]
        or data.get("schema") != "reopened-services/1"
        or meta["revit_build"] != data["revit_build"]
        or meta["elements"] != len(data["elements"])
        or meta["ports"] != sum(len(e["connectors"]) for e in data["elements"])
    ):
        raise ValueError("Revit services metadata differs from the captured inventory")
    return data, dict(
        receipt_sha256=file_hash(receipt),
        model_sha256=meta["sha256"],
        observed_sha256=meta["capture_sha256"],
        application=meta["revit_build"],
    )


def read_receipt(source: Path):
    if not source.is_dir() or (source / "capture.json").is_file() == (source / "reopen.json").is_file():
        raise ValueError("Use a Revit capture folder with one capture.json or reopen.json receipt")
    if (source / "capture.json").is_file():
        receipt = _file(source, "capture.json")
        bound = file_hash(receipt)
        data, meta = read_case(source)
        if bound != file_hash(receipt):
            raise ValueError("Changed Revit capture receipt")
        evidence = {
            key: meta[key] for key in ("model_sha256", "link_sha256", "observed_sha256", "application")
        }
        evidence["receipt_sha256"] = file_hash(receipt)
    else:
        data, evidence = _services(source)
    return data, evidence
