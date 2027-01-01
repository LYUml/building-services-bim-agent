"""Full-size survey coordinates in enlarged HVAC installation plans."""

import itertools
import math

import ezdxf
import shapely as sh

from bsa.field.spaces import polygon
from bsa.roomair import duct_outlines
from bsa.roomair.sheet import source_note
from . import labels, sheet_sets

LAYERS = {
    "S": "H-SUPPLY",
    "R": "H-RETURN",
    "U": "H-UNIT",
    "O": "H-OUTDOOR",
    "T": "P-DRAIN",
}
LINES = {"L": "P-LIQUID", "G": "P-GAS", "C": "P-DRAIN"}
COLS = (525, 562, 645, 702, 759)


def xy(p):
    return [round(1000 * x, 5) for x in p[:2]]


def numbers(keys):
    return [prefix + k[1:] for k in keys for prefix in LAYERS]


def scale_of(bounds):
    x, y, u, v = bounds
    return next(
        (
            s
            for s in (20, 25, 30, 40, 50, 60, 75)
            if u - x <= 466 * s and v - y <= 378 * s
        ),
        None,
    )


def groups(level, items):
    """Minimise page count first, then denominator. A service run stays on one page."""
    keys = tuple(sorted(z["key"] for z in level["rooms"]))
    if not 1 <= len(keys) <= sheet_sets.CAPACITY:
        raise ValueError("Detail sheets follow the service sheet scope")
    footprints = {}
    rooms = {r["key"]: r for r in level["rooms"]}
    for k in keys:
        centres = sh.MultiPoint(
            [xy(items[i]["xyz"]) for i in numbers([k])]
        ).envelope.buffer(1460)
        r = sh.affinity.scale(polygon(rooms[k]), xfact=1000, yfact=1000, origin=(0, 0))
        together = sh.union_all([centres, r])
        # Include the whole room when possible. Keep the installation on a usable
        # scale in an exceptionally large room. All surrounding walls are clipped.
        footprints[k] = (
            together if (scale_of(together.bounds) or 100) <= 50 else centres
        )

    def partitions(rest):
        if not rest:
            yield []
            return
        for size in range(min(3, len(rest)), 0, -1):
            for more in itertools.combinations(rest[1:], size - 1):
                group = (rest[0], *more)
                bounds = sh.total_bounds([footprints[k] for k in group]).tolist()
                scale = scale_of(bounds)
                if scale is None or scale > 50 and size > 1:
                    continue
                for tail in partitions(tuple(k for k in rest if k not in group)):
                    yield [(group, scale, bounds), *tail]

    def cost(option):
        return (
            len(option),
            max(t[1] for t in option),
            sum(t[1] ** 2 for t in option),
            [t[0] for t in option],
        )

    return min(partitions(keys), key=cost)


def schedule(k, items):
    j = k[1:]
    for tag, label in zip(
        numbers([k]),
        ("Supply", "Return", "Indoor unit", "Outdoor unit", "Air break"),
        strict=True,
    ):
        x, y, z = items[tag]["xyz"]
        yield [tag, label, str(round(x * 1000)), str(round(y * 1000)), f"{z:+.3f}"]
    s = items["S" + j]
    r = items["R" + j]
    air = [items[v + j] for v in ("BS", "BR")]
    pipes = [items[v + j] for v in ("L", "G", "C")]
    yield [
        f"{s['selection']}    /    Supply {s['airflow'] / 3.6:g} L/s   D{air[0]['mm']:g}    /    Return {r['airflow'] / 3.6:g} L/s   D{air[1]['mm']:g}"
    ]
    fall = (pipes[2]["start"][2] - pipes[2]["end"][2]) * 1000
    yield [
        f"Liquid {pipes[0]['od_mm']:g}    /    Gas {pipes[1]['od_mm']:g}    /    Drain {pipes[2]['od_mm']:g} OD    /    Fall {fall:.1f} mm"
    ]


def cells(keys, items):
    for i, k in enumerate(keys):
        y = 504 - i * 122
        yield 525, y, k + "    /    " + items["U" + k[1:]]["selection"], True
        for j, row in enumerate(schedule(k, items)):
            for x, content in zip(COLS, row):
                yield x, y - 14 * (j + 1), content, False


