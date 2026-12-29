"""Measured longitudinal cuts with optional diagrammatic equipment overlays."""

from ..sheet_templates.canvas import Frame
from .common import arrow, dash, rect


def frame(view, *, width_mm=269):
    left, right = view["room_x_m"]
    bottom, top = view["floor_m"], view["ceiling_m"]
    width = right - left + 0.8
    height = top - bottom
    for scale in (10, 20, 25, 40, 50):
        if width * 1000 <= width_mm * scale and height * 1000 <= 134 * scale:
            return Frame(
                scale,
                (left + right) * 500 - 172 * scale,
                (bottom + top) * 500 - 177 * scale,
                (left - 0.4, bottom, right + 0.4, top),
            )
    raise ValueError("Room exceeds the available A3 section scales")


def _hatch(sheet, x0, y0, x1, y1, source):
    # Clip 45-degree strokes to the cut rectangle. Never hatch openings.
    t = 1.8
    width = x1 - x0
    height = y1 - y0
    while t < width + height:
        a = (x0 + max(0, t - height), y1 - min(height, t))
        b = (x0 + min(t, width), y1 - max(0, t - width))
        if b[0] - a[0] > 0.1:
            sheet.line(a, b, "A-PATT", source)
        t += 2.25


def _context(sheet, view):
    p = sheet.frame.paper
    for item in view["context"]:
        x0, x1 = item["x_m"]
        z0, z1 = item["z_m"]
        a, b = p((x0, z0)), p((x1, z1))
        uid = item["uid"]
        if b[0] - a[0] < 0.01 or b[1] - a[1] < 0.01:
            continue
        if item["reference"]:
            rect(sheet, *a, *b, "A-OPEN", uid, dashed=True)
            sheet.line(a, b, "A-OPEN", uid)
            sheet.line((a[0], b[1]), (b[0], a[1]), "A-OPEN", uid)
        else:
            _hatch(sheet, *a, *b, uid)
            rect(sheet, *a, *b, "A-CUT", uid)


def room_cut(sheet, room):
    v = room.view
    p = sheet.frame.paper
    l, r = v["room_x_m"]
    floor = v["floor_m"]
    top = v["ceiling_m"]
    x0, y0 = p((l, floor))
    x1, y1 = p((r, top))
    _context(sheet, v)
    uid = room.checks["room"]
    for x in (x0, x1):
        dash(sheet, (x, y0), (x, y1), "A-LEVEL", uid)
    sheet.line((x0, y0), (x1, y0), "A-CUT", uid)
    sheet.line((x0, y1), (x1, y1), "A-LEVEL", uid)
    sheet.dim((x0, y0), (x1, y0), -12, source=uid, decimals=0)
    sheet.dim((x0, y0), (x0, y1), x0 - 19, source=uid, decimals=0)
    left = p((v["items"]["intake"]["centre_m"], top))
    right = p((v["items"]["outlet"]["centre_m"], top))
    # One datum, one spacing. Closing the entire chain with rounded
    # segments can contradict the measured overall dimension by 1 mm.
    if left[0] - x0 >= 18:
        sheet.dim((x0, y1), left, 12, source=uid, decimals=0)
    elif x1 - right[0] >= 18:
        sheet.dim(right, (x1, y1), 12, source=uid, decimals=0)
    sheet.dim(left, right, 12, source=uid, decimals=0)
    if x1 - p((0, 0))[0] >= 35:
        sheet.fit_text(
            x1 - 3, y0 + 4, f"ROOM FLOOR   {floor:+.3f} m", 39, 2.25, align="right", source=uid, bold=True
        )
    height = v["items"]["unit"]["z_m"][0]
    x, y = p((v["items"]["outlet"]["x_m"][1], height))
    # The coordination allocations have a common underside. Never imply
    # a continuous false ceiling or a field-measured clear height.
    if any(abs(z["z_m"][0] - height) > 1e-5 for z in (v["items"][k] for k in ("intake", "outlet"))):
        raise ValueError("Show different device undersides on separate cuts")
    sheet.dim((x, y0), (x, y), x - 324, source=v["items"]["outlet"]["uid"], decimals=0)
    return y0, y1


