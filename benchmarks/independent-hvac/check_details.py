"""Independent installation check for split issues. Read exported geometry only."""

import json
import math
import sys
from collections import Counter
from pathlib import Path

import ezdxf
from pypdf import PdfReader

from check_program import read, require, sha


def check_air(ms, keys, items, name):
    """Measure opposite end edges on exported loops without the authoring code."""
    sizes = {}
    for code, layer in (("S", "H-SUPPLY"), ("R", "H-RETURN")):
        table = ms.doc.layers
        require(layer in table, name + " " + layer)
        state = table.get(layer)
        require(
            state.is_on() and not state.is_frozen() and state.dxf.plot,
            name + " hidden " + layer,
        )
        faces = []
        for e in ms.query("LWPOLYLINE"):
            if e.dxf.layer.upper() != layer:
                continue
            p = list(e.vertices_in_wcs())
            require(
                e.closed
                and not (e.dxf.invisible or e.has_width or e.has_arc)
                and len(p) == 4
                and all(abs(t.z) < 0.2 for t in p),
                name + " straight closed " + layer,
            )
            points = [t.vec2 for t in p]
            edges = [b - a for a, b in zip(points, points[1:] + points[:1])]
            turns = [u.det(v) for u, v in zip(edges, edges[1:] + edges[:1])]
            require(min(turns) > 0 or max(turns) < 0, name + " convex " + layer)
            faces.append([(a + v / 2, v) for a, v in zip(points, edges)])
        require(len(faces) == 2 * len(keys), name + " count " + layer)
        for key in keys:
            tag = code + key[1:]
            mark = "B" + tag
            duct = items[mark]
            require(len(duct["ports"]) == 2, name + " " + mark + " connector count")
            p, q = [tuple(1000 * t for t in port["xyz"]) for port in duct["ports"]]
            span = math.dist(p[:2], q[:2])
            require(
                abs(p[2] - q[2]) < 0.2
                and span > 0
                and abs(span - duct["m"] * 1000) < 0.2
                and duct["mm"] > 0
                and all(abs(port["mm"] - duct["mm"]) < 0.2 for port in duct["ports"]),
                name + " physical " + mark,
            )
            matches = [
                (i, j)
                for i, face in enumerate(faces)
                for j in range(4)
                if math.dist(face[j][0], p[:2]) < 0.2
                and math.dist(face[j - 2][0], q[:2]) < 0.2
            ]
            require(len(matches) == 1, name + " endpoints " + mark)
            i, j = matches[0]
            face = faces.pop(i)
            axis = (face[j - 2][0] - face[j][0]).normalize()
            require(
                all(
                    abs(face[t][1].magnitude - duct["mm"]) < 0.2
                    and abs(face[t][1].dot(axis)) < 0.2
                    for t in (j, j - 2)
                )
                and all(abs(face[t][1].magnitude - span) < 0.2 for t in (j - 1, j - 3)),
                name + " size " + mark,
            )
            sizes[mark] = round(face[j][1].magnitude, 4)
        for key in keys:
            tag = code + key[1:]
            center = [1000 * t for t in items[tag]["xyz"][:2]]
            hits = [
                i
                for i, f in enumerate(faces)
                if math.dist((f[0][0] + f[2][0]) / 2, center) < 0.2
            ]
            require(len(hits) == 1, name + " terminal " + tag)
            faces.pop(hits[0])
    return sizes


