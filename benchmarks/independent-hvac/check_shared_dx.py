"""Independent hosted and annual checks for the KIT direct-expansion development study.

Read only the input, the delivered files and a separate host capture.
No field validation or manufacturer approval. See docs/REUSE_SURVEY.md.
"""

import argparse
from collections import defaultdict
from contextlib import closing
from decimal import Decimal, ROUND_HALF_UP
import json
import math
from pathlib import Path
import sqlite3

import ezdxf
import ifcopenshell
import ifcopenshell.geom
from ifcopenshell.util.shape import get_vertices
import numpy as np
from pypdf import PdfReader

import check_shared_condensate as drains
from check_program import read, require, sha
import ports


def openings(ifc):
    file = ifcopenshell.open(ifc)
    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    for w in file.by_type("IfcWindow"):
        [link] = w.FillsVoids
        body = ifcopenshell.geom.create_shape(settings, link.RelatingOpeningElement)
        points = get_vertices(body.geometry)
        yield "o" + str(w.id()), (points.min(axis=0) + points.max(axis=0)) * 0.5


def noise(ifc, machines, evidence, cfg, tolerance=0.01):
    actual = dict(openings(ifc))
    saved = {p["id"]: p for p in evidence["windows"]}
    require(
        actual
        and len(saved) == len(evidence["windows"])
        and actual.keys() == saved.keys(),
        "original window inventory",
    )
    levels = {}
    for identifier, xyz in actual.items():
        record = saved[identifier]
        require(math.dist(xyz, record["xyz"]) < 1e-5, "window centre " + identifier)
        terms = record["contributions_dba"]
        require(terms.keys() == machines.keys(), "incomplete source field")
        intensity = []
        for tag, (p, lw) in machines.items():
            d = math.dist(p, xyz)
            require(d >= cfg["near_field_m"], "near field " + identifier)
            # Independent calculation with exact hemispherical area. The
            # production divergence coefficient 11 rounds 10 log10(4 pi).
            factor = 10 ** (0.1 * lw) / (2 * math.pi * d * d)
            require(
                abs(10 * math.log10(factor) - terms[tag]) < tolerance,
                "window term " + tag,
            )
            intensity.append(factor)
        total = 10 * math.log10(math.fsum(intensity))
        require(
            abs(total - record["total_dba"]) < tolerance, "source sum " + identifier
        )
        levels[identifier] = total
    highest = max(levels.values())
    require(
        highest <= cfg["window_limit_dba"]
        and abs(evidence["peak_dba"] - highest) < tolerance
        and abs(highest - levels[evidence["critical"]]) < 1e-5,
        "peak window",
    )
    return len(levels), highest


