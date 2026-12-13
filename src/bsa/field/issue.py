"""Create a fresh, inspectable apartment issue from design inputs or an unchanged submission."""

from pathlib import Path
from hashlib import sha256
from collections import Counter
import json
import math
from bsa import workspace, drawing_document
from . import design, model as bim, sheet, report, spaces


def save(path, data):
    path.write_bytes(json.dumps(data, allow_nan=False, indent=2).encode())


def check_data(m, p, hashes, input_names):
    declared = p.get("input_sha256", hashes)
    if isinstance(declared, dict):
        if len(set(input_names)) != 2 or set(declared) != set(input_names):
            raise ValueError("Plan refers to different inputs")
        declared = [declared[name] for name in input_names]
    if declared != hashes:
        raise ValueError("Plan refers to different inputs")
    floors = spaces.parse(m)
    expected = {
        (floor, unit): {r["id"] for r in rows}
        for floor, es in floors.items()
        for unit, rows in spaces.homes(es).items()
    }
    if not expected or Counter(
        (str(u["floor"]), str(u["unit"])) for u in p["units"]
    ) != Counter(expected.keys()):
        raise ValueError("One plan entry per apartment required")
    for u in p["units"]:
        ids = expected[str(u["floor"]), str(u["unit"])]
        if not u.get("hub") or not u.get("branches"):
            raise ValueError("Cannot issue a plan with missing service interfaces")
        for r in u["branches"]:
            if (
                r["room"] not in ids
                or r["service"] not in ("S", "E", "F", "R")
                or not 0 < r["bore_mm"] < 1000
                or not 0 < r["flow"] < 1e5
                or not 0 <= r["pa"] < 1e8
            ):
                raise ValueError("Check branch attributes")
            if not 2 <= len(r["points"]) <= 300 or any(
                len(pt) != 2 or not all(math.isfinite(x) and abs(x) < 1e6 for x in pt)
                for pt in r["points"]
            ):
                raise ValueError("Check route geometry")


def run(model, brief, out, *, proposal=None, autocad=None):
    (m, b), hashes, d = design.files(model, brief, out)
    if proposal:
        if not workspace.allowed(proposal):
            raise ValueError("Project plan required")
        raw = Path(proposal).read_bytes()
        p = json.loads(raw.decode("utf-8-sig"))
    else:
        p = design.plan(m, b)
        p["input_sha256"] = hashes
        raw = json.dumps(p, allow_nan=False).encode()
    check_data(m, p, hashes, [Path(model).name, Path(brief).name])
    d.mkdir(parents=True, exist_ok=False)
    (d / "plan.json").write_bytes(raw)
    ph = sha256(raw).hexdigest()
    data_path = d / "Residential.ifc"
    bim.build(data_path, m, b, p)
    readback = bim.reopen(data_path, m, b, p)
    reportpath = d / "Performance.pdf"
    pages = report.publish(reportpath, m, b, p, readback, ph)
    sheets = []
    for ix, u in enumerate(p["units"]):
        name = f"M-{ix + 1:03d}"
        document = d / (name + ".json")
        save(document, sheet.drawing(m, b, p, ix))
        result = drawing_document.run(document, d / name, autocad=autocad)
        sheets.append(
            dict(
                sheet=name,
                floor=u["floor"],
                unit=u["unit"],
                reopened=result["native_reopen_pass"],
                dwg_sha256=result.get("dwg_sha256"),
                plot=result.get("plot"),
                visual_review="pending",
            )
        )
    if [sha256(Path(x).read_bytes()).hexdigest() for x in [model, brief]] != hashes:
        raise ValueError("Input changed while issuing")
    if proposal and Path(proposal).read_bytes() != raw:
        raise ValueError("Proposal changed while issuing")
    result = dict(
        input_sha256=hashes,
        plan_sha256=ph,
        ifc_sha256=sha256(data_path.read_bytes()).hexdigest(),
        report_sha256=sha256(reportpath.read_bytes()).hexdigest(),
        readback=readback,
        report_pages=pages,
        sheets=sheets,
        submitted_flags=p.get("failures"),
        independent_review="required",
        construction_approved=False,
    )
    save(d / "issue.json", result)
    return dict(
        issue=str(d / "issue.json"),
        readback=readback,
        report_pages=pages,
        dwg_reopened=sum(x["reopened"] for x in sheets),
        visual_review="pending",
        construction_approved=False,
    )
