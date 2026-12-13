"""Additional read-only cross-checks. No score changes and no host writes."""

import json
import math
import hashlib
from collections import Counter
import ezdxf
import pymupdf
import shapely as sh


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def independently_inspect(m, d):
    r = read(d / "reopened.json")
    objects = r["items"]
    doc = read(d / "issue.json")
    src = doc["sha256"]
    assert doc["revit_exit"] == 0
    assert sha(d / "Air.rvt") == src["Revit"]
    assert sha(d / "Performance.pdf") == doc["report_sha256"]
    assert sha(d / "plan.json") == src["Proposal"]
    assert all(
        v in r["fields"] for v in ("Mark", "System Name", "Diameter", "Flow", "Length")
    )
    with pymupdf.open(d / "Performance.pdf") as pdf:
        text = " ".join(p.get_text() for p in pdf)
        assert len(pdf) == doc["pages"]
        assert all(x in text for x in src.values())
        assert all(
            all(p.rect.contains(word[:4]) for word in p.get_text("words")) for p in pdf
        )
    area = sh.Polygon(m["outline"])
    assert abs(objects["AHU"]["xyz"][2] - m["height_m"] - 1.65) < 0.001
    dirs = {}
    terminals = 0
    lengths = 0.0
    for mark, item in objects.items():
        if item["category"] == "Ducts":
            assert mark in text
            p, q = item["ports"]
            assert abs(math.dist(p["xyz"], q["xyz"]) - item["m"]) < 1e-5
            assert (
                p["direction"] != q["direction"] and p["connected"] and q["connected"]
            )
            lengths += item["m"]
            vec = tuple(
                [
                    n
                    for n, (x, y) in enumerate(zip(p["xyz"], q["xyz"]))
                    if abs(x - y) > 0.0001
                ]
            )
            assert len(vec) == 1
            dirs[mark] = vec[0]
            assert vec[0] == (
                2 if mark.startswith("V") else 1 if mark.startswith("B") else 0
            )
        elif item["category"] == "Duct Fittings":
            # Both systems must conserve flow at the actual Revit fitting.
            assert (
                abs(
                    sum(
                        v["flow"] * (1 if v["direction"] == "In" else -1)
                        for v in item["ports"]
                    )
                )
                < 0.1
            )
        elif item["category"] == "Air Terminals":
            assert area.contains(sh.Point(item["xyz"][:2]))
            terminals += 1
    products = []
    for i in range(1, m["storeys"] + 1):
        name = "M-%03d" % i
        folder = d / name
        cad = read(folder / "drawing-result.json")
        assert cad["native_reopen_pass"] and cad["dwg_sha256"] == src[name] == sha(
            folder / "Drawing.dwg"
        )
        assert sha(folder / "Drawing.pdf") == cad["plot"]["pdf_sha256"]
        assert (
            cad["plot"]["pdf_reference_pass"]
            and abs(cad["plot"]["reference_measured_mm"] - 50) < 0.1
        )
        assert sha(folder / "reopened/source-export.dxf") == cad["native_export_sha256"]
        ms = ezdxf.readfile(folder / "reopened/source-export.dxf").modelspace()
        actual = [e.get_measurement() for e in ms.query("DIMENSION")]
        extents_delta = []
        for width in (area.bounds[2] - area.bounds[0], area.bounds[3] - area.bounds[1]):
            extents_delta.append(round(min(abs(z - 1000 * width) for z in actual), 4))
        labels = [
            (" ".join(t.dxf.text.split()), t.dxf.insert.x, t.dxf.insert.y)
            for t in ms.query("TEXT")
        ]
        shapes = [
            sh.Polygon(e.get_points("xy"))
            for e in ms.query("LWPOLYLINE")
            if e.dxf.layer == "H-EQUIP"
        ]
        scale = cad["plot"]["scale_denominator"]
        for mark, item in objects.items():
            if item["category"] != "Air Terminals" or int(mark[1]) != i:
                continue
            x, y = [v * 1000 for v in item["xyz"][:2]]
            assert any(
                abs(box.area - 640000) < 1
                and box.centroid.distance(sh.Point(x, y)) < 0.01
                for box in shapes
            )
            terminal = item["ports"][0]
            a = "D%.0f / %.0f" % (terminal["mm"], terminal["flow"])
            assert any(
                t == mark and abs(u - x) <= 6 * scale and (v - y) * y > 0
                for t, u, v in labels
            )
            assert any(
                t == a
                and abs(u - x) <= 16 * scale
                and (v - y) * y > 0
                and abs(v - y) <= 400 + 14 * scale
                for t, u, v in labels
            )
        products.append(
            dict(
                sheet=name,
                dimensions=len(actual),
                extents_delta_mm=extents_delta,
                scale=scale,
                control_mm=cad["plot"]["reference_measured_mm"],
            )
        )
    return dict(
        terminals=terminals,
        ducts=len(dirs),
        cut_m=round(lengths, 4),
        sheets=products,
        alerts=dict(Counter(r["warnings"] + [q["message"] for q in r["alerts"]])),
    )
