"""Bind a previous issue to the saved native review without starting a host."""

from bsa.module_contract import read_json
from bsa.source_refs import file_hash


def certificate(folder, *, files=None, staged=False):
    """Bind the saved issue to the readonly evidence again at delivery time."""
    review = folder / "NativeReview"
    path = review / "check.json"
    root = folder.resolve()
    if not path.resolve().is_relative_to(root) or not path.is_file():
        raise ValueError("Missing or external native review record")
    receipt_hash = file_hash(path)
    proof = read_json(path)
    meta = proof["native"]
    evidence = [
        (path, receipt_hash),
        (folder / ("host/Unissued.rvt" if staged else "Air.rvt"), meta["sha256"]),
        (folder / "plan.json", proof["source_sha256"]),
        (folder / "reopened.json", proof["author_sha256"]),
        (review / "services.json", meta["capture_sha256"]),
        (review / "physical-paths.json", meta["paths_sha256"]),
        (review / "service-intersections.json", meta["interference_sha256"]),
    ]
    if "warning_sha256" in meta:
        evidence.append((review / "warnings.json", meta["warning_sha256"]))
    if "airflow_cells_sha256" in meta:
        evidence.append((review / "airflow-cells.json", meta["airflow_cells_sha256"]))
    if proof["status"] != "verified" or proof["design_accepted"] is not False:
        raise ValueError("An unverified model cannot be issued")
    for p, expected in evidence:
        if (
            not p.resolve().is_relative_to(root)
            or not p.is_file()
            or file_hash(p) != expected
        ):
            raise ValueError("Missing or changed issue evidence at " + p.name)
    details = read_json(folder / "reopened.json")["placement"]["feedback"]
    if (
        details["status"] not in ("unchanged", "corrected")
        or details["checked_joints"] != meta["physical_pairs"]
        or proof["checked_ports"] != 2 * meta["physical_pairs"]
        or details["attempts"] != int(bool(details["changes"]))
        or (details["status"] == "corrected") != bool(details["changes"])
    ):
        raise ValueError("Unverified host corrections")
    if files is not None:
        for p, expected in evidence:
            if files.setdefault(p, expected) != expected:
                raise ValueError("Conflicting native issue identity at " + p.name)
    return dict(
        review_sha256=receipt_hash,
        **(dict(access_zones=proof["access_zones"]) if "access_zones" in proof else {}),
        **(dict(soffit_edges=proof["soffit_edges"]) if "soffit_edges" in proof else {}),
        **(dict(room_remarks=proof["room_remarks"]) if "room_remarks" in proof else {}),
        **(
            dict(ceiling_reserves=proof["ceiling_reserves"])
            if "ceiling_reserves" in proof
            else {}
        ),
        **(dict(enclosures=proof["enclosures"]) if "enclosures" in proof else {}),
        sha256=meta["sha256"],
        checked_ports=proof["checked_ports"],
        terminal_routes=proof["terminal_routes"],
        flow_cells=proof["flow_cells"],
        condensate_routes=proof["condensate_routes"],
        corrections=len(details["changes"]),
        attempts=details["attempts"],
    )


def bind_previous(folder, issue, *, files=None):
    """Legacy issues predate native review. Do not let a newer issue lose its record."""
    if "native_review" in issue or (folder / "NativeReview").exists():
        if certificate(folder, files=files) != issue.get("native_review"):
            raise ValueError("Previous issue does not match its native review")
