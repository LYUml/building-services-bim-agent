"""Bind a previous issue, validate it around an independent replay and compare both endpoints."""

import json
from pathlib import Path

from bsa import workspace
from bsa.issue_files import digest
from . import bank_evidence, review_evidence
from .bank_changes import compare, summary
from .bank_snapshot import details


def verify_basis(previous):
    for path, expected in previous["files"].items():
        if (
            not workspace.allowed(path)
            or not path.is_file()
            or digest(path) != expected
        ):
            raise ValueError("Prior shared issue changed at " + path.name)


def bind_previous(model, folder, destination, brief, *, sheet_set):
    """Bind the former issue to its original inputs and complete drawing set."""

    root, safe = bank_evidence.inside(folder)
    if Path(destination).resolve().is_relative_to(root):
        raise ValueError("Keep the previous shared issue separate")
    path = safe(root / "issue.json")
    manifest = digest(path)
    original = json.loads(path.read_bytes())
    sha = original["sha256"]
    saved = root / "inputs/brief.json"
    if not saved.exists() and not (root / "inputs").exists():
        # Legacy shared studies used the project brief beside the issue.
        saved = root.parent / "brief.json"
    if (
        not saved.resolve().is_relative_to(
            root if saved.parent != root.parent else root.parent
        )
        or not workspace.allowed(saved)
        or not saved.is_file()
        or digest(saved) != sha["Brief"]
    ):
        raise ValueError("Preserve the original shared issue brief")
    before = json.loads(saved.read_text(encoding="utf-8-sig"))
    if "native_review" not in original or not original.get("annual_proof"):
        raise ValueError(
            "Previous shared study needs native evidence and annual simulation"
        )
    if digest(model) != sha["Model"] or any(
        brief.get(k) != before.get(k) for k in ("simulation", "ifc")
    ):
        raise ValueError("Use the same IFC, room scope and simulation conditions")
    files = {
        path: manifest,
        saved: sha["Brief"],
        safe(root / "performance.json"): sha["Duties"],
        safe(root / "Performance.pdf"): original["report_sha256"],
    }
    review_evidence.bind_previous(root, original, files=files)

    live = json.loads((root / "performance.json").read_bytes())
    if "separate_exhaust" in live and "separate_exhaust" not in brief["shared_air"]:
        raise ValueError("Retain the prior separate ventilation scope")

    if (
        any("loaded" in bank["performance"] for bank in live.get("banks", []))
        and "filter_loading" not in brief["shared_air"]
    ):
        raise ValueError(
            "Retain the prior filter loading study when revising shared air"
        )
    if "condensate" in live and "condensate" not in brief["shared_air"]:
        raise ValueError(
            "Retain the prior gravity drain scope when revising shared air"
        )
    if "heat_rejection" in live and "heat_rejection" not in brief["shared_air"]:
        raise ValueError("Retain the prior paired DX service when revising shared air")
    if (
        "combined" in live.get("heat_rejection", {})
        and "outdoor_sound" not in brief["shared_air"]["heat_rejection"]
    ):
        raise ValueError(
            "Retain the combined outdoor sound check when revising shared air"
        )
    measured = "AirTest" in sha
    sheets = set(sheet_set(live, simulated=True, measured=measured))
    if measured:
        from . import bank_field

        files[safe(root / bank_field.FILE)] = sha["AirTest"]
    if len(original["sheets"]) != len(sheets):
        raise ValueError("Incomplete prior shared sheet set")
    for row in original["sheets"]:
        label = row["sheet"]
        if label not in sheets:
            raise ValueError("Unknown prior shared sheet")
        sheets.remove(label)
        files[safe(root / label / "Drawing.dwg")] = sha[label]
        files[safe(root / label / "Drawing.pdf")] = row["plot"]["pdf_sha256"]
    basis = dict(
        files=files,
        digest=manifest,
        live=live,
    )
    verify_basis(basis)
    return basis, saved, root


def anchor(model, prior):
    return dict(
        previous_issue_sha256=prior["digest"], previous=details(model, prior["live"])
    )


def replay_basis(d, issue, model, prior, safe):
    if prior:
        return anchor(model, prior)
    if "Revision" in issue["sha256"]:
        path = safe(d / "revision.json")
        if digest(path) != issue["sha256"]["Revision"]:
            raise ValueError("Changed shared revision evidence")
        stored = json.loads(path.read_bytes())
        return {key: stored[key] for key in ("previous_issue_sha256", "previous")}


def check_previous(d, issue, m, live, prior):
    path = d / "revision.json"
    if (
        "revision" not in issue
        and "Revision" not in issue["sha256"]
        and not path.exists()
    ):
        if prior:
            raise ValueError("Select a shared revision that identifies its baseline")
        return
    if (
        not path.resolve().is_relative_to(d.resolve())
        or not path.is_file()
        or digest(path) != issue["sha256"].get("Revision")
    ):
        raise ValueError("Changed shared revision evidence")
    recorded = json.loads(path.read_bytes())
    # Recreate the installed side in all replays. A baseline must be supplied
    # to authenticate both endpoints instead of relying on the embedded delta.
    original = details(m, prior["live"]) if prior else recorded["previous"]
    identity = prior["digest"] if prior else recorded["previous_issue_sha256"]
    delta = compare(identity, original, details(m, live))
    bank_evidence.check_json(path, delta)
    bank_evidence.same(summary(delta), issue["revision"], "revision result")
    return delta
