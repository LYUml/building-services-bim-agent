"""Replay two native court issues and independently count the column-shadowed points."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

import ezdxf
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "independent-hvac"))
import ports  # noqa: E402


def require(flag, field):
    if not flag:
        raise ValueError("Column regression failed at " + field)


def read(f):
    return json.loads(f.read_bytes())


def digest(f):
    return sha256(f.read_bytes()).hexdigest()


def shadow(x0, y0, x1, y1):
    """Clip this ray to both interior slabs of the known square column."""
    start, end = 0, 1
    for a, b, lo, hi in ((x0, x1, 2.36, 2.84), (y0, y1, 1.78, 2.26)):
        if abs(a - b) < 1e-10:
            if not lo < a < hi:
                return False
        else:
            left, right = sorted(((lo - a) / (b - a), (hi - a) / (b - a)))
            start = max(left, start)
            end = min(right, end)
    return end > start + 1e-8


def count(supplies):
    # 5.2 x 4.4 m court room. Independent interpolation on F125, 8 in.
    points = [(0.06 + 0.12 * i, 0.06 + 0.12 * j) for i in range(43) for j in range(37)]
    clear = [(x, y) for x, y in points if not (2.36 <= x <= 2.84 and 1.78 <= y <= 2.26)]
    reach = []
    for item in supplies:
        cfm = item["connectors"][0]["flow_m3h"] / 3.6 / 0.4719474432
        require(140 <= cfm <= 175, "interpolation range")
        radius = (6 + (cfm - 140) / 35) * 0.3048
        reach.append((item["origin_m"][:2], radius))
    hits = sum(
        any(math.dist(xy, p) <= r and not shadow(*xy, *p) for xy, r in reach)
        for p in clear
    )
    return hits, len(clear)


def inspect(folder, changed):
    issue = folder / "issue"
    audit = folder / "read"
    result = read(issue / "issue.json")
    files = result["sha256"]
    for key, p in [
        ("Model", folder / "Court.ifc"),
        ("Brief", folder / "brief.json"),
        ("Proposal", issue / "plan.json"),
        ("Revit", issue / "Air.rvt"),
        ("M-101", issue / "M-101/Drawing.dwg"),
        ("M-501", issue / "M-501/Drawing.dwg"),
        ("Duties", issue / "performance.json"),
        ("Readback", issue / "reopened.json"),
    ]:
        require(digest(p) == files[key], key)
    require(
        read(issue / "plan.json") == read(folder / "proposal.json"), "design source"
    )
    doc = issue / "Performance.pdf"
    require(digest(doc) == result["report_sha256"], "report")
    plots = sorted(issue.glob("M-*/Drawing.dwg"))
    evidence = ports.summary(ports.verify(audit, issue / "Air.rvt", plots))
    require(
        evidence["status"] == "pass" and evidence["linear_dimensions"] == 8,
        "native issue",
    )
    required = 1026 if changed else 972
    require(
        evidence["flow_m3h"] == {"SupplyAir": required, "ReturnAir": required},
        "whole floor",
    )
    require(
        evidence["connections"] == (32 if changed else 24)
        and evidence["terminal_paths"] == (6 if changed else 4),
        "paths",
    )
    capture = read(audit / "reopen.json")
    require(
        not any(
            capture["model"][k]
            for k in (
                "warnings",
                "open_ports",
                "continuity_faults",
                "continuity_holds",
                "straight_overlaps",
                "skipped_runs",
                "revit_exit_code",
            )
        ),
        "native exceptions",
    )
    native = {e["mark"]: e for e in read(audit / "services.json")["elements"]}
    sheet = ezdxf.readfile(audit / capture["sheets"][0]["export"]).modelspace()

    def centre(poly):
        corners = list(poly.vertices())
        return tuple(round(sum(values) / len(corners), 4) for values in zip(*corners))

    centres = {centre(p) for p in sheet.query("LWPOLYLINE") if p.dxf.layer == "H-UNIT"}
    note = [
        (t.dxf.insert.x, t.dxf.insert.y, t.dxf.text)
        for t in sheet.query("TEXT")
        if t.dxf.layer == "H-NOTE"
    ]
    rows = read(issue / "performance.json")["banks"]
    for suffix in ["001A", "001B", "002A"] if changed else ["001A", "002A"]:
        revised = changed and suffix != "002A"
        q, mm = (270, 203.2) if revised else (486, 254)
        ((x, y, mark),) = [v for v in note if v[2] == suffix]
        schedule = [text for a, c, text in sorted(note) if abs(c - y) < 0.01 and a > x]
        require(
            schedule[1:4] == ["OMNI8" if revised else "OMNI10", str(q), "%g" % mm],
            "schedule " + mark,
        )
        for prefix in "SE":
            key = prefix + mark
            terminal = native[key]
            (connector,) = terminal["connectors"]
            require(
                abs(connector["flow_m3h"] - q) < 0.01
                and abs(connector["diameter_mm"] - mm) < 0.01,
                "terminal " + key,
            )
            require(
                tuple(round(c * 1000, 4) for c in terminal["origin_m"][:2]) in centres
                and sum(t == key for _, _, t in note) == 1,
                "DWG symbol " + key,
            )
    if changed:
        hits, n = count([native["S001A"], native["S001B"]])
        record = rows[0]["rooms"]["Z001"]
        observed = record["column_check"]["native"]
        require(
            (hits, n) == (1304, 1575) == (observed["covered"], observed["total"]),
            "visibility",
        )
        require(
            hits / n >= read(folder / "brief.json")["limits"]["minimum_coverage"],
            "coverage",
        )
        text = " ".join(page.extract_text() for page in PdfReader(doc).pages)
        require(
            all(v in text for v in ("1304 of 1575", "77.02%", "82.79%", "2 x OMNI8")),
            "report change",
        )
        require(
            len([e for e in sheet.query("LINE") if e.dxf.layer == "A-WALL"]) == 7,
            "column hatch",
        )
    return rows, dict(
        model=files["Revit"],
        duct_m=evidence["duct_m"],
        flow_m3h=required,
        connections=evidence["connections"],
        paths=evidence["terminal_paths"],
        pressure_pa=[rows[0]["performance"]["sides"][s]["required_pa"] for s in "SE"],
        fan_w=sum(sum(v["performance"]["plant"]["fan_electric_kw"]) for v in rows)
        * 1000,
    )


def verify(d):
    require(
        digest(d / "open/brief.json") == digest(d / "column/brief.json"), "same brief"
    )
    initial, before = inspect(d / "open", False)
    changed, after = inspect(d / "column", True)
    require(initial[1] == changed[1], "unaffected network")
    require(
        initial[0]["rooms"]["Z001"]["count"] == 1
        and changed[0]["rooms"]["Z001"]["count"] == 2,
        "outlet revision",
    )
    return dict(
        before=before, after=after, grid=[1304, 1575], actual_airflow_verified=False
    )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(verify(parser.parse_args().folder.resolve()), indent=2))