def outline(node, length, width):
    x, y = xy(node["xyz"])
    a = node["rotation"] if "rotation" in node else node["angle"]
    u, v = math.cos(a), math.sin(a)
    return [
        [x + length * i * u - width * j * v, y + length * i * v + width * j * u]
        for i, j in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5))
    ]


def _plan_area(x, y, s):
    return sh.box(
        round(x + 19 * s, 5), round(y + 104 * s, 5),
        round(x + 499 * s, 5), round(y + 497 * s, 5),
    )


def drawing(m, overview, keys, scale, bounds, name, spec, items):
    left = (bounds[0] + bounds[2]) / 2 - 259 * scale
    bottom = (bounds[1] + bounds[3]) / 2 - 300 * scale

    def paper(x, y):
        return [round(float(left + x * scale), 5), round(float(bottom + y * scale), 5)]

    def local(pt):
        return (pt[0] - left) / scale, (pt[1] - bottom) / scale

    doc = dict(
        overview,
        entities=[],
        sheet=dict(
            overview["sheet"],
            number=name,
            scale=scale,
            title="MECHANICAL    /    INSTALLATION PLAN",
            window=paper(0, 0) + paper(836, 588),
            reference_length=scale * 50,
        ),
    )
    area = _plan_area(left, bottom, scale)

    def put(kind, layer, **kw):
        eid = "D" + str(len(doc["entities"]) + 1)
        doc["entities"].append(
            dict(
                id=eid,
                kind=kind,
                layer=layer,
                source=m["source"],
                classification="given" if layer.startswith("A-") else "design_target",
                **kw,
            )
        )
        return eid

    def line(x1, y1, x2, y2):
        put("line", "H-GRID", start=paper(x1, y1), end=paper(x2, y2))

    def text(x, y, value, h=3.4, bold=False):
        return put(
            "text",
            "H-NOTE",
            insert=paper(x, y),
            text=value,
            height=h * scale,
            rotation=0,
            **({"emphasis": "bold"} if bold else {}),
        )

    for e in overview["entities"]:
        if not e["layer"].startswith("A-") or e["kind"] != "polyline":
            continue
        path = sh.LineString([*e["points"], e["points"][0]])
        if not area.intersects(path):
            continue
        for part in sh.get_parts(
            path if area.covers(path) else sh.intersection(path, area)
        ):
            if part.length < 0.05:
                continue
            pts = [list(p) for p in part.coords]
            closed = part.is_ring
            put(
                "polyline",
                e["layer"],
                points=pts[:-1] if closed else pts,
                closed=closed,
            )

    sheet = overview["sheet"]["number"]
    for y in [571, 534, 80, 47]:
        line(5, y, 831, y)
    line(513, 80, 513, 571)
    line(638, 5, 638, 47)
    text(
        336,
        576,
        "BUILDING  " + str(m["building"]) + "      /      PLAN  " + sheet,
        3.55,
        True,
    )
    text(677, 576, "ROOM SYSTEMS     /     DETAIL", 3.4, True)
    text(15, 551, "01    Installation plan    /    " + ", ".join(keys), 7.2, True)
    text(
        15,
        539,
        f"Scale  1 : {scale}     /     Survey XY in mm     /     Building lines clipped at view edges     /     See {sheet} for the full floor",
    )
    text(
        15,
        509,
        "Dimensions between supply and return centres. Cross marks supply. Diagonal marks return.",
        3.4,
    )
    line(491, 503, 491, 519)
    line(488, 513, 491, 519)
    line(494, 513, 491, 519)
    text(489, 522, "N", 4, True)
    text(524, 551, "02    Equipment setting out", 6.7, True)
    text(
        524,
        539,
        "Survey coordinates at family origins    /    Levels in m    /    Sizes and OD in mm",
    )
    for x, title in zip(
        COLS, ["Mark", "Function", "X mm", "Y mm", "Level m"], strict=True
    ):
        text(x, 522, title, 3.3, True)
    for x, y, label, bold in cells(keys, items):
        text(x, y, label, 3.55 if bold else 3.35, bold)
    for i in range(len(keys)):
        line(524, 513 - 122 * i, 820, 513 - 122 * i)
    line(513, 144, 831, 144)
    text(524, 129, "03    Site checks", 5.1, True)
    text(
        524, 116, "Confirm wall openings, supports, access and required working space."
    )
    text(
        524, 104, "Verify air break, downstream drain, controls and operating airflow."
    )
    service = "M-" + str(int(sheet[2:]) + 500)
    text(524, 92, "Pipe sections and drain gradients    /    " + service, 3.5, True)
    text(16, 63, "PLAN KEY", 4, True)
    for x, title, ink in [
        (74, "Supply", "H-SUPPLY"),
        (206, "Return", "H-RETURN"),
        (334, "Indoor / outdoor", "H-UNIT"),
        (506, "Refrigerant pair", "P-GAS"),
        (674, "Condensate", "P-DRAIN"),
    ]:
        put("line", ink, start=paper(x, 65), end=paper(x + 19, 65))
        text(x + 24, 63, title, 3.55)
    source, credit = source_note(m)
    text(15, 33, source, 3.55, True)
    text(116, 20, credit, 3.15)
    text(
        116,
        10,
        "Read with the floor plan, section and room performance report. Installation is subject to verification.",
        3.15,
    )
    text(650, 31, "HVAC    /    " + name, 5.72, True)
    text(650, 17, "DESIGN REVIEW    /    SETTING OUT", 3.5, True)

    anchors = {}
    for k in keys:
        j = k[1:]
        for prefix, layer in LINES.items():
            pipe = items[prefix + j]
            put("line", layer, start=xy(pipe["start"]), end=xy(pipe["end"]))
        for prefix in "SR":
            duct = items["B" + prefix + j]
            # Connector enumeration can change across otherwise identical reopens.
            p, q = sorted(xy(t["xyz"]) for t in duct["ports"])
            ux, uy = (q[0] - p[0]) / math.dist(p, q), (q[1] - p[1]) / math.dist(p, q)
            w = duct["mm"] / 2
            put(
                "polyline",
                LAYERS[prefix],
                points=[
                    [x - uy * d, y + ux * d]
                    for (x, y), d in ((p, w), (q, w), (q, -w), (p, -w))
                ],
                closed=True,
            )
        for prefix, layer in LAYERS.items():
            tag = prefix + j
            obj = (
                spec["services"]["equipment"][tag]
                if prefix in "OT"
                else spec["nodes"][tag]
            )
            length, width = [v * 1000 for v in obj["size"][:2]]
            if "diffuser" in obj:
                length = width = obj["diffuser"]["face_mm"]
            pts = outline(items[tag], length, width)
            if not area.covers(sh.Polygon(pts)):
                raise ValueError("Clipped equipment " + tag)
            box = put("polyline", layer, points=pts, closed=True)
            for n in range({"S": 2, "R": 1}.get(prefix, 0)):
                put("line", layer, start=pts[n], end=pts[n + 2])
            x, y = local(xy(items[tag]["xyz"]))
            anchors[text(x - 5.4, y - 1.65, tag, 3.3, True)] = box
        p, q, o = (xy(items[p + j]["xyz"]) for p in "SRO")
        # Aligned DXF dimensions take their text direction from the witness
        # points. A mirrored pair must still read from below or from the right.
        if q < p:
            p, q = q, p
        side = (q[0] - p[0]) * (o[1] - p[1]) - (q[1] - p[1]) * (o[0] - p[0])
        put(
            "dimension",
            "H-DIM",
            p1=p,
            p2=q,
            distance=math.copysign(max(810, 26 * scale), -side),
            text_height=3.4 * scale,
        )
    return labels.place(doc, anchors, dimension_area=area)