def review_detail(d, sheet, entry, items):
    name = sheet["sheet"]
    paper = read(d / (name + ".json"))["sheet"]
    x, y = paper["window"][:2]
    scale = entry["scale"]
    require(scale == paper["scale"] and scale <= 50, "detail scale")
    folder = d / name
    path = folder / "reopened/source-export.dxf"
    receipt = read(folder / "drawing-result.json")
    require(sha(path) == receipt["native_export_sha256"], name + " readback")
    ms = ezdxf.readfile(path).modelspace()
    fields = {}
    tags = []
    for t in ms.query("TEXT"):
        u = round((t.dxf.insert.x - x) / scale, 2)
        v = round((t.dxf.insert.y - y) / scale, 2)
        require((u, v) not in fields, "duplicate text")
        fields[u, v] = t.dxf.text
        if (
            u < 513
            and t.dxf.layer == "H-NOTE"
            and t.dxf.text[:1] in "RSUTO"
            and t.dxf.text[1:].isdigit()
        ):
            tags.append(t.dxf.text)
    dims = list(ms.query("DIMENSION"))
    lengths = {}
    keys = entry["keys"]
    require(
        sorted(tags) == sorted(p + z[1:] for z in keys for p in "SRUOT"),
        "mark inventory",
    )
    for i, k in enumerate(keys):
        j = k[1:]
        y0 = 504 - i * 122
        require(
            fields[525, y0] == k + "    /    " + items["U" + j]["selection"],
            "unit pair",
        )
        for index, prefix in enumerate("SRUOT", 1):
            key = prefix + j
            a, b, c = items[key]["xyz"]
            row = y0 - 14 * index
            require(
                [fields[col, row] for col in (525, 645, 702, 759)]
                == [key, str(round(1000 * a)), str(round(1000 * b)), f"{c:+.3f}"],
                "coordinates " + key,
            )
        air = fields[525, y0 - 84].split()
        for index, prefix in enumerate("SR"):
            require(
                air[index * 5 + 2] == ("Supply", "Return")[index]
                and float(air[index * 5 + 3])
                == round(items[prefix + j]["airflow"] / 3.6, 4)
                and air[index * 5 + 5] == f"D{items['B' + prefix + j]['mm']:g}",
                "Diffuser airflow or diameter " + name + " " + prefix + j,
            )
        # Snap only the ordering key to the drawing grid. A vertical dimension
        # can have unequal X values after a round trip through internal feet.
        p, q = sorted(
            [[1000 * v for v in items[prefix + j]["xyz"][:2]] for prefix in "SR"],
            key=lambda v: (round(v[0], 5), round(v[1], 5)),
        )
        candidates = [
            a
            for a in dims
            if math.dist(a.dxf.defpoint2.vec2, p) < 0.2
            and math.dist(a.dxf.defpoint3.vec2, q) < 0.2
        ]
        require(len(candidates) == 1, "dimension endpoints")
        dim = candidates[0]
        dims.remove(dim)
        (label,) = [t for t in dim.virtual_entities() if t.dxftype() == "MTEXT"]
        span = math.dist(p, q)
        require(
            abs(float(label.plain_text()) - span) < 0.02
            and -90.0001 < math.remainder(label.get_rotation(), 360) < 90.0001
            and dim.dxf.text == "<>",
            "dimension appearance",
        )
        lengths[k] = round(span, 2)
        for prefix, layer in (("G", "P-GAS"), ("L", "P-LIQUID"), ("C", "P-DRAIN")):
            pipe = items[prefix + j]
            require(
                sum(
                    t.dxf.layer == layer
                    and all(
                        math.dist(
                            t.dxf.get(key).vec2, [1000 * v for v in pipe[key][:2]]
                        )
                        < 0.2
                        for key in ("start", "end")
                    )
                    for t in ms.query("LINE")
                )
                == 1,
                "pipe projection " + prefix + j,
            )
    require(not dims, "extra dimensions")
    return dict(
        sheet=name,
        scale=scale,
        supply_return_mm=lengths,
        branch_mm=check_air(ms, keys, items, name),
        marks=len(tags),
        editable=len(ms),
        dwg_sha256=sha(folder / "Drawing.dwg"),
        plot_sha256=sha(folder / "Drawing.pdf"),
    )


def related_sheets(d, info, items, index):
    """Locate the actual diameter cells on the parent plans and system diagrams."""
    from check_split_schematic import inventory

    parts, _, _ = inventory(d)
    diagrams = info["system_schematics"]
    require(
        set(diagrams) == {k for q in index.values() for k in q["keys"]},
        "Drawing circuits",
    )
    tables = {}

    def words(code):
        if code not in tables:
            sheet = read(d / (code + ".json"))["sheet"]
            x, y = sheet["window"][:2]
            path = d / code / "reopened/source-export.dxf"
            require(
                sha(path)
                == read(d / code / "drawing-result.json")["native_export_sha256"],
                "Export " + code,
            )
            tables[code] = [
                (
                    round((t.dxf.insert.x - x) / sheet["scale"], 2),
                    round((t.dxf.insert.y - y) / sheet["scale"], 2),
                    " ".join(t.dxf.text.split()),
                )
                for t in ezdxf.readfile(path).modelspace().query("TEXT")
            ]
        return tables[code]

    for q in index.values():
        plan = words(q["parent"])
        for k in q["keys"]:
            diagram = words(diagrams[k])
            (row,) = [y for x, y, v in plan if x == 524 and y > 340 and v == k]
            for code in ("BR", "BS"):
                mark = code + k[1:]
                element = parts[mark]
                size = element["diameter_mm"]
                require(
                    items[mark]["uid"] == element["unique_id"]
                    and abs(items[mark]["mm"] - size) < 0.001,
                    "Reopened size " + mark,
                )
                require(
                    [s for _, _, s in diagram if s.startswith(mark + " ")]
                    == [f"{mark} D{size:g}"],
                    "Diagram diameter " + mark,
                )
                if code == "BS":
                    require(
                        [s for x, y, s in plan if (x, y) == (758, row)]
                        == [f"{size:g}"],
                        "Plan diameter " + mark,
                    )


