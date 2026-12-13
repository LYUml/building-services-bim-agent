"""Apartment ventilation and two-pipe distribution from architecture and a brief."""

import hashlib
import json
import math
from pathlib import Path
from itertools import pairwise
from collections import defaultdict

import shapely as sh
from shapely.geometry import Point, LineString
from bsa import workspace
from . import loads, routes, spaces


def coil_candidates(room, openings):
    p = room["p"]
    candidates = []
    for part in sh.get_parts(p):
        for a, b in pairwise(list(sh.orient_polygons(part).exterior.coords)):
            d = math.dist(a, b)
            if d < 1:
                continue
            dx, dy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
            for t in (0.5, 0.24, 0.76):
                if d * min(t, 1 - t) < 0.49:
                    continue
                pt = Point(a[0] + d * t * dx - 0.21 * dy, a[1] + d * t * dy + 0.21 * dx)
                width = LineString(
                    [(pt.x + s * dx, pt.y + s * dy) for s in (-0.45, 0.45)]
                )
                if p.covers(width.buffer(0.16)) and not openings.intersects(
                    width.buffer(0.30)
                ):
                    candidates.append(pt)
    return candidates


def hubs(rooms, jobs, air):
    center = sh.MultiPoint([j["end"] for j in jobs]).centroid
    options = []
    for room in rooms:
        poly = room["p"]
        if room["kind"] == "BATHROOM":
            continue
        inner = poly.buffer(-air["hub_clear_m"] - 0.01)
        if inner.is_empty:
            continue
        points = [
            spaces.seed(poly),
            sh.Point(sh.shortest_line(center, inner).coords[-1]),
        ]
        if room["kind"] in {"CORRIDOR", "STOREROOM", "ENTRANCE"}:
            points += spaces.endpoints(poly, 4, 0.45, 1.15)
        for q in points:
            if q.distance(poly.boundary) < air["hub_clear_m"] or any(
                q.distance(Point(j["end"])) < 0.72 for j in jobs
            ):
                continue
            if any(q.distance(p) < 0.35 for _, p in options):
                continue
            options.append(
                (
                    q.distance(center)
                    + (
                        0
                        if room["kind"] in {"CORRIDOR", "STOREROOM", "ENTRANCE"}
                        else 2
                    ),
                    q,
                )
            )
    return [spaces.xy(q) for _, q in sorted(options, key=lambda x: x[0])][:6]


def layout(hub, area, jobs, coil_points, coils, brief, reverse):
    categories = defaultdict(list)
    for j in jobs:
        categories[j["service"]].append(j)
    for r in coils:
        key = r["id"]
        loc = min(
            coil_points[key],
            key=lambda q: q.distance(Point(hub))
            + (100 if q.distance(Point(hub)) < 0.7 else 0),
        )
        flow = r["water_ls"]
        for role in ("F", "R"):
            categories[role].append(
                dict(
                    room=key,
                    end=spaces.xy(loc),
                    flow=flow,
                    bore_mm=routes.size(flow, True, brief["water"]),
                    service=role,
                )
            )
    branches = []
    errors = []
    for role, group in categories.items():
        if role == "R":
            for r in [r for r in branches if r["service"] == "F"]:
                branches.append(dict(r, service="R"))
            continue
        paths, missing = routes.distribute(hub, area, group, brief, reverse)
        branches += paths
        errors += missing
    metrics = routes.score(branches, brief, errors)
    critical = metrics["critical_pa"]
    merit = (
        metrics["cost_index"]
        + 0.2 * metrics["turns"]
        + 0.1 * (critical["S"] + critical["E"])
        + 0.001 * critical["water"]
    )
    return dict(
        hub=hub,
        order="far" if reverse else "near",
        objective=round(merit, 4),
        **metrics,
    ), branches