def expand(m, levels, plans, spec, items):
    """Keep the overview. Add one true-coordinate detail per group when needed."""
    details = []
    index = {}
    for level, (parent, overview) in zip(levels, plans, strict=True):
        if overview["sheet"]["scale"] <= 50:
            continue
        notes = []
        for keys, scale, bounds in groups(level, items):
            name = f"M-{101 + len(details):03d}"
            if len(details) >= 99:
                raise ValueError("Split this issue into volumes before detail M-200")
            plan = drawing(m, overview, keys, scale, bounds, name, spec, items)
            index[name] = dict(parent=parent, keys=list(keys), scale=scale)
            details.append((name, plan))
            notes.append(name)
        s = overview["sheet"]
        x, y = s["window"][:2]
        overview["entities"].append(
            dict(
                kind="text",
                id="install-plans",
                layer="H-NOTE",
                source=m["source"],
                classification="design_target",
                insert=[x + 524 * s["scale"], y + 192 * s["scale"]],
                text="Installation plans    /    " + ", ".join(notes),
                height=3.5 * s["scale"],
                rotation=0,
                emphasis="bold",
            )
        )
    return details, index


def verify_dimensions(ms, keys, items):
    dims = list(ms.query("DIMENSION"))
    if len(dims) != len(keys):
        raise ValueError("Expected one editable dimension per room")
    for k in keys:
        p, q = sorted(xy(items[i + k[1:]]["xyz"]) for i in ("S", "R"))
        candidates = [
            e
            for e in dims
            if math.dist(e.dxf.defpoint2.vec2, p) < 0.2
            and math.dist(e.dxf.defpoint3.vec2, q) < 0.2
        ]
        if len(candidates) != 1:
            raise ValueError("Dimension witness points or direction " + k)
        e = candidates[0]
        dims.remove(e)
        text = [x for x in e.virtual_entities() if x.dxftype() == "MTEXT"]
        if (
            e.dxf.text not in ("", "<>")
            or abs(e.get_measurement() - math.dist(p, q)) > 0.2
            or len(text) != 1
            or abs(float(text[0].plain_text()) - math.dist(p, q)) > 0.02
            or math.cos(math.radians(text[0].get_rotation())) < -1e-7
        ):
            raise ValueError("Measured dimension text or orientation " + k)


