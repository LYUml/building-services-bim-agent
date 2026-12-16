"""Screen net winter duty before layout, then check each reopened installation.

The heating column in the UK selection table remains the annual model's
nominal capacity. Never put a derated design point into that column.
"""

from bisect import bisect_left
from functools import lru_cache
import math

from . import rating

# Heating TC, kW converted to W. Source edition, page and exact pair in
# rating.POINTS, document fingerprints in rating.SOURCES. No PI values.
INDOOR_DB = (20, 22, 24, 25)
OUTDOOR_WB = (-15, -10, -5, 0, 6)
NET = {
    "4D133740": (
        (1400, 1700, 2000, 2300, 3200),
        (1360, 1660, 1960, 2260, 3160),
        (1320, 1620, 1920, 2220, 3110),
        (1300, 1600, 1900, 2200, 3090),
    ),
    "4D133725": (
        (1750, 2120, 2500, 2870, 4000),
        (1700, 2070, 2450, 2820, 3940),
        (1650, 2030, 2400, 2780, 3890),
        (1630, 2010, 2380, 2760, 3860),
    ),
    "3D110080C": (
        (2530, 3070, 3620, 4160, 5800),
        (2460, 3010, 3550, 4100, 5720),
        (2400, 2940, 3490, 4030, 5640),
        (2360, 2910, 3450, 4000, 5600),
    ),
    "3D110081C": (
        (3180, 3870, 4550, 5230, 7000),
        (3100, 3780, 4470, 5150, 6900),
        (3020, 3700, 4380, 5070, 6810),
        (2970, 3660, 4340, 5030, 6760),
    ),
}
# A non-serializable identity used only while replaying a sealed historical
# installation, before running a new selection against the current brief.
PRIOR_NOMINAL = object()


def _number(x):
    return type(x) in (int, float) and math.isfinite(x)


def validate(b):
    cfg = b.get("split") or {}
    if "winter_duty" not in cfg:
        return
    v = cfg["winter_duty"]
    from .winter_weather import METHOD

    weather = isinstance(v, dict) and v.get("method") == METHOD
    if (
        not isinstance(v, dict)
        or set(v) != {"basis", "source", "method" if weather else "wet_bulb_c"}
        or v["basis"] not in ("assumption", "project")
        or not isinstance(v["source"], str)
        or not v["source"].strip()
        or not v["source"].isprintable()
        or len(v["source"]) > 200
        or not _number(b["loads"].get("cold_c"))
        or (weather and v["basis"] != "assumption")
        or (
            not weather
            and (
                not _number(v["wet_bulb_c"])
                or not -273.15 < v["wet_bulb_c"] <= b["loads"]["cold_c"]
            )
        )
    ):
        raise ValueError(
            "Specify the source, basis and coincident winter wet bulb at or below the outdoor dry bulb"
        )


def _line(x, grid, values):
    j = max(1, bisect_left(grid, x))
    return values[j - 1] + (values[j] - values[j - 1]) * (
        (x - grid[j - 1]) / (grid[j] - grid[j - 1])
    )


@lru_cache(maxsize=1024)
def net(chart, db, wb):
    if not (
        INDOOR_DB[0] <= db <= INDOOR_DB[-1] and OUTDOOR_WB[0] <= wb <= OUTDOOR_WB[-1]
    ):
        return None
    return _line(db, INDOOR_DB, [_line(wb, OUTDOOR_WB, row) for row in NET[chart]])


def conditions(b, room=None):
    """A missing coincident WB permits rejection at the favourable edge only."""
    if not b.get("split") or PRIOR_NOMINAL in b:
        return None
    if b.get("references", {}).get("units_sha256") != rating.UK:
        return None
    from bsa.roomair.design import sizing_heat

    validate(b)
    dry = b["loads"].get("cold_c")
    if not _number(dry) or not _number(b["loads"].get("heat_c")):
        return None
    room = room or {}
    key = room.get("zone_key", room.get("key"))
    db = sizing_heat({"key": key}, b)
    basis = b["split"].get("winter_duty")
    # The preliminary IFC scope is built without a weather file.
    wb = basis.get("wet_bulb_c", dry) if basis else dry
    return db, wb


def point(row, temperatures):
    if temperatures is None:
        return None
    ref = rating.POINTS.get(tuple(row[:2]))
    if not ref or (row[2], row[3], row[5]) != ref[:3] or row[4] != NET[ref[8]][0][-1]:
        raise ValueError(
            "Pair, selection duty or high airflow differs from the cited winter catalogue"
        )
    return net(ref[8], *temperatures)


def shortfall(b, zone, previous, load):
    old = (previous["indoor"], previous["outdoor"])
    row = next((d for d in b["devices"] if tuple(d[:2]) == old), None)
    if row:
        tc = point(row, conditions(b, zone))
        need = load["heating_w"] * b["loads"]["margin"]
        if tc is not None and tc < need <= row[4]:
            return f"{old[0]} winter shortfall {need - tc:.1f} W per pair at chart conditions"
    return None