def meter(folder, bank, air, settings, expected):
    name = "AH" + bank["tag"]
    p = folder / "annual" / name / "eplusout.sql"
    if not p.is_file():
        p = folder / "annual/eplusout.sql"
    with closing(sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True)) as db:

        def column(label, unit="W"):
            samples = db.execute(
                """
            SELECT rd.TimeIndex, rd.Value FROM ReportData rd
            JOIN ReportDataDictionary d USING(ReportDataDictionaryIndex)
            WHERE d.KeyValue='EMS' AND d.Name=? AND d.Units=? AND d.ReportingFrequency='Hourly' ORDER BY rd.TimeIndex
            """,
                (name + " " + label, unit),
            ).fetchall()
            require(
                len(samples) == len({x[0] for x in samples}) == 8760,
                "hour count " + label,
            )
            a = np.array([v for _, v in samples], float)
            require(
                np.isfinite(a).all() and min(a) >= -1e-5, "unphysical thermal output"
            )
            return a

        require(
            not column("Overflow", "").any() and not column("StateHold", "").any(),
            "controller limit " + name,
        )
        cooling, hot, trim, local = [
            column(k) / 1000 for k in ("Cooling", "Heating", "Reheat", "Branch")
        ]
        reduced = column("Limited", "") if bank.get("startup") else np.zeros(8760)
        blank = np.isin(np.arange(8760) % 24 + 1, settings["awake_hours"]) | ~np.isin(
            np.arange(8760) % 24 + 1, settings["operating_hours"]
        )
        require(
            not np.any(reduced[blank])
            and 0 <= min(reduced) <= max(reduced) <= 1.000001
            and abs(float(reduced.sum()) - expected["limited_h"]) < 1e-6,
            "unoccupied intervention " + name,
        )
        peaks = db.execute(
            """
            SELECT d.Name,x.MaxValue FROM ReportDataDictionary d
            JOIN ReportData r USING (ReportDataDictionaryIndex)
            JOIN ReportExtendedData x USING (ReportDataIndex)
            WHERE d.KeyValue='EMS' AND d.ReportingFrequency='Run Period' AND d.Units='W'
            AND d.Name LIKE ?
            """,
            (name + " %",),
        ).fetchall()
        peak_kw = {k.split(" ", 1)[1]: w / 1000 for k, w in peaks}
        require(
            len(peaks) == 3 and set(peak_kw) == {"Cooling", "Heating", "Reheat"},
            "peak inventory " + name,
        )
    u = next(row for row in air["units"] if row["id"] == bank["unit"])
    design = bank["performance"]["plant"]
    for label, qty, field, calc in [
        ("Cooling", cooling, "cooling_kw", "cooling_coil_kw"),
        ("Heating", hot, "heat_kw", "frost_bypass_heat_kw"),
        ("Reheat", trim, "resistance_reheat_kw", "reheat_kw"),
    ]:
        require(
            max(peak_kw[label], design[calc]) <= u[field] + 1e-6
            and qty.max() <= peak_kw[label] + 1e-6
            and abs(peak_kw[label] - expected["component_peaks"][label]["kw"]) < 1e-6,
            "capacity " + name + " " + field,
        )
    fans = design["q"] * sum(design["static_pa"]) / 3600000 / air["fan_eff"]
    hours = np.isin(np.arange(8760) % 24 + 1, settings["operating_hours"])
    power = (
        cooling / settings["base_cooling_cop"]
        + hot / settings["base_heating_cop"]
        + trim
        + local
        + fans * hours
    )
    return power, float(trim.sum()), float(trim.max())


def drawing_rows(capture):
    rows = []
    for data in read(capture / "reopen.json")["sheets"]:
        path = (capture / data["export"]).resolve()
        require(
            path.is_relative_to(capture.resolve())
            and sha(path) == data["export_sha256"],
            "sheet digest",
        )
        cad = ezdxf.readfile(path)
        grouped = defaultdict(list)
        for t in cad.modelspace().query("TEXT"):
            if t.dxf.layer == "H-NOTE":
                grouped[round(t.dxf.insert.y, 2)].append((t.dxf.insert.x, t.dxf.text))
        rows.extend([[value for _, value in sorted(row)] for row in grouped.values()])
    return rows