def dwelling(elements, rooms, faces, model, b, base, roof):
    unit = rooms[0]["unit"]
    floor = rooms[0]["floor"]
    air = b["air"]
    duties = loads.air_duties(rooms, b)
    failures = []
    review = []
    jobs = []
    thermal = []
    coils = {}
    sources = {}
    area = routes.envelope(elements, rooms, unit)
    openings = sh.union_all([e["p"] for e in elements if e["category"] == "opening"])
    for room in rooms:
        key = room["id"]
        if key not in duties:
            if room["kind"] not in b["transfer"]:
                review.append(key + " unclassified " + room["kind"])
            continue
        role, flow = duties[key]
        n = math.ceil(flow / air["max_branch_m3h"] - 1e-9)
        if n > 100:
            raise ValueError("Check required outlet count")
        pts, case = spaces.locate(
            room, model["site"], n, air["edge_m"] + 0.001, air["spacing_m"] + 0.001
        )
        sources[key] = case
        if len(pts) != n:
            failures.append(key + " terminal clearance")
        for p in pts:
            jobs.append(
                dict(
                    room=key,
                    service=role,
                    flow=round(flow / n, 6),
                    bore_mm=routes.size(flow / n, False, air),
                    end=spaces.xy(p),
                )
            )
        if role == "S":
            calc = loads.solve(room, faces[key], flow, base, roof, b)
            thermal.append(dict(id=key, **calc))
            if not calc["fcu"]:
                failures.append(key + " capacity outside catalogue")
            if (
                calc["fcu"]
                and b["products"]["fcu_sensible_latent_heat_kw"][calc["fcu"]][0] * 1000
                > 2 * calc["peaks_w"][0]
            ):
                review.append(key + " verify coil turndown")
            coils[key] = coil_candidates(room, openings)
            if not coils[key]:
                review.append(key + " no verified wall strip, water interface only")
                coils[key] = [spaces.seed(room["p"])]
            review.extend(key + " " + x for x in calc["review"])
    flow = sum(v for k, v in duties.values() if k == "S")
    discharge = sum(v for k, v in duties.values() if k == "E")
    if not flow or abs(flow - discharge) > 0.01:
        failures.append("unit cannot balance")
    products = b["products"]["hrv_m3h_at_200pa"]
    hrv = min(
        (k for k, v in products.items() if flow <= v and air["external_pa"] <= 200),
        key=products.get,
        default=None,
    )
    if hrv is None:
        failures.append("no heat recovery unit at duty")
    transfer = routes.transfers(elements, rooms, duties, air)
    if transfer["shortfall_m3h"] > 0.01:
        review.append("provide transfer opening for door shortfall")
    choices = hubs(rooms, jobs, air) if jobs else []
    proposals = []
    for hub in choices:
        metrics, branches = layout(hub, area, jobs, coils, thermal, b, False)
        if metrics["failures"]:
            retry = layout(hub, area, jobs, coils, thermal, b, True)
            if (len(retry[0]["failures"]), retry[0]["objective"]) < (
                len(metrics["failures"]),
                metrics["objective"],
            ):
                metrics, branches = retry
        proposals.append((metrics, branches))
        if sum(not p[0]["failures"] for p in proposals) >= 3:
            break
    proposals.sort(key=lambda p: (len(p[0]["failures"]), p[0]["objective"]))
    top, branches = (
        proposals[0]
        if proposals
        else (dict(hub=None, failures=["no accessible service interface"]), [])
    )
    failures += top["failures"]
    if sum(not p[0]["failures"] for p in proposals) < 3:
        review.append("fewer than three passing radial strategies")
    z0 = min(r["z"] for r in rooms)
    top_z = min(r["z"] + r["h"] for r in rooms)
    if top_z - z0 - max(air["layer_offsets_m"].values()) - 0.03 < air["min_occupied_m"]:
        failures.append("insufficient occupied height")
    if max(r["z"] for r in rooms) > z0 + 0.02:
        review.append("split levels")
    for item in branches:
        route = LineString(item["points"])
        item["walls"] = [
            e["id"]
            for e in elements
            if e["kind"] == "WALL" and route.intersects(e["p"])
        ]
    return dict(
        unit=unit,
        floor=floor,
        hub=top["hub"],
        hrv=hrv,
        required_m3h=round(flow, 4),
        ceiling_m=top_z,
        branches=branches,
        rooms=thermal,
        transfer=transfer,
        references=sources,
        alternatives=[p[0] for p in proposals],
        failures=failures,
        review=review,
        air_only_sum_m3h=round(sum(r["all_air_m3h"] for r in thermal), 3),
    )


REVIEW = [
    "Design days, use, occupancy, envelope, interzone transfer, site heights and orientation need confirmation.",
    "Check outdoor and plant interfaces, smoke separation, structural openings, drainage, insulation, bend radii and maintainability.",
    "Service interfaces are connection envelopes. Check fan curves, coil performance at water temperatures, noise, throws, comfort and controls.",
    "Local coil return and door transfer are analytical. No approval of a return plenum, installed products or common plant.",
    "Pressure uses trial minor losses and a transition allowance. Thermal design-day energy is not metered or annual consumption.",
]


def plan(model, brief):
    loads.validate(brief)
    levels = spaces.parse(model)
    heights = [
        e["z"]
        for e in model["elements"]
        if e["category"] == "area" and e["usage"] == "RESIDENTIAL"
    ]
    if not heights:
        raise ValueError("No residential storeys")
    units = []
    for floor, elements in levels.items():
        homes = spaces.homes(elements)
        faces = spaces.exposure(
            elements, [e for rooms in homes.values() for e in rooms]
        )
        for unit, rooms in homes.items():
            z = rooms[0]["z"]
            u = dwelling(
                elements,
                rooms,
                faces,
                model,
                brief,
                abs(z - min(heights)) < 0.05,
                abs(z - max(heights)) < 0.05,
            )
            units.append(u)
    if not units:
        raise ValueError("No serviceable apartments")
    loads_out = loads.aggregate([r for u in units for r in u["rooms"]])
    return dict(
        building=model["building"],
        units=units,
        performance=loads_out,
        review=REVIEW,
        failures=[u["unit"] + " " + x for u in units for x in u["failures"]],
        construction_approved=False,
    )


def files(model, brief, out):
    m, b, d = [Path(p).resolve() for p in (model, brief, out)]
    if (
        not workspace.allowed(m)
        or not workspace.allowed(b)
        or not workspace.intake_output(d)
    ):
        raise ValueError("Select a project workspace")
    if d.exists():
        raise FileExistsError("Select a fresh output")
    raw = [p.read_bytes() for p in [m, b]]
    return (
        [json.loads(r.decode("utf-8-sig")) for r in raw],
        [hashlib.sha256(r).hexdigest() for r in raw],
        d,
    )


def run(model, brief, out):
    data, hashes, d = files(model, brief, out)
    result = plan(*data)
    result.update(input_sha256=hashes)
    d.parent.mkdir(exist_ok=True, parents=True)
    with d.open("x", encoding="utf8") as f:
        json.dump(result, f, allow_nan=False)
    return dict(
        plan=str(d),
        units=len(result["units"]),
        failed=len(result["failures"]),
        branches=sum(len(u["branches"]) for u in result["units"]),
        construction_approved=False,
    )
