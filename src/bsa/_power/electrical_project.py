"""Run a conditional electrical project and retain the calculation and schematic evidence."""

import html
import io
import json
from pathlib import Path

from . import workspace
from .engine import ProjectError, calculate, validate
from .source_refs import file_hash


def dxf(p):
    """Serialize the schematic in metres. Load ezdxf only when drawing."""
    import ezdxf

    doc = ezdxf.new("R2010")
    doc.units = 6  # metres, DXF $INSUNITS
    doc.layers.new("BSA_DEVICES", dxfattribs={"color": 2})
    doc.layers.new("BSA_LABELS", dxfattribs={"color": 7})
    msp = doc.modelspace()
    for device in p["devices"]:
        x, y = device["x_m"], device["y_m"]
        msp.add_circle((x, y), 0.12, dxfattribs={"layer": "BSA_DEVICES"})
        msp.add_text(
            device["id"] + " / " + device["circuit"],
            dxfattribs={"layer": "BSA_LABELS", "height": 0.12, "insert": (x + 0.2, y)},
        )
    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue()


def _preview(devices):
    xmin = min(d["x_m"] for d in devices) - 1
    ymin = min(d["y_m"] for d in devices) - 1
    width = max(d["x_m"] for d in devices) - xmin + 2
    height = max(d["y_m"] for d in devices) - ymin + 2
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{xmin} {ymin} {width} {height}">']
    for device in devices:
        x, y = device["x_m"], device["y_m"]
        label = html.escape(device["id"] + " / " + device["circuit"])
        svg.append(f'<circle cx="{x}" cy="{y}" r="0.12" fill="none" stroke="black" stroke-width="0.02"/>')
        svg.append(f'<text x="{x + 0.2}" y="{y}" font-size="0.15">{label}</text>')
    svg.append("</svg>")
    return "".join(svg)


def _report(project, result):
    rows = "".join(
        f"<tr><td>{html.escape(c['id'])}</td><td>{c['design_current_a']:.3f}</td>"
        f"<td>{c['voltage_drop_percent']:.3f}</td><td>{all(c['checks'].values())}</td></tr>"
        for c in result["circuits"]
    )
    pending = "".join(f"<li>{html.escape(item)}</li>" for item in result["pending"])
    sources = "".join(
        f"<li>{html.escape(key)}: {html.escape(value)}</li>" for key, value in project["sources"].items()
    )
    return (
        '<!doctype html><meta charset="utf-8"><title>BSA conditional analysis</title>'
        f"<h1>{html.escape(project['name'])}</h1>"
        "<p>Conditional calculation only. Design acceptance: PENDING. Geometry in metres; "
        "SVG is a schematic preview with downward Y, not a plotted CAD sheet.</p>"
        '<table border="1"><tr><th>Circuit</th><th>Ib (A)</th><th>Voltage drop (%)</th>'
        f"<th>Calculated checks pass</th></tr>{rows}</table>"
        f"<h2>Unresolved checks</h2><ul>{pending}</ul><h2>Input sources</h2><ul>{sources}</ul>"
        '<img src="preview.svg" alt="Schematic device overlay">'
    )


def run(project, out):
    """Calculate the selected project and write a new, source-bound artifact directory."""
    project = Path(project).resolve()
    out = Path(out).resolve()
    if not workspace.allowed(project) or not workspace.intake_output(out):
        raise ProjectError("Explicit selected project input and output workspace required")
    if project == out or out in project.parents:
        raise ProjectError("output directory must not contain the input project")
    before = file_hash(project)
    data = validate(json.loads(project.read_text(encoding="utf-8-sig")))
    result = calculate(data)
    devices = data["devices"]
    for device in devices:
        label = device["id"] + device["circuit"]
        if not label.isascii() or "\r" in label or "\n" in label:
            raise ProjectError("DXF labels currently require ASCII IDs without line breaks")

    # Never silently overwrite a previous run or unrelated files.
    out.mkdir(parents=True, exist_ok=False)
    (out / "calculations.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (out / "devices.dxf").write_text(dxf(data), encoding="ascii")
    (out / "preview.svg").write_text(_preview(devices), encoding="utf-8")
    (out / "report.html").write_text(_report(data, result), encoding="utf-8")
    if file_hash(project) != before:
        raise ProjectError("input changed during run")
    manifest = dict(
        input_path=str(project),
        input_sha256=before,
        input_unchanged=True,
        device_count=len(devices),
        dxf_circle_count=(out / "devices.dxf").read_text().count("\nCIRCLE\n"),
        outputs={f.name: file_hash(f) for f in out.iterdir() if f.is_file()},
    )
    if manifest["device_count"] != manifest["dxf_circle_count"]:
        raise ProjectError("drawing device count mismatch")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return result
