"""Intake, document identity and plan-local file resolution."""

import json
from pathlib import Path

from .engine import ProjectError
from .source_refs import file_hash as digest


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def passages(brief, ocr=None):
    from .documents import extract

    return extract(brief, ocr)["passages"]


def intake(brief, out, ocr=None, supplements=None):
    brief, out = brief.resolve(), out.resolve()
    from . import workspace

    if not workspace.allowed(brief) or not workspace.intake_output(out):
        raise ProjectError("Explicit selected intake input and output workspace required")
    if out == brief:
        raise ProjectError("cannot overwrite brief")
    if out.exists():
        raise ProjectError("refusing to overwrite intake")
    spec = dict(brief=brief.name, brief_sha256=digest(brief))
    if ocr:
        sidecar = ocr.resolve()
        if not sidecar.is_relative_to(brief.parent):
            if supplements:
                raise ProjectError("bundled OCR must be under brief directory")
        else:
            spec.update(ocr=sidecar.relative_to(brief.parent).as_posix(), ocr_sha256=digest(sidecar))
    if supplements:
        spec["supplemental_briefs"] = []
        for value in supplements:
            value = value.resolve()
            if not value.is_relative_to(brief.parent):
                raise ProjectError("supplement must be under brief directory")
            spec["supplemental_briefs"].append(
                dict(brief=value.relative_to(brief.parent).as_posix(), brief_sha256=digest(value))
            )
    from .documents import extract

    document = plan_documents(brief.parent, spec) if supplements else extract(brief, ocr)
    if out in {Path(f) for f in document.get("supporting_files", [])}:
        raise ProjectError("cannot overwrite intake source")
    result = dict(
        **spec, **document, interpretation_status="pending host-agent interpretation", requirements=[]
    )
    result["brief"] = str(brief)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def local_path(root, value):
    if not isinstance(value, str) or Path(value).is_absolute():
        raise ProjectError("plan inputs must use relative paths")
    path = (root / value).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ProjectError(f"invalid input path: {value}")
    return path


def plan_documents(root, plan):
    """Read every declared brief with independent identity and source coverage."""
    from .documents import extract

    extras = plan.get("supplemental_briefs", [])
    if not isinstance(extras, list):
        raise ProjectError("supplemental_briefs must be a list")
    specs = [plan] + extras
    documents = []
    seen = set()
    supporting = set()
    for index, spec in enumerate(specs, 1):
        if not isinstance(spec, dict) or (
            index > 1 and set(spec) - {"brief", "brief_sha256", "ocr", "ocr_sha256"}
        ):
            raise ProjectError("supplement requires brief/hash and optional OCR/hash only")
        path = local_path(root, spec.get("brief"))
        if path in seen:
            raise ProjectError("duplicate brief document")
        seen.add(path)
        if digest(path) != spec.get("brief_sha256"):
            raise ProjectError("brief hash differs; re-interpret current source")
        ocr = local_path(root, spec["ocr"]) if spec.get("ocr") else None
        if ocr and digest(ocr) != spec.get("ocr_sha256"):
            raise ProjectError("OCR sidecar changed; re-review transcription")
        doc = extract(path, ocr)
        supporting.add(str(path))
        supporting.update(doc.get("supporting_files", []))
        documents.append((path, doc))
    if not extras:
        return documents[0][1]
    rows = []
    issues = []
    inventory = []
    for index, (path, doc) in enumerate(documents, 1):
        label = path.relative_to(root).as_posix()
        prefix = "" if index == 1 else f"D{index:03}:"
        inventory.append(dict(id=f"D{index:03}", path=label, sha256=digest(path), format=doc["format"]))
        for row in doc["passages"]:
            rows.append(dict(row, id=prefix + row["id"], source_document=label, source_sha256=digest(path)))
        for issue in doc["issues"]:
            issues.append(
                dict(issue, id=prefix + issue["id"], locator=dict(issue["locator"], source_document=label))
            )
    return dict(
        format="document-bundle",
        extractor_version="2",
        documents=inventory,
        passages=rows,
        issues=issues,
        supporting_files=sorted(supporting),
        coverage_status="blocked"
        if any(i["severity"] == "blocking" for i in issues)
        else "needs review"
        if issues
        else "text extracted",
    )