def exterior(
    ifc,
    capture,
    issue,
    manifest,
    dx,
    units,
    parts,
    machines,
    text,
    cfg,
    *,
    separate=None,
):
    """Check all outdoor contributions, actual plan geometry, schedule and receiver."""
    expected = {}
    rates = cfg["outdoor_sound"]
    for tag, (xyz, power) in machines.items():
        limits = rates["by_unit"][parts[tag]["comment"]]
        expected["O" + tag] = (xyz, power, "Heat Pump", "catalogue")
        for prefix, role in (("AH", "casing"), ("OA", "intake"), ("EA", "relief")):
            name = prefix + tag[2:]
            source = parts[name]
            require(
                source["role"] == ports.EQUIPMENT
                and (prefix == "AH" or source["comment"] == prefix),
                "missing outdoor sound source " + name,
            )
            expected[name] = (
                source["origin_m"],
                limits[role],
                role.title(),
                limits["basis"],
            )
    data = dx["combined"]
    if separate:
        require(expected.keys().isdisjoint(separate), "duplicate fan or hood")
        expected.update(separate)
    require(
        expected.keys() == data["sources"].keys() and not data["field_verified"],
        "outdoor inventory",
    )
    for name, (xyz, power, role, basis) in expected.items():
        row = data["sources"][name]
        require(
            math.dist(xyz, row["xyz"]) < 1e-6
            and power == row["lwa"]
            and row["role"].replace("_", " ").title() == role
            and row["basis"] == basis,
            "outdoor source " + name,
        )
    target = rates["limit_dba"] - rates["reserve_db"]
    spatial = {k: v[:2] for k, v in expected.items()}
    count, peak = noise(
        ifc, spatial, data, dict(cfg, window_limit_dba=target), tolerance=1e-6
    )
    receipt = manifest["review_items"]["shared_services"]["heat_rejection"][
        "combined_sound"
    ]
    require(
        abs(data["headroom_db"] - (target - peak)) < 1e-6
        and data["reserved_db"] == rates["reserve_db"]
        and data["target_dba"] == rates["limit_dba"]
        and receipt["sources"] == len(expected)
        and receipt["governing_window"] == data["critical"]
        and abs(receipt["peak_dba"] - peak) < 1e-5
        and receipt["limit_dba"] == rates["limit_dba"]
        and receipt["reserve_db"] == rates["reserve_db"]
        and not receipt["field_verified"],
        "combined margin",
    )
    [critical] = [w for w in data["windows"] if w["id"] == data["critical"]]
    exports = {
        s["sha256"]: capture / s["export"]
        for s in read(capture / "reopen.json")["sheets"]
    }
    found = []
    for label, identity in issue["sha256"].items():
        if not label.startswith("M-4"):
            continue
        doc = ezdxf.readfile(exports[identity])
        model = doc.modelspace()
        lines = [
            (e.dxf.start, e.dxf.end) for e in model.query('LINE[layer=="H-SUPPLY"]')
        ]
        dims = sorted(d.get_measurement() for d in model.query("DIMENSION"))
        runs = sorted(1000 * u["run_m"] for u in units.values())
        require(
            len(dims) == len(runs) and np.allclose(dims, runs, atol=0.001, rtol=0),
            "service plan dimensions",
        )
        for tag in machines:
            pipe = parts["L" + tag]
            ends = [
                tuple(1000 * x for x in port["origin_m"][:2])
                for port in pipe["connectors"]
            ]
            require(
                len(ends) == 2
                and any(
                    all(
                        any(math.dist(tuple(point)[:2], end) < 0.001 for end in ends)
                        for point in pair
                    )
                    and math.dist(*pair) > 0.9 * min(runs)
                    for pair in lines
                ),
                "service plan projection " + tag,
            )
        cells = defaultdict(list)
        for note in model.query('TEXT[layer=="H-NOTE"]'):
            p = note.dxf.insert
            cells[round(p.y, 2)].append((p.x, note.dxf.text))
        for values in cells.values():
            found.append([s for _, s in sorted(values)])
    for mark, (_, power, role, basis) in expected.items():
        if separate and mark in separate:
            label = f"{mark} {power:g} {critical['contributions_dba'][mark]:.2f}"
            require(label in text, "separate source level " + mark)
            continue
        labels = [
            mark,
            role,
            f"{power:g}",
            f"{critical['contributions_dba'][mark]:.2f}",
        ]
        require(
            sum(row[-4:] == labels for row in found) == 1
            and text.count(" ".join(labels + [basis.replace("_", " ")])) == 1,
            "source register " + mark,
        )
    require(
        f"Window {data['critical']} / {peak:.2f} dBA" in text
        and any(
            any(
                f"All {len(expected)} sources" in t and f"{peak:.2f} dBA" in t
                for t in row
            )
            for row in found
        ),
        "reported outdoor sum",
    )
    return dict(
        sources=len(expected),
        windows=count,
        peak_dba=round(peak, 5),
        after_reserve_db=round(target - peak, 5),
        field_verified=False,
    )


