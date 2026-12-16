"""Recover scaled drain details from AutoCAD and measure against native pipe ends."""

import math
from parity import require


def close(a, b):
    return abs(a - b) < 0.001


def verify(docs, source, native, cuts, numbers):
    spans = {}
    for ref, row in cuts.items():
        if row.get("pipe") == "C":
            tag, wall = ref.split("@")
            spans.setdefault(tag, []).append((wall, row))
    elements = {n["mark"]: n for n in native["elements"]}
    rooms = {
        n["number"]: n["level_m"] for n in native["enclosures"] if n["kind"] == "Room"
    }
    checked = {}
    for name, doc in docs.items():
        cad = doc.modelspace()
        require(doc.units == 4, "Section units")
        axes = list(cad.query('LINE[layer=="H-PIPE-AXIS"]'))
        dims = list(cad.query("DIMENSION"))
        curves = list(cad.query('LWPOLYLINE[layer=="H-UNIT" | layer=="A-WALL"]'))
        lines = list(cad.query('LINE[layer=="H-INSUL" | layer=="H-PIPE-C"]'))
        texts = [
            (e.dxf.insert.vec2, " ".join(e.dxf.text.split()))
            for e in cad.query('TEXT[layer=="H-NOTE"]')
        ]
        titles = [t for _, t in texts if t.startswith(name + " / 1 : ")]
        require(
            1 <= len(axes) <= 2 and len(titles) == 1 and len(dims) == len(axes),
            "Section inventory",
        )
        scale = int(titles[0].rsplit(" ", 1)[1])
        require(scale > 0, "Section scale")

        def get(x, y):
            hits = [
                t for pt, t in texts if math.dist(pt, (scale * x, scale * y)) < 0.001
            ]
            require(len(hits) == 1, "Missing section annotation " + name)
            return hits[0]

        for i, line in enumerate(
            sorted(axes, key=lambda segment: -segment.dxf.start.y)
        ):
            top = 512 - 226 * i
            tag = get(578, top - 12).removeprefix("GRAVITY LINE / ")
            require(tag in spans and tag not in checked, "Unexpected drain " + tag)
            start = elements[tag]["axis_m"][0]
            spans[tag].sort(
                key=lambda pair: math.dist(start[:2], pair[1]["centre_m"][:2])
            )
            wall, cut = spans[tag][-1]
            label = f"Wall {wall} / Room {cut['room']}"
            if len(spans[tag]) > 1:
                label = (
                    "Passage / "
                    + " / ".join(r["room"] + " to " + w for w, r in spans[tag])
                    + " / Exit wall scheduled"
                )
            matches = [
                (k, g["drain"])
                for k, g in source["services"].items()
                if g.get("drain", {}).get("C", {}).get("mark") == tag
            ]
            require(len(matches) == 1, "Unassigned drain section")
            unit, cfg = matches[0]
            dest = cfg["target"]
            sheet = "M-" + str(501 + sorted(source["services"]).index(unit))
            require(
                get(16, top - 12) == f"{tag} / {unit} to {dest}"
                and get(16, top - 24) == f"Plan {cut['plan']} / {sheet} / {label}",
                "Section reference " + tag,
            )
            src = source["nodes"][unit]
            el = elements[tag]
            a, b = el["axis_m"]
            run = math.dist(a[:2], b[:2])
            drop = a[2] - b[2]
            p, q = line.dxf.start.vec2, line.dxf.end.vec2
            require(
                drop > 0
                and close(q.x - p.x, 1000 * run)
                and close(p.y - q.y, 1000 * drop)
                and close(math.dist(p, q), el["length_m"] * 1000),
                "Developed section geometry " + tag,
            )
            aligned = [
                d
                for d in dims
                if d.dimtype in (0, 1)
                and d.dxf.text in (None, "", "<>")
                and d.override().get("dimlfac", 1) == 1
                and close(d.get_measurement(), el["length_m"] * 1000)
                and math.dist(p, d.dxf.defpoint2.vec2) < 0.001
                and math.dist(q, d.dxf.defpoint3.vec2) < 0.001
            ]
            require(len(aligned) == 1, "Section aligned dimension " + tag)
            dims.remove(aligned[0])
            radius = el["od_mm"] / 2
            lag = cfg["C"]["insulation_mm"]
            for layer, half in (("H-PIPE-C", radius), ("H-INSUL", radius + lag)):
                if layer == "H-INSUL" and lag == 0:
                    continue
                for sign in (-1, 1):
                    dy = half * sign * el["length_m"] / run
                    hits = [
                        segment
                        for segment in lines
                        if segment.dxf.layer == layer
                        and math.dist(segment.dxf.start.vec2, (p.x, p.y + dy)) < 0.001
                        and math.dist(segment.dxf.end.vec2, (q.x, q.y + dy)) < 0.001
                    ]
                    require(len(hits) == 1, "Drain OD or insulation offset " + tag)
                    lines.remove(hits[0])

            def bounds(layer, x0, y0, x1, y1):
                wanted = {(x0, y0), (x1, y0), (x1, y1), (x0, y1)}
                valid = []
                for poly in curves:
                    if (
                        poly.dxf.layer != layer
                        or not poly.closed
                        or poly.has_arc
                        or len(poly) != 4
                    ):
                        continue
                    pts = list(poly.get_points("xy"))
                    if all(any(math.dist(u, t) < 0.001 for u in pts) for t in wanted):
                        valid.append(poly)
                require(len(valid) == 1, "Section wall or equipment extent " + tag)
                curves.remove(valid[0])

            # Recover the projected cabinet depths from the run direction.
            dx, dy = (b[0] - a[0]) / run, (b[1] - a[1]) / run
            theta = src.get("angle", 0)
            axis = 0 if abs(dx * math.cos(theta) + dy * math.sin(theta)) > 0.5 else 1
            uz = elements[unit]["origin_m"][2]
            offset = 1000 * (uz - a[2])
            h = 500 * src["size"][2]
            bounds(
                "H-UNIT",
                p.x - src["size"][axis] * 1000,
                p.y + offset - h,
                p.x,
                p.y + offset + h,
            )
            h = 500 * cfg["size"][2]
            bounds("H-UNIT", q.x, q.y - h, q.x + cfg["size"][axis] * 1000, q.y + h)
            for _, entry in spans[tag]:
                mid = entry["centre_m"]
                cx = p.x + 1000 * math.dist(a[:2], mid[:2])
                cy = p.y + 1000 * (mid[2] - a[2])
                depth = entry["depth_m"] * 500
                half = entry["opening_m"] * 500
                bounds("A-WALL", cx - depth, (top - 174) * scale, cx + depth, cy - half)
                bounds("A-WALL", cx - depth, cy + half, cx + depth, (top - 40) * scale)
            level = rooms[numbers[cut["room"]]]
            targets = [
                ("Room level", f"{round(level, 9):+.3f} m"),
                ("Inlet centre", f"{round(a[2], 9):+.3f} m"),
                ("Outlet centre", f"{round(b[2], 9):+.3f} m"),
                ("Horizontal run", f"{run * 1000:.1f} mm"),
                ("Fall", f"{drop * 1000:.1f} mm"),
                ("Gradient", f"{drop * 100 / run:.3f}%"),
                ("Pipe OD / insulation", f"{el['od_mm']:g} / {lag:g} mm"),
                ("Wall depth", f"{2 * depth:.1f} mm"),
                ("Square opening", f"{2 * half:.1f} mm"),
                ("Opening centre", f"{round(mid[2], 9):+.3f} m"),
                (
                    "Below indoor unit",
                    f"{1000 * (uz - src['size'][2] / 2 - level):.1f} mm",
                ),
            ]
            for j, (label, value) in enumerate(targets):
                y = top - 33 - 15 * j
                require(
                    get(578, y) == label and get(726, y) == value,
                    "Section schedule " + tag + " " + label,
                )
            checked[tag] = dict(
                sheet=name,
                wall=wall,
                crossings=[w for w, _ in spans[tag]],
                run_m=run,
                drop_mm=1000 * drop,
                pipe_m=el["length_m"],
            )
        require(not curves and not lines and not dims, "Extra section geometry")
    require(checked.keys() == spans.keys(), "Unshown gravity connection")
    return checked
