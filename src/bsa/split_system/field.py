"""Cooling traverse and balancing records. Measurements remain separate from the forecast."""

from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path

from bsa import workspace
from bsa.issue_files import digest as sha
from bsa.project_inputs import load_json, same_json

from .field_checks import (
    CRITERIA as CRITERIA,
    assess as assess,
    draft_check as draft_check,
    number as number,
)
from .field_stations import template as template, traverse as traverse


def run(model, brief, issued, measurements, out, record=None, mapping=None):
    d = Path(issued).resolve()
    paths = list(
        map(
            Path,
            [
                model,
                brief,
                d / "Air.rvt",
                d / "reopened.json",
                d / "services.json",
                d / "issue.json",
                measurements,
            ],
        )
    )
    if record:
        paths.append(Path(record))
    if mapping:
        if not record:
            raise ValueError("Supply the original CSV log with its channel map")
        paths.extend([Path(mapping), d / "field-template.json"])
    out = Path(out).resolve()
    if (
        not all(workspace.allowed(p) for p in paths)
        or not workspace.intake_output(out)
        or out.exists()
    ):
        raise ValueError("Use project inputs and a new output folder")
    hashes = list(map(sha, paths))
    m, b, receipt, service, info, doc = [
        load_json(paths[i]) for i in (0, 1, 3, 4, 5, 6)
    ]
    if any(
        info["sha256"][k] != v
        for k, v in zip(("Model", "Brief", "Revit", "Readback", "Services"), hashes)
    ):
        raise ValueError("Changed issue inputs")
    from bsa.roomair import survey

    zones = list(survey.flatten(survey.prepare(m, b)))
    if "parallel_service" in b["split"]:
        from . import service_zones

        links = [
            dict(key=k, zone_key=v["zone_key"]) for k, v in service["rooms"].items()
        ]
        zones = [p["zone"] for p in service_zones.mapping(zones, b, links)]
    t = template(zones, receipt, service, info["sha256"])
    result = assess(
        t, doc, service, b["split"]["window_dba"], hashes[7] if record else None
    )
    if mapping:
        from .air_log import check_log, excursions, read_map, reduce_log

        if (
            info["sha256"]["Traverse"] != hashes[9]
            or not same_json(load_json(paths[9]), t)
        ):
            raise ValueError("Changed field template")
        spec = read_map(mapping)
        summary = reduce_log(record, spec, service=service)
        result["pending"].extend(check_log(t, doc, spec, summary, hashes[7], hashes[9]))
        result["pending"].extend(excursions(summary, result))
        result["air_log"] = dict(summary, map_sha256=hashes[8], record_sha256=hashes[7])
    elif record:
        result["pending"].append(
            "Compare transcribed readings with the original record"
        )
    if result["status"] == "pass" and result["pending"]:
        result["status"] = "review"
    if hashes != list(map(sha, paths)):
        raise ValueError("Changed record during review")
    result["measurements_sha256"] = hashes[6]
    # Retain the exact existing JSON bytes, including the system newline convention.
    raw = (
        json.dumps(result, allow_nan=False, indent=2).replace("\n", os.linesep).encode()
    )
    review = out / "field-review.json"
    book = out / "Field-checks.pdf"
    summary = dict(
        status=result["status"],
        review=str(review),
        failed=result["failed"],
        pending=len(result["pending"]),
        construction_approved=False,
    )
    pdf = None
    if find_spec("reportlab") and find_spec("pypdf"):
        from .field_book import render

        pdf, pages = render(
            m["building"], zones, receipt, doc, service, result, sha256(raw).hexdigest()
        )
        summary.update(
            field_book=str(book), field_book_sha256=sha256(pdf).hexdigest(), pages=pages
        )
    else:
        summary.update(
            field_book=None,
            field_book_note="PDF requires the reports profile included with HVAC Setup.",
        )
    if hashes != list(map(sha, paths)):
        raise ValueError("Changed record during field book preparation")
    out.mkdir(parents=True, exist_ok=False)
    review.write_bytes(raw)
    if pdf:
        book.write_bytes(pdf)
    return summary