def verify(ms, sheet, entry, items):
    keys = entry["keys"]
    s = entry["scale"]
    if sheet["scale"] != s:
        raise ValueError("Detail scale changed")
    x0, y0 = sheet["window"][:2]
    texts = [
        ((t.dxf.insert.x - x0) / s, (t.dxf.insert.y - y0) / s, t.dxf.text)
        for t in ms.query("TEXT")
    ]
    for x, y, label, _ in cells(keys, items):
        if [t for u, v, t in texts if abs(x - u) < 0.05 and abs(y - v) < 0.05] != [
            label
        ]:
            raise ValueError("Detail schedule " + label)
    verify_dimensions(ms, keys, items)
    labels.installation_dimensions(ms, s, _plan_area(x0, y0, s))
    duct_outlines.verify(ms, keys, items, sheet["number"])
    outlines = [
        (e.dxf.layer, sh.Polygon(e.get_points("xy")))
        for e in ms.query("LWPOLYLINE")
        if e.closed and e.dxf.layer in LAYERS.values()
    ]
    leaders = list(ms.query('LINE[layer=="H-NOTE"]'))
    for tag in numbers(keys):
        p = sh.Point(xy(items[tag]["xyz"]))
        matches = [
            g
            for layer, g in outlines
            if layer == LAYERS[tag[0]] and g.centroid.distance(p) < 0.2
        ]
        if len(matches) != 1:
            raise ValueError("Missing or displaced equipment " + tag)
        boxes = [
            labels.lines_or_box(t)
            for t in ms.query("TEXT")
            if labels.tag(t, sheet) and t.dxf.text == tag
        ]
        if len(boxes) != 1:
            raise ValueError("Missing equipment label " + tag)
        if not matches[0].covers(boxes[0]):
            links = [
                e
                for e in leaders
                if sh.Point(e.dxf.start.vec2).distance(matches[0].boundary) < 0.2
                and sh.Point(e.dxf.end.vec2).distance(boxes[0]) < 1.25 * s
            ]
            if len(links) != 1:
                raise ValueError("Equipment leader no longer identifies " + tag)
            leaders.remove(links[0])
    if leaders:
        raise ValueError("Unmatched detail leader")
    lines = [
        e
        for e in ms.query("LINE")
        if e.dxf.layer in LINES.values() and (e.dxf.start.y - y0) / s > 80
    ]
    if len(lines) != 3 * len(keys):
        raise ValueError("Detail service count")
    for k in keys:
        for prefix, layer in LINES.items():
            pipe = items[prefix + k[1:]]
            if (
                sum(
                    e.dxf.layer == layer
                    and math.dist(e.dxf.start.vec2, xy(pipe["start"])) < 0.2
                    and math.dist(e.dxf.end.vec2, xy(pipe["end"])) < 0.2
                    for e in lines
                )
                != 1
            ):
                raise ValueError("Detail service endpoints " + prefix + k[1:])


