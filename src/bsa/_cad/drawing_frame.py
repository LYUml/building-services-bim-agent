"""Model-space border and scale bar for declarative drawing sheets."""

from math import isfinite


MARGIN_MM = 5


def _factor(spec):
    return spec["sheet"]["scale"] * (1 if spec["units"] == "mm" else 0.001)


def check_title_block(spec):
    """Reuse declared model-space labels only when they identify this sheet and scale."""
    sheet = spec["sheet"]
    if "title_block" not in sheet:
        return
    block = sheet["title_block"]
    if not isinstance(block, dict) or set(block) != {"title_id", "number_scale_id", "reference_start_mm"}:
        raise ValueError("Title block requires label IDs and a paper reference position")
    title, caption = block["title_id"], block["number_scale_id"]
    if not isinstance(title, str) or not isinstance(caption, str) or title == caption:
        raise ValueError("Distinct title and number label IDs required")
    labels = {e["id"]: e for e in spec["entities"] if e["kind"] == "text"}
    scale = "NTS" if sheet.get("not_to_scale") else "1 : " + str(sheet["scale"])
    units = _factor(spec)
    margin = MARGIN_MM * units
    x0, y0, x1, y1 = sheet["window"]
    for key, expected in ((title, sheet["title"]), (caption, sheet["number"] + " / " + scale)):
        label = labels.get(key)
        if label is None or label["text"].split() != expected.split() or label["rotation"] != 0:
            raise ValueError("Title block label does not match the sheet at " + key)
        x, y = label["insert"]
        if not (x0 + margin <= x < x1 - margin and y0 + margin <= y <= y1 - margin - label["height"]):
            raise ValueError("Title block label outside the sheet frame at " + key)
    pos = block["reference_start_mm"]
    if (not isinstance(pos, list) or len(pos) != 2
            or any(type(v) not in (int, float) or not isfinite(v) for v in pos)):
        raise ValueError("Finite XY paper reference position required")
    x, y = pos
    if (min(x, y) < MARGIN_MM or x * units + sheet["reference_length"] > x1 - x0 - margin
            or (y + 4.5) * units > y1 - y0 - margin):
        raise ValueError("Plot reference exceeds frame")


def add(doc, spec):
    """Return the handle of the physical reference line for the native plot check."""
    sheet = spec["sheet"]
    sans = sheet.get("typeface") == "sans"
    body, heading = ("BSA_BODY", "BSA_HEADING") if sans else ("Standard", "Standard")
    factor = _factor(spec)
    margin = MARGIN_MM * factor
    x0, y0, x1, y1 = sheet["window"]
    if x1 - x0 <= 30 * factor or y1 - y0 <= 30 * factor:
        raise ValueError("Window too small for sheet frame")
    doc.layers.new("BSA_DOC_FRAME")
    doc.layers.new("BSA_DOC_REFERENCE")
    model = doc.modelspace()
    frame = [(x0 + margin, y0 + margin), (x1 - margin, y0 + margin),
             (x1 - margin, y1 - margin), (x0 + margin, y1 - margin)]
    model.add_lwpolyline(frame, close=True, dxfattribs={"layer": "BSA_DOC_FRAME"})

    def label(value, where, height, style):
        model.add_text(value, dxfattribs=dict(layer="BSA_DOC_FRAME", insert=where,
                                             height=height * factor, style=style))

    if "title_block" in sheet:
        x, y = sheet["title_block"]["reference_start_mm"]
    else:
        label(sheet["title"], (x0 + 8 * factor, y1 - 11 * factor), 4.25 if sans else 3.25, heading)
        scale = "NTS" if sheet.get("not_to_scale") else "1:" + str(sheet["scale"]) + " | " + spec["units"]
        label(sheet["number"] + " | " + scale, (x0 + 8 * factor, y0 + 8 * factor), 2.5, heading)
        x, y = 8, 16
    start = (x0 + x * factor, y0 + y * factor)
    end = (start[0] + sheet["reference_length"], start[1])
    if end[0] > x1 - margin:
        raise ValueError("Plot reference exceeds frame")
    ref = model.add_line(start, end, dxfattribs={"layer": "BSA_DOC_REFERENCE"})
    length = str(sheet["reference_length"])
    note = length + " mm on paper" if sheet.get("not_to_scale") else "Reference " + length + " " + spec["units"]
    label(note, (start[0], start[1] + 2 * factor), 2.5 if sans else 2.0, body)
    return ref.dxf.handle
