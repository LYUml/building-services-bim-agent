"""Native issue through host-selected paths. A submitted design is never silently repaired."""

from pathlib import Path
from hashlib import sha256
import json
from pypdf import PdfReader
from bsa.field.design import files
from bsa import drawing_document, workspace
from . import design, duty, network, native, readback, performance, sheet


def digest(p):
    return sha256(Path(p).read_bytes()).hexdigest()


def save(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, allow_nan=False, indent=2)


def validated(m, b, submitted, hashes):
    if submitted["input_sha256"] != hashes or submitted["building"] != m["building"]:
        raise ValueError("Proposal and architectural inputs differ")
    zones = duty.zones(m, b)
    expected = network.evaluate(m, b, submitted["spec"], zones)
    if "pressure_revision" in submitted:
        replay = network.evaluate(m, b, submitted["spec"], zones, select=True)
        if (
            replay["pressure_revision"] != submitted["pressure_revision"]
            or {k: d["mm"] for k, d in replay["ducts"].items()}
            != submitted["spec"]["mm"]
        ):
            raise ValueError("Pressure revision does not reproduce the proposed bores")
        expected["pressure_revision"] = replay["pressure_revision"]
    return dict(zones=zones, **expected)


def run(
    model,
    brief,
    out,
    *,
    proposal=None,
    revit,
    runner,
    autocad,
    weather=None,
    revise_from=None,
):
    if Path(model).suffix.lower() == ".ifc":
        from . import bank_issue

        return bank_issue.run(
            model,
            brief,
            out,
            weather=weather,
            revise_from=revise_from,
            proposal=proposal,
            revit=revit,
            runner=runner,
            autocad=autocad,
        )
    if revise_from is not None:
        raise ValueError(
            "Shared air changes require an IFC floor and annual simulation"
        )
    if weather is not None:
        raise ValueError("Shared air simulation requires a named IFC floor")
    (m, b), hashes, d = files(model, brief, out)
    if proposal:
        if not workspace.allowed(proposal):
            raise ValueError("Project plan required")
        raw = Path(proposal).read_bytes()
        p = json.loads(raw.decode("utf-8-sig"))
    else:
        p = design.plan(m, b)
        p["input_sha256"] = hashes
        raw = json.dumps(p, allow_nan=False).encode("utf8")
    a = validated(m, b, p, hashes)
    d.mkdir(parents=True, exist_ok=False)
    (d / "plan.json").write_bytes(raw)
    receipt, exit_code = native.author(m, b, a, d, revit, runner)
    r = readback.audit(m, b, a, receipt)
    if "pressure_revision" in a:
        r["pressure_revision"] = a["pressure_revision"]
    save(d / "performance.json", r)
    artifacts = {
        "Model": hashes[0],
        "Brief": hashes[1],
        "Proposal": digest(d / "plan.json"),
        "Revit": digest(d / "Air.rvt"),
    }
    sheets = []
    for i in range(m["storeys"]):
        name = "M-%03d" % (i + 1)
        document = d / (name + ".json")
        drawing = sheet.drawing(m, b, r, i)
        save(document, drawing)
        result = drawing_document.run(document, d / name, autocad=Path(autocad))
        plot = result["plot"]
        if not (
            result["native_reopen_pass"]
            and plot["dwg_unchanged"]
            and plot["pdf_reference_pass"]
        ):
            raise ValueError("Check native drawing " + name)
        cells = sheet.verify_export(
            d / name / "reopened/source-export.dxf", drawing["sheet"], r, i
        )
        artifacts[name] = result["dwg_sha256"]
        sheets.append(dict(sheet=name, reopened=True, schedule_cells=cells, plot=plot))
    report = d / "Performance.pdf"
    pages = performance.publish(report, m, b, a["zones"], r, artifacts)
    pdf = PdfReader(report)
    body = " ".join(p.extract_text() for p in pdf.pages)
    if len(pdf.pages) != pages or not all(
        k in body
        for k in [
            *a["ducts"],
            *a["paths"],
            *artifacts.values(),
            "%.2f kW thermal" % r["plant"]["cooling_coil_kw"],
            *["%.2f Pa" % pa for pa in r["plant"]["static_pa"]],
            *[
                performance.change_text(v)
                for v in r.get("pressure_revision", {}).get("steps", [])
            ],
        ]
    ):
        raise ValueError("Report readback failed")
    if (
        [digest(x) for x in (model, brief)] != hashes
        or proposal
        and digest(proposal) != artifacts["Proposal"]
    ):
        raise ValueError("Inputs changed during issue")
    result = dict(
        building=m["building"],
        native_review=native.issue_audit.certificate(d),
        sha256=artifacts,
        report_sha256=digest(report),
        pages=pages,
        revit_exit=exit_code,
        traced=r["traced"],
        checked=r["checked"],
        ducts=len(a["ducts"]),
        sheets=sheets,
        host_warnings=r["alerts"],
        visual_review="pending",
        construction_approved=False,
    )
    save(d / "issue.json", result)
    return dict(
        issue=str(d / "issue.json"),
        native_review=result["native_review"],
        traced=r["traced"],
        checked=r["checked"],
        dwg_reopened=len(sheets),
        report_pages=pages,
        visual_review="pending",
        construction_approved=False,
    )