def verify_export(path, sheet, entry, items):
    labels.verify_export(path, sheet, numbers(entry["keys"]))
    verify(ezdxf.readfile(path).modelspace(), sheet, entry, items)


TITLE = "Installation plan index"


def fields(name, t):
    return [name, t["parent"], "1 / " + str(t["scale"]), ", ".join(t["keys"])]


def pages(index, page, row, txt, ink):
    keys = sorted(index)
    for start in range(0, len(keys), 15):
        page(
            TITLE,
            "Use the full-floor plan to locate each installation. The detail uses the same survey coordinates. Read levels at family origins.",
        )
        cols = [42, 195, 345, 485]
        row(123, cols, ["Installation plan", "Full floor", "Scale", "Rooms"], True)
        for i, name in enumerate(keys[start : start + 15]):
            row(150 + i * 20, cols, fields(name, index[name]))
        txt(
            37,
            470,
            "Each detail shows supply and return centres, air unit, outdoor unit and air break. Check setting out against the site.",
            10,
            ink,
        )
        txt(
            37,
            493,
            "Dimensions and schedules are compared with the reopened model. Adjacent architectural lines stop at the view boundary.",
        )
        txt(
            37,
            516,
            "See the service sections for pipe lengths and slopes. Check ceiling access, supports and discharge before construction.",
        )


def verify_report(text, index):
    body = " ".join(text.split())
    if TITLE not in body or any(
        body.count(" ".join(fields(k, v))) != 1 for k, v in index.items()
    ):
        raise ValueError("Installation plan index")


def replay(root, manifest, levels, items):
    """Check reopened exports against the physical installation and recorded file digests."""
    from bsa import drawing_document
    from bsa.plant.issue import digest
    from pypdf import PdfReader
    from .revision import load, read

    levels = sheet_sets.paginate(levels)
    sheet_sets.replay(root, manifest, levels)

    index = manifest.get("installation_plans", {})
    if {s["sheet"] for s in manifest["sheets"] if s["sheet"].startswith("M-1")} != set(
        index
    ):
        raise ValueError("Missing installation sheets")
    if not index:
        return
    expected = {}
    for i, level in enumerate(levels, 1):
        parent = f"M-{i:03d}"
        source = load(root, parent + ".json")
        if read(source)["sheet"]["scale"] <= 50:
            continue
        notes = []
        for keys, scale, _ in groups(level, items):
            name = f"M-{101 + len(expected):03d}"
            expected[name] = dict(parent=parent, keys=list(keys), scale=scale)
            notes.append(name)
        overview = ezdxf.readfile(load(root, parent + "/reopened/source-export.dxf"))
        text = [e.dxf.text for e in overview.modelspace().query("TEXT")]
        if text.count("Installation plans    /    " + ", ".join(notes)) != 1:
            raise ValueError("Installation drawing references " + parent)
    if index != expected:
        raise ValueError("Installation plan coverage changed")
    path = load(root, "Performance.pdf")
    if digest(path) != manifest["report_sha256"]:
        raise ValueError("Changed installation report")
    verify_report(" ".join(p.extract_text() for p in PdfReader(path).pages), index)
    for name, entry in index.items():
        source = load(root, name + ".json")
        dwg = load(root, name + "/Drawing.dwg")
        if digest(dwg) != manifest["sha256"][name]:
            raise ValueError("Changed detail DWG " + name)
        try:
            if not drawing_document.verify(source, dwg.parent)["native_reopen_pass"]:
                raise ValueError("Missing native reopen")
            verify_export(
                load(root, name + "/reopened/source-export.dxf"),
                read(source)["sheet"],
                entry,
                items,
            )
        except ValueError as error:
            raise ValueError(name + " / " + str(error)) from error
