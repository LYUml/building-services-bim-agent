"""Pair room plans and service sections without dividing an installation.

hilbert_distance adapts distance_from_point and _transpose_to_hilbert_integer
from hilbertcurve by Gabriel Altay (MIT, Copyright (c) 2017 Gabriel Altay).
See hilbertcurve.LICENSE and upstream.json.
"""

from collections import Counter
import math

from bsa.field.spaces import polygon
from .sheet_limits import CAPACITY as CAPACITY


def hilbert_distance(x, y, bits=16):
    if (
        type(bits) is not int
        or not 1 <= bits <= 32
        or any(type(v) is not int or not 0 <= v < 1 << bits for v in (x, y))
    ):
        raise ValueError("Invalid Hilbert cell")
    point = [x, y]
    m = 1 << (bits - 1)
    q = m
    while q > 1:
        p = q - 1
        for i in range(2):
            if point[i] & q:
                point[0] ^= p
            else:
                t = (point[0] ^ point[i]) & p
                point[0] ^= t
                point[i] ^= t
        q >>= 1
    point[1] ^= point[0]
    t = 0
    q = m
    while q > 1:
        if point[1] & q:
            t ^= q - 1
        q >>= 1
    encoded = [format(axis ^ t, f"0{bits}b") for axis in point]
    return int("".join(s[i] for i in range(bits) for s in encoded), 2)


def orders(centres):
    xmin = min(v[0] for v in centres.values())
    ymin = min(v[1] for v in centres.values())
    edge = max(max(x - xmin, y - ymin) for x, y in centres.values())
    grid = (1 << 16) - 1
    scale = grid / edge if edge else 1
    cells = {
        k: (round((x - xmin) * scale), round((y - ymin) * scale))
        for k, (x, y) in centres.items()
    }
    for swap in (False, True):
        pts = {k: (y, x) if swap else (x, y) for k, (x, y) in cells.items()}
        yield sorted(cells, key=lambda k: (pts[k], k))
        for u, v in ((0, 0), (grid, 0), (0, grid), (grid, grid)):
            yield sorted(
                cells, key=lambda k: (hilbert_distance(pts[k][0] ^ u, pts[k][1] ^ v), k)
            )


def groups(rooms):
    """Balance row counts and compare compact groupings at the same sheet count."""
    if not rooms:
        raise ValueError("Empty service floor")
    table = {r["key"]: r for r in rooms}
    if len(table) != len(rooms):
        raise ValueError("Repeated room mark")
    if len(rooms) <= CAPACITY:
        return [rooms]
    boxes = {k: polygon(r).bounds for k, r in table.items()}
    if any(not all(map(math.isfinite, b)) for b in boxes.values()):
        raise ValueError("Missing room extent")
    centres = {k: ((x + a) / 2, (y + b) / 2) for k, (x, y, a, b) in boxes.items()}

    def size(keys):
        ext = [boxes[k] for k in keys]
        w = max(v[2] for v in ext) - min(v[0] for v in ext)
        h = max(v[3] for v in ext) - min(v[1] for v in ext)
        return round(w * w + h * h, 6)

    count = math.ceil(len(rooms) / CAPACITY)

    parents = {k: r.get("zone_key", k) for k, r in table.items()}

    def ordered():
        for order in orders(centres):
            for seq in (order, order[::-1]):
                yield seq
                if len(set(parents.values())) < len(table):
                    # Retain spatial order within a room, then keep its outlets together.
                    rank = {
                        p: i
                        for i, p in enumerate(dict.fromkeys(parents[k] for k in seq))
                    }
                    yield sorted(seq, key=lambda k: rank[parents[k]])

    def candidates():
        breaks = [round(len(rooms) * i / count) for i in range(count + 1)]
        for seq in ordered():
            sets = [tuple(sorted(seq[a:b])) for a, b in zip(breaks, breaks[1:])]
            spans = [size(v) for v in sets]
            visits = sum(len({parents[k] for k in v}) for v in sets)
            yield visits, max(spans), sum(spans), sorted(sets)

    _, _, _, best = min(candidates())
    return [[table[key] for key in keys] for keys in best]


def paginate(levels):
    """Keep source levels intact for simulation and modelling."""
    pages = []
    seen = set()
    for i, floor in enumerate(levels, 1):
        parts = groups(floor["rooms"])
        for n, rooms in enumerate(parts, 1):
            ids = [r["key"] for r in rooms]
            if seen.intersection(ids):
                raise ValueError("Repeated room mark")
            seen.update(ids)
            if len(parts) == 1:
                pages.append(
                    floor if len(pages) == i - 1 else dict(floor, source_level=i)
                )
            else:
                pages.append(
                    dict(
                        floor,
                        rooms=rooms,
                        source_level=i,
                        sheet_part=f"Part {n} of {len(parts)}",
                        floor_count=len(floor["rooms"]),
                    )
                )
    if len(pages) > 99:
        raise ValueError("Room plan exceeds available M-001 through M-099 numbers")
    return pages


def index(pages):
    if not any("sheet_part" in v for v in pages):
        return {}
    return {
        f"M-{i:03d}": dict(
            service=f"M-{i + 500:03d}",
            floor=lv["id"],
            part=lv.get("sheet_part", "Full"),
            keys=[r["key"] for r in lv["rooms"]],
        )
        for i, lv in enumerate(pages, 1)
    }


