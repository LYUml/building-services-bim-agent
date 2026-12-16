"""Development check for packaged AHU drains. Keep the full split gate unchanged."""

import argparse
from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3

import ezdxf
from pypdf import PdfReader

from check_program import read, require, sha
import ports


def duty(sql, tag):
    with closing(sqlite3.connect(sql.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        samples = db.execute(
            """
            SELECT rd.TimeIndex, rd.Value FROM ReportData rd
            JOIN ReportDataDictionary d USING(ReportDataDictionaryIndex)
            WHERE d.KeyValue='EMS' AND d.Name=? AND d.Units='kg/s'
              AND d.ReportingFrequency='Hourly' ORDER BY rd.TimeIndex
        """,
            (tag + " Drain",),
        ).fetchall()
    kg = [v * 3600 for _, v in samples]
    require(
        len(set(t for t, _ in samples)) == len(kg) == 8760
        and all(math.isfinite(v) and v >= -1e-7 for v in kg),
        "hourly drain series " + tag,
    )
    return max(kg), math.fsum(kg)


def issued_order(folder):
    """Use the prior transmittal order and require every submitted DWG."""
    ordered = read(folder / "transmittal.json")["sheets"]
    issue = read(folder / "issue.json")
    paths = {p.parent.name: p for p in folder.glob("M-*/Drawing.dwg")}
    require(
        ordered == [s["sheet"] for s in issue["sheets"]]
        and len(ordered) == len(paths)
        and set(ordered) == paths.keys()
        and all(sha(p) == issue["sha256"][key] for key, p in paths.items()),
        "submitted drawing sequence",
    )
    return [paths[key] for key in ordered]


def audit(folder, capture, token, *, paired=False, published=False):
    manifest = folder / "transmittal.json"
    require(sha(manifest) == token, "transfer identity")
    hashes = read(manifest)["sha256"]
    require(
        set(hashes)
        == {
            f.relative_to(folder).as_posix()
            for f in folder.rglob("*")
            if f.is_file() and f != manifest
        },
        "inventory",
    )
    for rel, h in hashes.items():
        path = (folder / rel).resolve()
        require(
            path.is_relative_to(folder.resolve()) and sha(path) == h,
            "transfer file " + rel,
        )
    trace = ports.verify(
        capture,
        folder / "Air.rvt",
        issued_order(folder),
        published_sha256=token if published else None,
    )
    brief = read(folder / "inputs/brief.json")
    system = brief.get("shared_alternative", brief)["shared_air"]
    units = {u["id"]: u for u in system["units"]}
    data = system["condensate"]
    live = read(folder / "performance.json")
    items = {e["mark"]: e for e in read(capture / "services.json")["elements"]}
    owners = {
        mark
        for mark, e in items.items()
        if e["role"] == ports.EQUIPMENT
        and sum(c["domain"] == ports.AIR for c in e["connectors"]) == 4
    }
    require(
        owners == set(live["annual"]["systems"]) == set(live["condensate"]["lines"])
        and owners,
        "air handler coverage",
    )
    # This development scope deliberately has packaged coils. Keep and report
    # every incomplete refrigerant service finding under the full task.
    if paired:
        require(
            trace["status"] == "pass" and len(trace["lines"]) == 3 * len(owners),
            "incomplete heat pump services",
        )
    else:
        require(
            not trace["pending"]
            and sorted((e["mark"], e["reason"]) for e in trace["errors"])
            == sorted((k, "incomplete split services") for k in owners)
            and len(trace["lines"]) == len(owners),
            "unexplained hosted failure",
        )
    drains = [r for r in trace["lines"] if "Condensate" in r["service"]]
    branches = {r["unit"]: r for r in drains}
    require(
        owners == branches.keys() and len(owners) == len(drains),
        "service coverage",
    )
    body = " ".join(
        " ".join(page.extract_text().split())
        for page in PdfReader(folder / "Performance.pdf").pages
    )
    rows = []
    for r in read(capture / "reopen.json")["sheets"]:
        path = (capture / r["export"]).resolve()
        require(
            path.is_relative_to(capture.resolve()) and sha(path) == r["export_sha256"],
            "CAD export",
        )
        doc = ezdxf.readfile(path)
        groups = {}
        for t in doc.modelspace().query("TEXT"):
            if t.dxf.layer == "H-NOTE":
                groups.setdefault(round(t.dxf.insert.y, 2), []).append(
                    (t.dxf.insert.x, t.dxf.text)
                )
        rows.extend([[text for _, text in sorted(cells)] for cells in groups.values()])
    numbers = {}
    for name in sorted(owners):
        rec = branches[name]
        source = items[name]
        pipe = items[rec["mark"]]
        receiver = items[rec["end"]]
        require(
            rec["assigned"] == rec["instantaneous"] == ["Out", "In"]
            and "Condensate" in rec["service"]
            and "segments" not in rec,
            "service direction " + name,
        )
        [outlet] = [
            p
            for p in source["connectors"]
            if p["domain"] == ports.PIPE and p["system"] == rec["service"]
        ]
        [inlet] = receiver["connectors"]
        a, c = outlet["origin_m"], inlet["origin_m"]
        length = math.dist(a[:2], c[:2])
        drop = a[2] - c[2]
        ratio = drop / length
        size = pipe["diameter_mm"] / 1000
        require(
            abs(a[0] - c[0]) < 1e-6
            and abs(size - 0.02) < 1e-7
            and ratio >= max(0.01, data["grade"]) - 1e-8
            and any(abs(length - x) < 1e-6 for x in data["runs_m"]),
            "fall or bore " + name,
        )
        product = units[source["comment"]]
        require(
            abs(
                a[2]
                - source["origin_m"][2]
                + product["cabinet_m"][2] / 2
                - data["tap_above_base_m"]
            )
            < 1e-6,
            "trapped outlet elevation " + name,
        )
        half = math.pi * size**2 / 8
        hydraulic = half / (math.pi * size / 2)
        available = (
            half * hydraulic ** (2 / 3) * ratio**0.5 * 3600000 / data["manning_n"]
        )
        demand = (
            product["cooling_kw"]
            * 3.6e9
            / (brief["loads"]["latent_heat"] * data["density_kg_m3"])
        )
        sql = folder / "annual" / name / "eplusout.sql"
        if not sql.exists():
            sql = folder / "annual/eplusout.sql"
        high, annual = duty(sql, name)
        peak = high * 1000 / data["density_kg_m3"]
        require(0 <= peak <= demand <= available, "capacity " + name)
        calc = dict(
            run_m=length,
            fall_mm=1000 * drop,
            grade=ratio,
            duty_lph=demand,
            half_full_lph=available,
            peak_lph=peak,
            annual_kg=annual,
        )
        actual = live["condensate"]["lines"][name]
        require(
            all(abs(actual[k] - v) < 1e-5 for k, v in calc.items()),
            "performance " + name,
        )
        values = [
            name,
            pipe["mark"],
            receiver["mark"],
            f"{1000 * a[0]:.1f}",
            f"{1000 * a[1]:.1f}",
            f"{1000 * c[1]:.1f}",
            f"{a[2] - size / 2:.4f}",
            f"{c[2] - size / 2:.4f}",
            f"{1000 * length:.1f}",
            f"{1000 * drop:.1f}",
            f"{ratio:.2%}",
            f"{demand:.2f}",
            f"{available:.2f}",
            f"{peak:.2f}",
            f"{annual:.2f}",
        ]
        require(rows.count(values) == 1, "drawing " + name)
        require(
            body.count(
                " ".join([name, receiver["mark"], f"{length:.3f}", *values[9:14]])
            )
            == 1,
            "report " + name,
        )
        numbers[name] = {k: round(v, 5) for k, v in calc.items()}
    return dict(
        **(
            dict(service_trace=trace["status"])
            if paired
            else dict(full_task=trace["status"])
        ),
        full_task_findings=trace["errors"],
        local_gravity_branches=numbers,
        ports=trace["ports"],
        terminal_paths=len(trace["paths"]),
        sheets=len(trace["sheets"]),
        field_verified=False,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("transfer", type=Path)
    p.add_argument("capture", type=Path)
    p.add_argument("digest")
    args = p.parse_args()
    print(
        json.dumps(
            audit(args.transfer, args.capture, args.digest), indent=2, allow_nan=False
        )
    )
