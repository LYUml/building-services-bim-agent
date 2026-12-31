"""Read a service inventory and its derived records from a single host observation."""

from hashlib import sha256
from pathlib import Path

from bsa.project_inputs import parse_json


def read(path, expected):
    """Hash and decode the same byte sequence before using any observed values."""
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Native capture changed at " + Path(path).name)
    value = parse_json(raw.decode("utf-8-sig"), duplicate_prefix="Duplicate contract key: ")
    if not isinstance(value, dict):
        raise ValueError("Expected a native record at " + Path(path).name)
    return value


def observe(reader, model, directory, *host):
    """Keep the platform reader and edit procedure outside the observation contract."""
    directory.mkdir()
    meta = reader(model, directory, *host)
    return meta, read(directory / "services.json", meta["capture_sha256"])


REPORTS = {
    "paths": "physical-paths.json",
    "interference": "service-intersections.json",
    "warning": "warnings.json",
    "airflow_cells": "airflow-cells.json",
    "unmarked_fittings": "unmarked-fittings.json",
}


def count(record, name, expected=None):
    value = record.get(name)
    if type(value) is not int or value < 0 or expected is not None and value != expected:
        raise ValueError("Unverified native review field " + name)
    return value


def reports(directory, meta, *, files=None):
    """Read the path graph and check all companion records against its capture."""
    for name in ("revit_exit_code", "straight_overlaps", "skipped_runs"):
        count(meta, name, 0)
    pairs = count(meta, "physical_pairs")
    count(meta, "ports", 2 * pairs)
    root = directory.resolve()
    evidence = []
    for role, filename in REPORTS.items():
        name = meta.get(role + "_file")
        expected = meta.get(role + "_sha256")
        target = directory / filename
        if (
            role not in ("paths", "interference")
            and role + "_file" not in meta
            and role + "_sha256" not in meta
            and not target.exists()
        ):
            continue
        if (
            name != filename
            or not target.resolve().is_relative_to(root)
            or not target.is_file()
        ):
            raise ValueError("Missing or external native report " + filename)
        report = read(target, expected)
        if not meta.get("capture_sha256") or report.get("capture_sha256") != meta["capture_sha256"]:
            raise ValueError("Native report refers to another capture at " + filename)
        if role == "paths":
            graph = report
            count(graph, "reciprocal_pairs", pairs)
        elif role == "interference":
            if report.get("overlaps") != [] or report.get("skipped") != []:
                raise ValueError("Unresolved native runs. Review service-intersections.json")
            count(report, "checked", count(meta, "straight_runs_checked"))
        evidence.append((target, expected))
    if files is not None:
        files.extend(evidence)
    return graph
