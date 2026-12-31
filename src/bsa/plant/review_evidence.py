"""Bind a previous issue to the saved native review without starting a host."""

from bsa.project_inputs import same_json
from bsa.source_refs import file_hash

from . import service_capture
from .service_topology import confirmed_routes


def _coverage(proof, meta, graph):
    drains = confirmed_routes(graph)
    paths = graph["paths"]
    if not isinstance(paths, list) or not isinstance(drains, list):
        raise ValueError("Missing native route inventory")
    service_capture.count(proof, "checked_ports", meta["ports"])
    for name, record in (("terminal_routes", proof), ("traced_to_equipment", meta)):
        service_capture.count(record, name, len(paths))
    for record in (proof, meta):
        service_capture.count(record, "condensate_routes", len(drains))
    service_capture.count(proof["flow_cells"], "DuctTerminal", len(paths))
    service_capture.count(proof["flow_cells"], "DuctCurves")


def _corrections(details, pairs):
    service_capture.count(details, "checked_joints", pairs)
    changes = details["changes"]
    service_capture.count(details, "attempts", int(bool(changes)))
    if (
        not isinstance(changes, list)
        or details["status"] != ("corrected" if changes else "unchanged")
    ):
        raise ValueError("Unverified host corrections")


def certificate(folder, *, files=None, staged=False):
    """Bind the saved issue to the readonly evidence again at delivery time."""
    review = folder / "NativeReview"
    path = review / "check.json"
    root = folder.resolve()
    if not path.resolve().is_relative_to(root) or not path.is_file():
        raise ValueError("Missing or external native review record")
    receipt_hash = file_hash(path)
    proof = service_capture.read(path, receipt_hash)
    meta = proof.get("native")
    if (
        not isinstance(meta, dict)
        or proof.get("status") != "verified"
        or proof.get("design_accepted") is not False
    ):
        raise ValueError("An unverified model cannot be issued")
    evidence = [
        (path, receipt_hash),
        (folder / ("host/Unissued.rvt" if staged else "Air.rvt"), meta.get("sha256")),
        (folder / "plan.json", proof.get("source_sha256")),
        (folder / "reopened.json", proof.get("author_sha256")),
        (review / "services.json", meta.get("capture_sha256")),
    ]
    for p, expected in evidence:
        if (
            not p.resolve().is_relative_to(root)
            or not p.is_file()
            or file_hash(p) != expected
        ):
            raise ValueError("Missing or changed issue evidence at " + p.name)
    graph = service_capture.reports(review, meta, files=evidence)
    author = service_capture.read(folder / "reopened.json", proof["author_sha256"])
    try:
        _coverage(proof, meta, graph)
        details = author["placement"]["feedback"]
        _corrections(details, meta["physical_pairs"])
    except (AttributeError, KeyError, TypeError) as error:
        raise ValueError("Incomplete native review or placement record") from error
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
        if not same_json(certificate(folder, files=files), issue.get("native_review")):
            raise ValueError("Previous issue does not match its native review")