def check(d):
    info = read(d / "issue.json")
    native = read(d / "reopened.json")
    model = read(d / "inputs/building.json")
    require(
        not info["host_warnings"]
        and info["revit_exit"] == 0
        and sha(d / "Air.rvt") == info["sha256"]["Revit"]
        and sha(d / "reopened.json") == info["sha256"]["Readback"],
        "native",
    )
    air, pipe = native["items"], native["services"]["items"]
    shared = set(air) & set(pipe)
    zones = {z["key"] for z in model["zones"]}
    circuit_map = info.get("service_zones", {z: z for z in zones})
    require(set(circuit_map.values()) == zones, "Source zones")
    require(
        shared == {"U" + k[1:] for k in circuit_map}
        and all(air[k]["uid"] == pipe[k]["uid"] for k in shared),
        "air and pipe equipment identity",
    )
    items = {**pipe, **air}
    index = info["installation_plans"]
    keys = [k for e in index.values() for k in e["keys"]]
    require(
        Counter(keys) == Counter(circuit_map.keys()),
        "installation coverage",
    )
    pdf = d / "Performance.pdf"
    require(sha(pdf) == info["report_sha256"], "report")
    body = " ".join(" ".join(p.extract_text() for p in PdfReader(pdf).pages).split())
    details = []
    plans = {}
    for entry in index.values():
        plans.setdefault(entry["parent"], []).extend(entry["keys"])
    overviews = {}
    for t in info["sheets"]:
        name = t["sheet"]
        folder = d / name
        require(
            t["reopened"]
            and t["plot"]["dwg_unchanged"]
            and t["plot"]["pdf_reference_pass"]
            and sha(folder / "Drawing.dwg") == info["sha256"][name]
            and sha(folder / "Drawing.pdf") == t["plot"]["pdf_sha256"]
            and info["sha256"][name] in body,
            name + " fingerprints",
        )
        if name in index:
            entry = index[name]
            require(
                f"{name} {entry['parent']} 1 / {entry['scale']} "
                + ", ".join(entry["keys"])
                in body,
                "report index",
            )
            details.append(review_detail(d, t, entry, items))
        if name in plans:
            path = folder / "reopened/source-export.dxf"
            receipt = read(folder / "drawing-result.json")
            require(sha(path) == receipt["native_export_sha256"], name + " readback")
            overviews[name] = check_air(
                ezdxf.readfile(path).modelspace(), plans[name], items, name
            )
    require(len(details) == len(index), "sheet count")
    require(overviews.keys() == plans.keys(), "overview count")
    if "system_schematics" in info:
        related_sheets(d, info, items, index)
    return dict(
        rooms=len(zones),
        circuits=len(keys),
        sheets=len(info["sheets"]),
        detail=details,
        overview_branch_mm=overviews,
        revit_exit=info["revit_exit"],
        revit_sha256=info["sha256"]["Revit"],
        report_sha256=info["report_sha256"],
        occurrence=info["coordination"]["occurrence"],
        construction_approved=info["construction_approved"],
    )


def verify(root):
    results = {n: check(root / n / "issued") for n in ("523", "2925", "1050")}
    return dict(
        scope="Existing development cases. Installation plan regression only.",
        results=results,
    )


if __name__ == "__main__":
    path = Path(sys.argv[1])
    print(
        json.dumps(
            check(path) if (path / "issue.json").is_file() else verify(path),
            indent=2,
            allow_nan=False,
        )
    )