def _casing(sheet, room):
    casing = room.installation["casing"]
    if not casing:
        return
    v = room.view
    part = v["items"]["unit"]
    body = casing["catalogue"]
    a, b = body["depth_mm"] / 2000, body["height_mm"] / 2000
    x, z = part["centre_m"], v["axis_z_m"]
    p = sheet.frame.paper
    left, low = p((x - a, z - b))
    right, high = p((x + a, z + b))
    rect(sheet, left, low, right, high, "M-NODE", part["uid"])
    if right - left > 10 and high - low > 3:
        mid = (low + high) / 2
        arrow(sheet, (left + 3, mid), (right - 3, mid), "M-LEADER", part["uid"], size=2.5)


def _diffuser(sheet, room):
    plate = room.installation["diffuser"]
    if not plate:
        return
    d = plate["catalogue"]
    supply = room.view["items"]["outlet"]
    uid = supply["uid"]
    cx, cy = sheet.frame.paper((supply["centre_m"], supply["z_m"][0]))
    scale = sheet.frame.scale
    half = d["outside_mm"] / (2 * scale)
    neck = d["neck_mm"] / (2 * scale)
    cut = d["opening_mm"] / (2 * scale)
    top = cy + d["above_mm"] / scale
    base = cy - d["open_mm"] / scale
    # Extents only. No invented blades, transitions or manufacturer port geometry.
    sheet.line((cx - half, base), (cx + half, base), "M-SAD", uid)
    for sign in (-1, 1):
        x = cx + sign * neck
        sheet.line((x, top), (x, top - d["neck_length_mm"] / scale), "M-SAD", uid)
        sheet.line((cx + sign * cut, cy), (cx + sign * half, cy), "M-SAD", uid)
        sheet.line((cx + sign * half, cy), (cx + sign * half, base), "M-SAD", uid)
    sheet.line((cx - neck, top), (cx + neck, top), "M-SAD", uid)


def circuit(sheet, room):
    parts = room.view["items"]
    p = sheet.frame.paper
    for key in ("intake", "unit", "outlet", "return_air", "supply"):
        item = parts[key]
        a, b = item["x_m"]
        low, high = item["z_m"]
        x0, y0 = p((a, low))
        x1, y1 = p((b, high))
        source = item["uid"]
        if key in ("return_air", "supply"):
            layer = "M-RAD" if key == "return_air" else "M-SAD"
            rect(sheet, x0, y0, x1, y1, layer, source)
            y = (y0 + y1) / 2
            arrow(sheet, (x0 + 0.2, y), (x1 - 0.2, y), layer, source, size=min(1.7, (x1 - x0) * 0.46))
        else:
            rect(sheet, x0, y0, x1, y1, "M-ENV", source, dashed=True)
    _casing(sheet, room)
    _diffuser(sheet, room)
    y = p((0, parts["unit"]["z_m"][0]))[1]
    for key, label in (("intake", "RETURN"), ("unit", "INDOOR UNIT"), ("outlet", "SUPPLY")):
        item = parts[key]
        uid = item["uid"]
        x = p((item["centre_m"], 0))[0]
        shift = max(0, 18 - (parts["outlet"]["centre_m"] * 1000 / sheet.frame.scale))
        tx = x + shift * {"intake": -1, "unit": 0, "outlet": 1}[key]
        gap = room.installation["diffuser"] if key == "outlet" else None
        start = gap["catalogue"]["open_mm"] / sheet.frame.scale if gap else 0
        sheet.line((x, y - start - 0.6), (tx, y - 10), "M-LEADER", uid)
        sheet.fit_text(tx, y - 15, uid, 16, 2.65, align="center", bold=True, source=uid)
        sheet.fit_text(tx, y - 20.5, label, 17.5, 2.05, minimum=1.82, align="center", source=uid)