def title(lv):
    if not lv.get("sheet_part"):
        return ""
    return (
        "    /    "
        + lv["sheet_part"]
        + "    /    "
        + str(len(lv["rooms"]))
        + " of "
        + str(lv["floor_count"])
        + (" circuits" if "zone_key" in lv["rooms"][0] else " rooms")
    )


def fields(k, t):
    return [k, t["service"], t["floor"], t["part"], ", ".join(t["keys"])]


def register(table, page, row):
    keys = list(table)
    for start in range(0, len(keys), 15):
        page(
            "Room plans and service sections",
            "Match room marks across this floor plan, its corresponding pipe sections and the installation details.",
        )
        cols = [42, 142, 257, 400, 520]
        row(
            127,
            cols,
            ["Plan", "Sections", "Source floor", "Coverage", "Systems shown"],
            True,
        )
        for i, k in enumerate(keys[start : start + 15]):
            row(156 + 23 * i, cols, fields(k, table[k]))


def verify_report(text, table):
    body = " ".join(text.split())
    if any(body.count(" ".join(fields(k, t))) != 1 for k, t in table.items()):
        raise ValueError("Room drawing coverage differs from the report")


def verify_rows(cells, rooms, service):
    """Use the physical row anchor in millimetres, not a text search on the sheet."""
    keys = [r["key"] for r in rooms]
    actual = Counter()
    outdoor = Counter()
    for x, y, text in cells:
        if abs(x - (472 if service else 524)) > 0.05:
            continue
        if service and text.startswith("O"):
            pos = (521 - y) / 16
            i = round(pos)
            if 1 <= i <= CAPACITY and abs(i - pos) < 0.003:
                outdoor[i, text] += 1
        pos = ((372 if service else 522) - y) / (16 if service else 14)
        i = round(pos)
        if 1 <= i <= CAPACITY and abs(i - pos) < 0.003 and text.startswith("Z"):
            actual[i, text] += 1
    if actual != Counter(enumerate(keys, 1)):
        raise ValueError("Reopened room schedule coverage")
    if service and outdoor != Counter((i, "O" + k[1:]) for i, k in enumerate(keys, 1)):
        raise ValueError("Reopened outdoor unit schedule coverage")


def verify_export(path, sheet, lv, service):
    import ezdxf

    x, y = sheet["window"][:2]
    f = sheet["scale"]
    cells = [
        ((t.dxf.insert.x - x) / f, (t.dxf.insert.y - y) / f, t.dxf.text)
        for t in ezdxf.readfile(path).modelspace().query("TEXT")
    ]
    verify_rows(cells, lv["rooms"], service)
    expected = title(lv)
    if expected and sum(t.endswith(expected) for _, _, t in cells) != 1:
        raise ValueError("Missing drawing part reference")
    if not service:
        link = "See M-%03d for service sections" % (500 + int(sheet["number"][2:]))
        if sum(link in t for _, _, t in cells) != 1:
            raise ValueError("Changed service sheet reference")


def replay(root, manifest, pages):
    """Build the page index from the saved architecture and read every plotted pair."""
    from pypdf import PdfReader
    from bsa import drawing_document
    from bsa.issue_files import digest
    from .revision import load, read

    expected = index(pages)
    if manifest.get("drawing_sets", {}) != expected:
        raise ValueError("Changed drawing set coverage")
    if not expected:
        return
    actual = Counter(
        item["sheet"]
        for item in manifest["sheets"]
        if not item["sheet"].startswith("M-1")
        and not ("balanced_ventilation" in manifest and item["sheet"].startswith("M-3"))
    )
    wanted = Counter(name for k, p in expected.items() for name in (k, p["service"]))
    if "system_schematics" in manifest:
        register = manifest["system_schematics"]
        if not isinstance(register, dict) or set(register) != {
            key for part in expected.values() for key in part["keys"]
        }:
            raise ValueError("Incomplete schematic membership")
        diagrams = set(register.values())
        if diagrams != {f"M-{i + 201}" for i in range(len(diagrams))}:
            raise ValueError("Unexpected schematic numbering")
        wanted.update(diagrams)
    if actual != wanted:
        raise ValueError("Missing or duplicated plan or service sheet")
    report = load(root, "Performance.pdf")
    if digest(report) != manifest["report_sha256"]:
        raise ValueError("Changed room plan register")
    verify_report(" ".join(p.extract_text() for p in PdfReader(report).pages), expected)
    for (key, pair), lv in zip(expected.items(), pages, strict=True):
        for name in (key, pair["service"]):
            source = load(root, name + ".json")
            dwg = load(root, name + "/Drawing.dwg")
            sheet = read(source)["sheet"]
            if (
                sheet["number"] != name
                or digest(dwg) != manifest["sha256"][name]
                or not drawing_document.verify(source, dwg.parent)["native_reopen_pass"]
            ):
                raise ValueError("Changed room drawing " + name)
            verify_export(
                load(root, name + "/reopened/source-export.dxf"),
                sheet,
                lv,
                name == pair["service"],
            )
