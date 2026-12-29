"""Issue editable sheets from selected native lighting tables and fan-performance curves."""
import csv
import json
import math
from pathlib import Path
import textwrap

from . import drawing_document, workspace


def document(source, layer, title, number):
    return dict(schema="bsa.drawing-document/1", source=source, units="mm", blocks={},
                layers={layer: dict(color=7, lineweight=18)}, entities=[],
                sheet=dict(paper="A4", window=[0, 0, 277, 190], scale=1, title=title,
                           number=number, reference_length=20))


def entity(doc, layer, kind, **fields):
    name = f"item-{len(doc['entities'])+1}"
    doc["entities"].append(dict(id=name, source=doc["source"], layer=layer,
                                classification="secondary_transcription", kind=kind, **fields))
    return name


def label(doc, layer, x, y, value, height=2.8):
    return entity(doc, layer, "text", insert=[x, y], rotation=0, height=height, text=str(value))


def issue(doc, out, autocad):
    path = out / "drawing.json"
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return drawing_document.run(path, out / "sheet", autocad=autocad)


def inputs(pdf, out):
    pdf, out = Path(pdf).resolve(), Path(out).resolve()
    if (not workspace.allowed(pdf) or not pdf.is_file() or pdf.suffix.lower() != ".pdf"
            or not workspace.intake_output(out) or out.exists()):
        raise ValueError("Select an existing project PDF and a fresh drawing output directory")
    return pdf, out


def lighting(pdf, pages, header, out, *, autocad=None):
    from .lighting_audit.runtime import read_summary

    pdf, out = inputs(pdf, out)
    summary, _ = read_summary(pdf, pages, header, out / "native")
    layer = "E-LIGHT-RESULT"
    doc = document(summary["original_sha256"], layer, "LIGHTING CALCULATION RESULTS", "EL-01")
    lines = textwrap.wrap(summary["room_scene_header"].replace(" · ", " / "), width=92)
    if len(lines) > 2:
        raise ValueError("Room header exceeds the two-line sheet field")
    for i, line in enumerate(lines):
        label(doc, layer, 10, 162 - 6*i, line, 3)
    label(doc, layer, 10, 142, f"Ground area {summary['area_m2']:g} m2     Clearance {summary['height_m']:g} m     Working plane {summary['workplane_m']:g} m")
    columns = [10, 113, 151, 190, 232]
    for x, heading in zip(columns, ["NATIVE RESULT", "VALUE", "UNIT", "SURFACE", "PDF PAGE"]):
        label(doc, layer, x, 120, heading)
    metrics = {r["metric"]: r for r in summary["measurements"] + summary["unavailable_measurements"]}
    names = [("average_perpendicular_illuminance", "Mean perpendicular illuminance"),
             ("uniformity_u0", "Uniformity U0"), ("lighting_power_density", "Lighting power density")]
    for i, (key, name) in enumerate(names):
        row = metrics[key]
        value = f"{row['value']:g}" if "value" in row else "N/R"
        for x, cell in zip(columns, [name, value, row["unit"], row["calculation_surface"], row["page"]]):
            label(doc, layer, x, 108 - i*12, cell, 3.2)
    label(doc, layer, 10, 48, "Recorded calculated values on the named surfaces. N/R = no numeric reading in the report.")
    label(doc, layer, 10, 37, f"Native summary, physical PDF pages {pages[0]} and {pages[1]}. Source SHA-256 {doc['source'][:16]}.")
    return dict(summary=summary, drawing=issue(doc, out, autocad))


def fan(pdf, out, *, autocad=None):
    from . import drawing_labels
    from .tcf_vectors import run

    pdf, out = inputs(pdf, out)
    result = run(pdf, out / "vectors")
    layer = "M-FAN-AXIS"
    doc = document(result["source_pdf_sha256"], layer, "FAN TOTAL PRESSURE PERFORMANCE", "HV-03")
    with (out / "vectors/calibrated.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    # Both axes use physical units on logarithmic scales. Their display bounds
    # include the complete native paths, including points beyond the calibration ticks.
    def x(q):
        return 34 + 177 * math.log10(q / .2)
    def y(p):
        return 50 + 104 * math.log(p / 40, 50)
    for tick in (.2, .3, .5, 1, 1.5, 2):
        entity(doc, layer, "line", start=[x(tick), 50], end=[x(tick), 154])
        label(doc, layer, x(tick)-2, 45, f"{tick:g}", 2.4)
    for tick in (40, 100, 200, 500, 1000, 2000):
        entity(doc, layer, "line", start=[34, y(tick)], end=[211, y(tick)])
        label(doc, layer, 18, y(tick)-1, tick, 2.4)
    label(doc, layer, 18, 162, "Total pressure rise (Pa)")
    label(doc, layer, 92, 38, "Volume flow (m3/s)")
    label(doc, layer, 215, 151, "rpm", 2.6)
    label(doc, layer, 232, 151, "Flow (m3/s)", 2.6)
    targets = []
    for i, (rpm, color) in enumerate(zip(result["speed_labels_rpm"], (1, 3, 5, 6, 4, 30)), 1):
        curve = f"M-FAN-{rpm}"
        doc["layers"][curve] = dict(color=color, lineweight=35)
        physical = [(float(r["x"]), float(r["y"])) for r in rows if int(r["series"]) == i]
        points = [[x(q), y(p)] for q, p in physical]
        entity(doc, curve, "polyline", points=points, closed=False)
        # Direct labels also identify the six curves on monochrome plots.
        target = entity(doc, curve, "circle", center=points[-1], radius=.45)
        callout = label(doc, layer, *points[-1], rpm, 2.5)
        targets.append(dict(id=callout, target=target))
        label(doc, layer, 215, 149-i*9, rpm, 2.4)
        label(doc, layer, 232, 149-i*9, f"{physical[0][0]:.3f} - {physical[-1][0]:.3f}", 2.4)
    label(doc, layer, 10, 28, "TCF M300, p.17. Six native curves on log axes. Use within each plotted speed range.", 2.4)
    doc["layers"]["M-FAN-LEADER"] = dict(color=7, lineweight=13)
    doc, layout = drawing_labels.compose(dict(schema="bsa.drawing-labels/1", source=doc["source"],
        document=doc, labels=targets, avoid=[e["id"] for e in doc["entities"] if e["kind"] in ("polyline", "line")],
        bounds=[34.5, 50.5, 210.5, 153.5], gap_mm=.65, min_distance_mm=1.6, max_distance_mm=15,
        candidates=300, leader_layer="M-FAN-LEADER"))
    (out / "callouts.json").write_text(json.dumps(layout, indent=2), encoding="utf-8")
    return dict(extraction=result, layout=layout, drawing=issue(doc, out, autocad))
