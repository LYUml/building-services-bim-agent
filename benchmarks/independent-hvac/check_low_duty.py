"""Independent KIT room 201 replay. Inputs are the preserved project folders."""

import json
import math
from pathlib import Path
import sys

import ezdxf
from pypdf import PdfReader

from check_panels import changed, close, interpolate, physical, replay, unchanged_energy
from check_program import read, require


def try_panel(folder, table):
    items = physical(folder)
    term = items["S003"]
    x, y, z = term["xyz"]
    u, v, _ = items["R003"]["xyz"]
    spacing = math.hypot(x - u, y - v)
    close(spacing, 1.72)
    close(term["airflow"], 522)
    (port,) = term["ports"]
    require(
        term["writable_flow"] and port["owners"] == ["BS003"] and port["connected"],
        "editable supply",
    )
    close(port["mm"], 254)
    grid = [(0.36 + 0.12 * i, 2.36 + 0.12 * j) for i in range(47) for j in range(37)]

    def trial(radius, offset):
        src = (x + offset * (y - v) / spacing, y - offset * (x - u) / spacing)
        return sum(
            round(math.dist(src, pt), 6) <= round(radius, 6) for pt in grid
        ) / len(grid)

    def base(q):
        velocity = q / 1000 / (math.pi * 0.127**2)
        return (
            (1.6 + 0.023 * 0.30 / 0.254) * 0.6 * velocity**2
            + 5 * (q / 145) ** 2
            + interpolate(table, q)[1]
        )

    trim = 30.04 - base(145)
    air = read(folder / "issued/services.json")["rooms"]["Z003"]["air"]
    close(trim, air["trim_pa"])
    close(base(145), air["path_pa"])
    results = {}
    for label, q0, p0, p1, extra in [
        ("clean", 120, 21.98, 18.49, 0),
        ("loaded", 110, 28.13, 25.21, 10),
    ]:

        def residual(q):
            return (
                p0
                + (q - q0) * (p1 - p0) / 5
                - base(q)
                - (trim + extra) * (q / 145) ** 2
            )

        lo, hi = q0, q0 + 5
        require(residual(lo) > 0 > residual(hi), "L fan bracket")
        for _ in range(50):
            q = (lo + hi) / 2
            if residual(q) > 0:
                lo = q
            else:
                hi = q
        point = air["low_fan"][label]
        close(q, point["lps"])
        radius, _ = interpolate(table, q)
        close(radius, point["t50_m"])
        close(trial(radius, 0), point["coverage"])
        results[label] = dict(
            lps=q,
            t50_m=radius,
            centre=trial(radius, 0),
            minimum=min(trial(radius, s) for s in (-0.02, 0, 0.02)),
        )
    return dict(
        model=term["selection"],
        results=results,
        trim_pa=trim,
        path_pa=base(145),
        catalogue_nc_upper=air["terminal_nc_upper"],
        dry_clearance_m=z
        - 3
        + min(part[2] for part in term["diffuser_solids_mm"]) / 1000,
    )


def labels(issue):
    seen = {}
    for key in ["M-001", "M-102", "M-501"]:
        file = issue / key / "reopened/source-export.dxf"
        ms = ezdxf.readfile(file).modelspace()
        texts = [" ".join(e.dxf.text.split()) for e in ms.query("TEXT")]
        seen[key] = sorted(t for t in texts if "OMNI24" in t)
    require(
        seen["M-001"] == ["S003 OMNI24"]
        and seen["M-102"] == ["OMNI24 / Supply 145 L/s D254 / Return 145 L/s D254"]
        and seen["M-501"]
        == [
            "OMNI24 / Side inlet and neck 254 mm / Ceiling drop 520 mm / Face drop 6.35 mm",
            "S003 OMNI24",
        ],
        "native notes",
    )
    body = " ".join(
        " ".join(
            p.extract_text() for p in PdfReader(issue / "Performance.pdf").pages
        ).split()
    )
    require(
        "Supply drop 440 / 520 mm" in body
        and "OMNI24 609.6 254 254 250.825 520 6.35 64.575" in body
        and "Z003 OMNI24 121.29 114.93 89.99% 84.13% 20 Model" in body,
        "report",
    )
    return seen


def verify(panel, revised):
    require(
        "terminal_models" not in read(revised / "brief.json")["split"],
        "default catalogue",
    )
    source = read(revised / "plan1.json")
    fresh = read(revised / "plan0.json")
    require(
        source == read(revised / "issued/plan.json"),
        "issue matches independent design call",
    )
    a, b = physical(panel), physical(revised)
    changed(a, b, "S003")
    require(
        a["S003"]["selection"] == "TMS20" and b["S003"]["selection"] == "OMNI24",
        "panel model",
    )
    pieces = b["S003"]["diffuser_solids_mm"]
    for actual, dims in zip(
        pieces,
        [
            (496, 496, -201.575, 208),
            (603.25, 603.25, -306.35, -236.5),
            (250.825, 250.825, -236.5, -201.575),
            (18, 274, -137, 137),
        ],
        strict=True,
    ):
        for x, y in zip(actual[:4], dims, strict=True):
            close(x, y)
    old = try_panel(panel, [(218, 7, 0.020), (273, 10, 0.032), (327, 11, 0.045)])
    new = try_panel(revised, [(218, 8, 0.027), (273, 10, 0.042), (327, 12, 0.060)])
    close(new["dry_clearance_m"], 2.17365)
    record = read(revised / "issued/revision.json")
    edit = record["rooms"]["Z003"]
    require(
        edit["terminal_only"]
        and record["previous"] == record["current"]
        and not record["review"],
        "scope",
    )
    for when, data in [("before", old), ("after", new)]:
        for k, r in data["results"].items():
            close(r["minimum"], edit["duty_" + when][k])
    require(
        old["results"]["loaded"]["minimum"]
        < 0.82
        <= new["results"]["loaded"]["minimum"],
        "change effect",
    )
    for plan in (fresh, source):
        require(
            all(
                v["low_duty"]["status"] == "Model" and not v["failed_lps"]
                for v in plan["outlet_review"].values()
            ),
            "duty",
        )
    return dict(
        scope="KIT four-office development. Modelled reach only. No field or construction approval.",
        before=replay(panel, [("low_fan_reach", "S003")]),
        after=replay(revised, []),
        fresh_design=[c["terminal"] for c in fresh["choices"]],
        original=old,
        revised=new,
        changed=["S003"],
        unchanged=len(b) - 1,
        labels=labels(revised / "issued"),
        unchanged_annual_kwh=unchanged_energy(panel, revised),
    )


if __name__ == "__main__":
    print(json.dumps(verify(*map(Path, sys.argv[1:])), indent=2, allow_nan=False))
