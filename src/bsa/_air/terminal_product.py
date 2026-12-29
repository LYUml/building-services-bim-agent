"""Bind native K-Select reports to an editable diffuser schedule."""
import json
from pathlib import Path
from .kselect.core import KSelectError, PerformanceRequest, verify_report

from . import drawing_document, workspace
from .source_refs import file_hash as digest


PIN = "3eecd3710e976927c4b7c639900e833d12150453"


def sheet(rows, source):
    from ezdxf.fonts import fonts

    entities = []
    body = fonts.make_font("arial.ttf", cap_height=1)
    bold = fonts.make_font("arialbd.ttf", cap_height=1)

    def label(x, y, value, height, *, heading=False, width=None, origin=source):
        value = str(value)
        if width is not None:
            height = min(height, width / max((bold if heading else body).text_width(value), 1))
        entry = dict(id=f"text-{len(entities)+1}", kind="text", layer="M-SCHEDULE",
                     source=origin, classification="given", insert=[x, y], rotation=0,
                     height=height, text=value)
        if heading:
            entry["emphasis"] = "bold"
        entities.append(entry)

    def rule(x1, y1, x2, y2, layer="M-GRID"):
        entities.append(dict(id=f"rule-{len(entities)+1}", kind="line", layer=layer,
                             source=source, classification="given", start=[x1, y1], end=[x2, y2]))

    label(240, 177, "HV-02", 5, heading=True)
    rule(232, 173, 232, 185, "M-FRAME")
    rule(5, 173, 272, 173, "M-FRAME")
    label(10, 164, "Krueger GRD  /  Performance at specified airflow", 3.2)

    edges = (9, 44, 84, 116, 141, 166, 187, 210, 234, 248, 268)
    headings = (("Mark", ""), ("Model / module", "nominal, in"), ("Border", ""),
                ("Round neck", "mm / in"), ("Airflow", "L/s"), ("Airflow", "CFM"),
                ("Pressure", "Pa"), ("Horiz. throw", "m"), ("NC", ""), ("PDF ID", "SHA-256"))
    top, header_base = 157, 144
    for x1, x2, (name, unit) in zip(edges, edges[1:], headings):
        label(x1+1.5, 151, name, 2.65, heading=True, width=x2-x1-3)
        if unit:
            label(x1+1.5, 146.5, unit, 2, width=x2-x1-3)

    row_height = min(18, 60 / len(rows))
    bottom = header_base - len(rows) * row_height
    for x in edges:
        rule(x, bottom, x, top)
    for y in (top, header_base, bottom):
        rule(edges[0], y, edges[-1], y, "M-FRAME")
    for i, row in enumerate(rows):
        report = row["report"]
        si, selected = report["si"], report["selected"]
        neck = report["neck_in"]
        values = (row["mark"], f'{report["model"]} / {report["module"]}', report["border"],
                  f"{25.4*neck:g} / {neck:g}", f'{si["airflow_lps"]:.2f}', f'{selected["airflow_cfm"]:g}',
                  f'{si["pressure_pa"]:.2f}', f'{si["throw_m"]:.2f}',
                  "N/R" if selected["nc"] is None else f'{selected["nc"]:g}', report["sha256"][:8])
        if i:
            rule(edges[0], header_base-i*row_height, edges[-1], header_base-i*row_height)
        baseline = header_base - (i+.5)*row_height - 1.2
        for j, (left, right, value) in enumerate(zip(edges, edges[1:], values)):
            label(left+1.5, baseline, value, 2.65 if j < 9 else 2.1, heading=(j == 0),
                  width=right-left-3, origin=report["sha256"])

    basis = bottom - 9
    label(10, basis, "Catalogue basis", 3.1, heading=True)
    label(10, basis-7, 'Horizontal throw at 50 fpm (0.254 m/s). The performance table gives feet. The GRD summary labels them "m".', 2.35)
    label(10, basis-13, "1 CFM = 0.471947 L/s     1 ft = 0.3048 m     1 in. w.c. = 249.08891 Pa", 2.35)
    if any(row["report"]["selected"]["nc"] is None for row in rows):
        label(10, basis-19, "N/R indicates a dash in the performance table. A printed low-flow summary value of 10 is recorded separately.", 2.35)
    index = basis - 28
    label(10, index, "Source reports  /  physical page 1", 2.8, heading=True)
    for i, row in enumerate(rows):
        report = row["report"]
        name = Path(report["path"]).name
        identity = report["sha256"][:8]
        reference = f'{row["mark"]}  /  {identity}  /  {name}'
        if not name.isprintable() or body.text_width(reference) * 2 > 125:
            reference = f'{row["mark"]}  /  SHA-256 {report["sha256"][:20]}'
        label(10 + 130*(i % 2), index-6-4*(i//2), reference, 2, width=125, origin=report["sha256"])
    rule(5, 22, 272, 22, "M-FRAME")
    label(172, 10, "MECHANICAL   /   PRODUCT SELECTION", 2.5, heading=True)

    return dict(schema="bsa.drawing-document/1", source=source, units="mm", blocks={},
                layers={"M-SCHEDULE": dict(color=7, lineweight=18),
                        "M-GRID": dict(color=8, lineweight=13), "M-FRAME": dict(color=7, lineweight=35)},
                entities=entities, sheet=dict(paper="A4", window=[0, 0, 277, 190], scale=1,
                          title="Diffuser selection schedule", number="HV-02", reference_length=20, typeface="sans"))


def run(schedule,out,python=None,*,autocad=None):
    """Issue a selection sheet. The legacy interpreter argument is accepted for existing callers."""
    schedule,out=Path(schedule).resolve(),Path(out).resolve()
    if not workspace.allowed(schedule) or not workspace.intake_output(out) or out.exists():
        raise ValueError("Select a project schedule and a fresh output directory")
    source=digest(schedule)
    data=json.loads(schedule.read_text(encoding="utf-8-sig"))
    if data.get("schema")!="bsa.terminal-product/1" or not 1<=len(data.get("terminals",[]))<=10:
        raise ValueError("A product sheet requires one to ten scheduled marks")
    rows=[]
    marks=set()
    for row in data["terminals"]:
        tag=row["mark"]
        if not isinstance(tag,str) or not tag.strip() or len(tag)>16 or not tag.isascii() or not tag.isprintable() or tag in marks:
            raise ValueError("Expected unique printable terminal marks of up to 16 characters")
        marks.add(tag)
        pdf=(schedule.parent/row["pdf"]).resolve()
        if not workspace.allowed(pdf) or pdf.suffix.lower()!=".pdf" or not pdf.is_file():
            raise ValueError("Select the saved manufacturer PDF in the project")
        expected={"model","neck_in","module","border","airflow","airflow_unit"}
        if set(row["request"])!=expected:
            raise ValueError("Supply the product identity and explicit design airflow with units")
        identity=digest(pdf)
        try:
            verified = verify_report(pdf, PerformanceRequest(**row["request"]))
        except KSelectError as exc:
            raise ValueError(f"{tag}: {exc}") from exc
        if verified["report"]["sha256"]!=identity or digest(pdf)!=identity or not all(verified["checks"].values()):
            raise ValueError("Manufacturer report changed or failed verification")
        rows.append(dict(mark=tag,**verified))
    if digest(schedule)!=source:
        raise ValueError("Product schedule changed during verification")
    out.mkdir(parents=True,exist_ok=False)
    project=out/"drawing.json"
    document = sheet(rows, source)
    project.write_text(json.dumps(document,indent=2),encoding="utf-8")
    drawing=drawing_document.run(project,out/"sheet",autocad=autocad)
    issue = dict(dxf="sheet/Drawing.dxf", plot_window=document["sheet"]["window"], units="mm",
                 paper="A4", scale_denominator=1, reference_mm=20)
    result=dict(schema="bsa.terminal-product-result/1",upstream_commit=PIN,input_sha256=source,
                selections=rows,drawing=drawing,issue=issue)
    (out/"product-schedule.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    return result