def study(rows, service, b):
    """Rebuild the equipment decision at the final controls and actual pipe routes."""
    from bsa.roomair import capacity

    spec = b["split"].get("winter_duty")
    results = {}
    sources = {}
    for r in rows:
        k = r["key"]
        route = service["rooms"][k]
        pair = (r["indoor"], r["outdoor"])
        if (
            k in results
            or route["outdoor"] != pair[1]
            or r.get("zone_key", k) != route.get("zone_key", k)
        ):
            raise ValueError("Winter circuit identity mismatch " + k)
        temps = conditions(b, r)
        required = capacity.targets(r, b["loads"]["margin"])
        selected = capacity.select(required, b["devices"], temperatures=temps)
        if tuple(selected[:2]) != pair or not math.isclose(
            r["q_lps"], selected[5], abs_tol=1e-5
        ):
            raise ValueError("Reopened pair or flow differs from winter selection " + k)
        value = point(selected, temps)
        pipes = route["refrigerant"]
        rec = dict(
            zone=r.get("zone_key", k),
            indoor=pair[0],
            outdoor=pair[1],
            load_w=r["heating_w"],
            required_w=required["heating_w"],
            rated_w=selected[4],
            net_w=value,
            limit_w=None if value is None else min(selected[4], value),
            indoor_db_c=temps[0] if temps else None,
            liquid_m=pipes["liquid_m"],
            gas_m=pipes["gas_m"],
            lift_m=pipes["lift_m"],
            status="review",
            rejected=[],
        )
        results[k] = rec
        if temps is None or value is None:
            rec["reason"] = (
                "No pinned pair or project temperatures"
                if temps is None
                else "Outside the interpolation range"
            )
            continue
        rec["headroom_w"] = rec["limit_w"] - rec["required_w"]
        for device in sorted(b["devices"], key=lambda v: v[2]):
            ref = rating.POINTS[tuple(device[:2])]
            flow, book, page, chart = ref[5:9]
            url, sha = rating.SOURCES[book]
            sources[book] = dict(url=url, sha256=sha)
            details = dict(chart=chart, book=book, page=page, airflow_m3_min=flow)
            if device == selected:
                rec.update(details)
                break
            nominal = capacity.available(device)
            if all(nominal[q] >= v for q, v in required.items()):
                at_point = point(device, temps)
                rec["rejected"].append(
                    dict(
                        **details,
                        indoor=device[0],
                        outdoor=device[1],
                        net_w=at_point,
                        deficit_w=rec["required_w"] - at_point,
                    )
                )
    if not results or results.keys() != service["rooms"].keys():
        raise ValueError("Incomplete winter circuit inventory")
    return dict(
        circuits=results,
        outdoor_db_c=b["loads"]["cold_c"],
        margin=b["loads"]["margin"],
        outdoor_wb_c=spec["wet_bulb_c"] if spec else None,
        basis=spec["basis"] if spec else "saturation_bound",
        source=spec["source"]
        if spec
        else "Coincident wet bulb unknown. Dry bulb bounds the chart screen only.",
        selection_sha256=b["references"].get("units_sha256"),
        sources=sources,
        reference_line_m=5,
        reference_lift_m=0,
        status="review",
        installation_verified=False,
    )


TITLE = "Winter output at the proposed duty"
CAUTION = "Review only. Check defrost, field airflow and line corrections before approving the installation."


def _caption(study):
    outdoor = study["outdoor_db_c"]
    wb = study["outdoor_wb_c"]
    condition = (
        "Coincident wet bulb unknown. The dry bulb gives a favourable screen within the chart."
        if wb is None
        else f"Coincident wet bulb {wb:g} C ({study['basis']})."
    )
    return f"Outdoor dry bulb {outdoor:g} C. {condition} Required heat includes a {study['margin']:g} load factor."


def _fields(k, r):
    def n(field):
        return "-" if r.get(field) is None else f"{r[field]:.1f}"

    return [
        k,
        r["indoor"] + " / " + r["outdoor"],
        n("indoor_db_c"),
        n("required_w"),
        n("rated_w"),
        n("net_w"),
        n("headroom_w"),
        f"{r['liquid_m']:.2f} / {r['gas_m']:.2f} / {r['lift_m']:.2f}",
    ]


def _note(k, r):
    if "reason" in r:
        return f"{k}   " + r["reason"] + ". Obtain winter data for the proposed pair."
    label = f"{k}   {r['book']} p. {r['page']}   {r['chart']}   {r['airflow_m3_min']:g} m3/min"
    if r["rejected"]:
        label += "   Winter shortfall   " + ", ".join(
            f"{p['indoor']} {p['deficit_w']:.1f} W" for p in r["rejected"]
        )
    return label


def pages(study, page, row, txt, ink, rust):
    circuits = sorted(study["circuits"].items())
    xs = [40, 95, 246, 318, 397, 466, 537, 630]
    for i in range(0, len(circuits), 8):
        page(TITLE, _caption(study))
        row(
            123,
            xs,
            [
                "Circuit",
                "Indoor / outdoor",
                "Room C",
                "Need W",
                "Rated W",
                "Chart W",
                "Balance W",
                "Liquid / gas / lift   m",
            ],
            True,
        )
        for j, (k, r) in enumerate(circuits[i : i + 8]):
            y = 147 + 42 * j
            row(y, xs, _fields(k, r))
            txt(
                40,
                y + 15,
                _note(k, r),
                9,
                rust if r["rejected"] or "reason" in r else ink,
            )
        txt(
            37,
            486,
            "The chart uses entering indoor dry bulb, outdoor wet bulb, a 5 m line and zero lift. The balance uses the lower of rated and chart output.",
        )
        txt(
            37,
            505,
            "A dash indicates missing evidence. The annual model retains its nominal rating. Pipe lengths and lift come from the reopened model.",
        )
        txt(37, 529, CAUTION, 10, rust, True)


def verify_report(text, study):
    body = " ".join(text.split())
    rows = study["circuits"]
    if any(
        body.count(tag) != math.ceil(len(rows) / 8)
        for tag in (TITLE, _caption(study), CAUTION)
    ) or any(
        body.count(" ".join(_fields(k, r))) != 1
        or body.count(" ".join(_note(k, r).split())) != 1
        for k, r in rows.items()
    ):
        raise ValueError("Winter duty, equipment or qualification differs from report")