def audit(ifc, brief, folder, capture, token, *, published=False):
    result = drains.audit(folder, capture, token, paired=True, published=published)
    manifest = read(folder / "transmittal.json")
    issue = read(folder / "issue.json")
    require(
        sha(ifc) == issue["sha256"]["Model"]
        and sha(brief) == sha(folder / "inputs/brief.json") == issue["sha256"]["Brief"],
        "original inputs",
    )
    spec = read(brief)
    air = spec.get("shared_alternative", spec)["shared_air"]
    cfg = air["heat_rejection"]
    perf = read(folder / "performance.json")
    dx = perf["heat_rejection"]
    lines = ports.verify(
        capture,
        folder / "Air.rvt",
        drains.issued_order(folder),
        published_sha256=token if published else None,
    )["lines"]
    parts = {o["mark"]: o for o in read(capture / "services.json")["elements"]}
    rows = drawing_rows(capture)
    text = " ".join(
        " ".join(p.extract_text().split())
        for p in PdfReader(folder / "Performance.pdf").pages
    )
    machines = {}
    units = {}
    powers = []
    heating = 0.0
    # Nominal gas diameter, cooling sound power, factory charge and
    # nominal cooling/heating kW from the ERQ-AW1 specification table.
    series = {
        "ERQ125A7W1B": (15.9, 72, 6.2, 14.0, 16.0),
        "ERQ200A7W1B": (19.1, 78, 7.7, 22.4, 25.0),
        "ERQ250A7W1B": (22.2, 78, 8.4, 28.0, 31.5),
    }
    for bank in perf["banks"]:
        name = "AH" + bank["tag"]
        air_unit = parts[name]
        data = dx["pairs"][name]
        family = data["unit"]
        [gas] = [x for x in lines if x["unit"] == name and "Gas" in x["service"]]
        [liquid] = [x for x in lines if x["unit"] == name and "Liquid" in x["service"]]
        require(
            gas["end"] == liquid["end"] == data["outdoor"] and gas["end"] not in units,
            "paired destination",
        )
        outdoor = parts[gas["end"]]
        position = outdoor["origin_m"]
        model = outdoor["comment"]
        require(
            family["model"] == model and math.dist(position, data["xyz"]) < 1e-6,
            "outdoor location",
        )
        diameter, power, charge, cool, heat = series[model]
        machines[name] = (position, power)
        u = next(r for r in air["units"] if r["id"] == air_unit["comment"])
        coil = cfg["coils"][u["id"]]
        require(
            u["cooling_kw"]
            <= min(cool, coil["cooling_kw"]) * cfg["cooling_fraction"] + 1e-6
            and u["heat_kw"]
            <= min(heat, coil["heating_kw"]) * cfg["heating_fraction"] + 1e-6,
            "pair derate " + name,
        )
        z = []
        lengths = []
        for path, size in ((gas, diameter), (liquid, 9.52)):
            obj = parts[path["mark"]]
            [a] = [
                p["origin_m"]
                for p in air_unit["connectors"]
                if p["system"] == path["service"]
            ]
            [b] = [
                p["origin_m"]
                for p in outdoor["connectors"]
                if p["system"] == path["service"]
            ]
            require(
                "segments" not in path
                and path["assigned"] == ["Bidirectional"] * 2
                and abs(size - obj["diameter_mm"]) < 1e-5
                and abs(a[2] - b[2]) < 1e-6
                and abs(a[0] - b[0]) < 1e-6
                and abs(obj["length_m"] - math.dist(a, b)) < 1e-6,
                "pipe section and direction " + name,
            )
            z.append(a[2])
            lengths.append(math.dist(a, b))
        run = round(lengths[1], 6)
        total = round(run + cfg["internal_liquid_m"], 6)
        require(
            abs(run - lengths[0]) < 1e-6
            and 5 <= run <= total <= 50
            and run in cfg["runs_m"]
            and abs(z[0] - z[1] - cfg["line_pitch_m"]) < 1e-6,
            "line set " + name,
        )
        extra = float(
            (Decimal(str(total)) * Decimal("0.059")).quantize(
                Decimal("0.1"), rounding=ROUND_HALF_UP
            )
        )
        require(
            abs(charge + extra - data["inventory"]["study_total_kg"]) < 1e-7,
            "charge " + name,
        )
        row = [
            name,
            gas["end"],
            model,
            family["valve"],
            *[f"{v * 1000:.1f}" for v in position],
            f"{run * 1000:.1f}",
            *[f"{v:.4f}" for v in z],
            f"{diameter:g}",
            "9.52",
            f"{extra:.1f}",
            str(power),
        ]
        require(rows.count(row) == 1, "installation drawing " + name)
        required = [
            gas["end"],
            model,
            family["valve"],
            f"{cool:g}/{heat:g}",
            f"{u['cooling_kw']:g}/{u['heat_kw']:g}",
            f"{diameter:g}/9.52",
            f"{run:.2f}",
            f"{extra:.1f}",
            f"{charge + extra:.1f}",
            str(power),
        ]
        require(text.count(" ".join(required)) == 1, "line set report " + name)
        electrical, reheat, peak = meter(
            folder, bank, air, spec["simulation"], perf["annual"]["systems"][name]
        )
        powers.append(electrical)
        heating += reheat
        summary = perf["annual"]["systems"][name]
        require(
            abs(electrical.sum() - summary["electric_kwh"]) < 1e-5
            and abs(reheat - summary["resistance_reheat_kwh"]) < 1e-5
            and f"{name} {u['heat_kw']:g} {u['resistance_reheat_kw']:g} {peak:.3f} {reheat:.2f}"
            in text,
            "reheat and electrical boundary " + name,
        )
        units[gas["end"]] = dict(
            model=model, run_m=run, add_kg=extra, reheat_kwh=round(reheat, 2)
        )
    n = len(units)
    require(
        n
        == len(dx["pairs"])
        == manifest["review_items"]["shared_services"]["refrigerant_pairs"]
        == len(result["local_gravity_branches"]),
        "pair inventory",
    )
    windows, high = noise(ifc, machines, dx["acoustics"], cfg)
    require(("combined" in dx) == ("outdoor_sound" in cfg), "sound scope")
    extra_checks = {}
    aux = None
    if "separate_exhaust" in air:
        import check_shared_exhaust

        aux = check_shared_exhaust.screen(ifc, spec, folder, capture, text)
        extra_checks["separate_fans_w"] = round(aux["watts"], 5)
        hours = np.isin(np.arange(8760) % 24 + 1, spec["simulation"]["operating_hours"])
        powers.append(hours * aux["watts"] / 1000)
    if "outdoor_sound" in cfg:
        extra_checks["combined"] = exterior(
            ifc,
            capture,
            issue,
            manifest,
            dx,
            units,
            parts,
            machines,
            text,
            cfg,
            separate=aux["sound"] if aux else None,
        )
    load = sum(powers)
    require(
        abs(load.sum() - perf["annual"]["hvac_kwh"]) < 1e-5
        and abs(load.max() - perf["annual"]["hvac_peak_hour_kw"]) < 1e-5,
        "coincident electricity",
    )
    require(
        not dx["field_verified"]
        and not dx["verified_capacity"]
        and not manifest["construction_approved"],
        "limitations",
    )
    return dict(
        **extra_checks,
        trace=result["service_trace"],
        ports=result["ports"],
        terminal_paths=result["terminal_paths"],
        drains=n,
        sheets=result["sheets"],
        units=units,
        windows=windows,
        max_window_dba=round(high, 4),
        hvac_kwh=round(float(load.sum()), 3),
        hvac_peak_kw=round(float(load.max()), 4),
        reheat_kwh=round(heating, 3),
        field_verified=False,
        verified_capacity=False,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("ifc", "brief", "transfer", "capture"):
        p.add_argument(name, type=Path)
    p.add_argument("digest")
    args = p.parse_args()
    print(
        json.dumps(
            audit(args.ifc, args.brief, args.transfer, args.capture, args.digest),
            indent=2,
            allow_nan=False,
        )
    )
