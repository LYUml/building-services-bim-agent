"""Recalculate quantities from reviewer evidence, never from an entrant's claimed score."""

from datetime import date, timedelta
import math

import ports
from parity import require, read
from seals import digest


def finite(x):
    return type(x) in (int, float) and math.isfinite(x)


def distribution(capture):
    items = capture["elements"]
    require(
        not any(e["native_class"] in ("FlexDuct", "FlexPipe") for e in items),
        "Flexible runs require independent takeoff",
    )
    area = 0.0
    pipe = 0.0
    for e in items:
        kind = e["native_class"]
        if kind == "Pipe":
            pipe += e["length_m"]
        if kind != "Duct":
            continue
        a, b = e["connectors"]
        require(
            ports.same_size(a, b) and a["shape"] == b["shape"], "Nonuniform duct run"
        )
        if a["shape"] == "Round":
            section = math.pi * a["diameter_mm"]
        elif a["shape"] == "Rectangular":
            section = 2 * (a["width_mm"] + a["height_mm"])
        else:
            raise ValueError("Review unsupported duct perimeter")
        require(finite(e["length_m"]) and e["length_m"] > 0, "Invalid barrel length")
        area += section / 1000 * e["length_m"]
    require(area > 0 and finite(area) and finite(pipe) and pipe >= 0, "Missing takeoff")
    return dict(
        duct_skin_m2=round(area, 6),
        pipe_m=round(pipe, 6),
        equipment=sum(e["role"] == ports.EQUIPMENT for e in items),
    )


def receivers(levels, expected):
    require(
        isinstance(levels, dict)
        and levels
        and set(levels) == set(expected)
        and len(expected) == len(levels),
        "Review the same full receptor set",
    )
    sources = None
    combined = {}
    for key, row in levels.items():
        require(
            isinstance(row, dict) and row and all(finite(q) for q in row.values()),
            "Missing acoustic evidence",
        )
        if sources is None:
            sources = set(row)
        require(set(row) == sources, "Different active sources between receivers")
        highest = max(row.values())
        combined[key] = highest + 10 * math.log10(
            math.fsum(10 ** ((q - highest) / 10) for q in row.values())
        )
    k = max(combined, key=combined.get)
    return k, combined[k]


def vector(values):
    import numpy as np

    a = np.asarray(values)
    require(
        a.shape == (8760,) and a.dtype.kind in "iuf" and np.isfinite(a).all(),
        "Supply complete finite hourly series",
    )
    return a.astype(float)


def annual(hourly, schedule):
    import numpy as np
    from pythermalcomfort.models import pmv_ppd_iso
    from importlib.metadata import version

    require(
        version("pythermalcomfort") == "4.8.1",
        "Use the comparison comfort implementation",
    )
    require(hourly["hour"] == list(range(1, 8761)), "Hourly calendar changed")
    require(schedule and set(hourly["zones"]) == set(schedule), "Unmatched duty zone")
    power = vector(hourly["hvac_electric_kwh"])
    require(np.min(power) >= 0 and np.max(power) > 0, "Invalid HVAC consumption")
    month = np.repeat(
        [(date(2025, 1, 1) + timedelta(days=i)).month for i in range(365)], 24
    )
    clothes = np.where((month >= 5) & (month <= 9), 0.6, 1.0)
    stats = {}
    for key, r in hourly["zones"].items():
        hours = schedule[key]["occupied_ending_hours"]
        require(
            hours
            and all(type(h) is int and 1 <= h <= 24 for h in hours)
            and hours == sorted(set(hours)),
            "Occupied hours required",
        )
        use = np.isin(np.arange(8760) % 24 + 1, hours)
        occ = int(use.sum())
        t, mrt, rh, heating, cooling = (
            vector(r[k])
            for k in ("db_c", "mrt_c", "rh_pct", "heat_unmet_h", "cool_unmet_h")
        )
        require(
            np.min(rh) >= 0
            and np.max(rh) <= 100
            and np.min(heating) >= 0
            and np.min(cooling) >= 0
            and np.max(heating + cooling) <= 1.000001,
            "Invalid humidity or hourly unmet time",
        )
        counts = []
        for speed in (0.1, 0.2):
            pc = pmv_ppd_iso(
                tdb=t[use],
                tr=mrt[use],
                vr=speed,
                rh=rh[use],
                met=1.1,
                clo=clothes[use],
                round_output=False,
                limit_inputs=True,
            )
            # An undefined sample earns no comfort credit. Keep the full denominator.
            counts.append(int(((np.abs(pc.pmv) <= 0.5) & (pc.ppd <= 10)).sum()))
        stats[key] = dict(
            occupied_h=occ,
            inside_h=counts,
            comfort_pct=100 * min(counts) / occ,
            unmet_h=float((heating[use] + cooling[use]).sum()),
        )
    return dict(
        hvac_kwh=round(float(power.sum()), 6),
        peak_kw=round(float(power.max()), 6),
        comfort_pct=min(r["comfort_pct"] for r in stats.values()),
        unmet_h=max(r["unmet_h"] for r in stats.values()),
    ), stats


def observe(submission, review, attempt):
    descriptor = read(review / "measurement.json")
    require(
        descriptor["attempt_sha256"] == digest(attempt),
        "Review quantities bound to wrong issue",
    )
    files = attempt["files"]

    def submitted(ext):
        return sorted(k for k in files if k.lower().endswith(ext))

    model = submitted(".rvt")
    dwgs = descriptor["sheets_in_capture_order"]
    require(
        len(model) == 1 and dwgs and sorted(dwgs) == submitted(".dwg"),
        "Capture all native deliverables",
    )
    native = review / "capture"
    take = ports.verify(native, submission / model[0], [submission / k for k in dwgs])
    evidence = ports.summary(take)
    require(
        evidence["status"] == "pass" and evidence["linear_dimensions"] > 0,
        "Review native findings before accepting",
    )
    quantities = distribution(read(native / "services.json"))
    boundary = read(review / "basis.json")
    require(
        len(boundary["climate_sha256"]) == 64
        and boundary["rooms"]
        and boundary["receivers"],
        "Missing common evaluation conditions",
    )
    closest, level = receivers(read(review / "receivers.json"), boundary["receivers"])
    values, rooms = annual(read(review / "hourly.json"), boundary["rooms"])
    require(
        values["unmet_h"] <= 120 + 1e-6
        and values["comfort_pct"] >= 80
        and level <= 55 + 1e-6,
        "Recorded pass contradicts the measured service thresholds",
    )
    values.update(
        receptor_dba=level,
        duct_m=evidence["duct_m"],
        terminal_paths=evidence["terminal_paths"],
        supply_m3h=evidence["flow_m3h"]["SupplyAir"],
        **quantities,
    )
    return dict(
        basis=digest(boundary),
        values=values,
        rooms=rooms,
        worst_receiver=closest,
        observations_sha256=evidence["observations_sha256"],
    )
