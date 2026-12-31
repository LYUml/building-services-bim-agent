"""Design a straight outdoor gravity branch to a proposed local air break.

This is the packaged air handler's outlet downstream of its internal pan and
trap. A project must authorise the boundary, available tapping and clearance.
"""

from collections import Counter
import math

import shapely as sh

from . import drain_hydraulics, service_clearance

RECEIVER = (0.105, 0.13, 0.16)
SIZING = "All available cooling capacity as latent heat"
SCOPE = "Study connection after the unit trap. Confirm pressure seal, access, freeze protection and downstream waste on site."


def validate(cfg):
    fields = {
        "grade",
        "manning_n",
        "density_kg_m3",
        "tap_above_base_m",
        "receiver_access_m",
    }

    def positive(v):
        return type(v) in (int, float) and math.isfinite(v) and v > 0

    if (
        not isinstance(cfg, dict)
        or set(cfg) != fields | {"basis", "source", "runs_m", "boundary"}
        or cfg["basis"] not in ("assumption", "brief")
        or not isinstance(cfg["source"], str)
        or not cfg["source"].strip()
        or cfg["boundary"] != "trapped_outlet_to_proposed_air_break"
        or not all(positive(cfg[k]) for k in fields)
        or cfg["grade"] < drain_hydraulics.MIN_GRADE
        or not isinstance(cfg["runs_m"], list)
        or not cfg["runs_m"]
        or not all(positive(x) for x in cfg["runs_m"])
    ):
        raise ValueError(
            "Specify gravity drain basis, trapped outlet, runs, slope and air break clearance"
        )


def capacity(kw, latent_heat, cfg, run, fall, bore_mm):
    if not all(
        math.isfinite(x) and x > 0 for x in (kw, latent_heat, run, fall, bore_mm)
    ):
        raise ValueError("Invalid condensate load or gravity branch")
    slope = fall / run
    if slope < max(cfg["grade"], drain_hydraulics.MIN_GRADE) - 1e-8:
        raise ValueError("Condensate fall is below the design requirement")
    demand = kw * 3_600_000 / latent_heat * 1000 / cfg["density_kg_m3"]
    available = drain_hydraulics.half_full_lph(bore_mm / 1000, slope, cfg["manning_n"])
    if available < demand:
        raise ValueError("Gravity branch cannot carry the full latent duty")
    return dict(
        sizing=SIZING,
        cooling_kw_th=kw,
        bore_mm=bore_mm,
        run_m=run,
        fall_mm=fall * 1000,
        grade=slope,
        duty_lph=demand,
        half_full_lph=available,
    )


def reserved(a, b, cfg):
    # A conservative rectangular sweep of the exposed pipe, receptor and
    # access zone. Include the actual occupied Z band rather than plan alone.
    x, y, z = b
    sign = 1 if y > a[1] else -1
    r = cfg["receiver_access_m"]
    if abs(y - a[1]) <= r:
        raise ValueError("No space for air-break access")
    end = y + sign * (RECEIVER[1] + r)
    w = RECEIVER[0] / 2 + r
    return (
        sh.box(x - w, min(a[1], end), x + w, max(a[1], end)),
        z - RECEIVER[2] / 2 - r,
        max(z + RECEIVER[2] / 2 + r, a[2] + 0.013),
    )


def candidate(node, sign, run, unit, latent, cfg):
    x, y, z = node["xyz"]
    width, depth, height = node["size"]
    offset = cfg["tap_above_base_m"]
    if not (
        0.026 <= offset <= height - 0.026 and width >= 0.052 and node["angle"] == 0
    ):
        raise ValueError("Check condensate connection at unit casing")
    start = [x, y + sign * depth / 2, z - height / 2 + offset]
    end = [x, start[1] + sign * run, start[2] - run * cfg["grade"]]
    bounds = reserved(start, end, cfg)
    hydraulics = capacity(unit["cooling_kw"], latent, cfg, run, start[2] - end[2], 20.0)
    return dict(start=start, end=end, sign=sign, **hydraulics), bounds


def routes(banks, b, obstacles):
    cfg = b["shared_air"]["condensate"]
    validate(cfg)
    units = {u["id"]: u for u in b["shared_air"]["units"]}
    solids = [c for bank in banks for c in service_clearance.solids(bank["network"])]
    clearance = b["shared_air"]["clearance_m"]

    def conflict(bounds, others, source):
        poly, z, h = bounds
        for mark, shape, low, high in others:
            if (
                mark != source
                and max(z, low) < min(h, high) + clearance
                and poly.distance(shape) < clearance
            ):
                return mark
        return None

    options = {}
    rejected = Counter()
    for bank in banks:
        source = "AH" + bank["tag"]
        node = bank["network"]["nodes"][source]
        options[source] = []
        for length in sorted(set(cfg["runs_m"])):
            for sign in (1, -1):
                try:
                    item, bounds = candidate(
                        node,
                        sign,
                        length,
                        units[bank["unit"]],
                        b["loads"]["latent_heat"],
                        cfg,
                    )
                except ValueError as error:
                    rejected[source + " / " + str(error)] += 1
                    continue
                blocked = conflict(bounds, solids, source) or conflict(
                    bounds, obstacles, None
                )
                if blocked:
                    rejected[source + " / blocked by " + blocked] += 1
                else:
                    options[source].append((item, bounds))
        if not options[source]:
            raise ValueError(
                "No available condensate connection for "
                + source
                + " / "
                + next(k for k in rejected if k.startswith(source + " /"))
            )
    order = sorted(options, key=lambda k: (len(options[k]), k))

    def assign(index, used):
        if index == len(order):
            return {}
        source = order[index]
        for item, bounds in options[source]:
            other = conflict(bounds, used, None)
            if other:
                rejected[source + " / conflicts with " + other] += 1
                continue
            remaining = assign(index + 1, [*used, (source, *bounds)])
            if remaining is not None:
                remaining[source] = item
                return remaining
        return None

    selected = assign(0, [])
    if selected is None:
        raise ValueError("No simultaneous condensate and access layout")
    return dict(
        lines=dict(sorted(selected.items())),
        rejected=dict(rejected),
        scope=SCOPE,
        field_verified=False,
        basis=cfg["basis"],
        source=cfg["source"],
    )


def architecture(m):
    return [
        (el["id"], sh.from_wkt(el["wkt"]), el["z"], el["z"] + el["h"])
        for el in m["elements"]
    ]


def compare_annual(live, b):
    if "condensate" not in live:
        return
    units = live["annual"]["systems"]
    lines = live["condensate"]["lines"]
    if set(units) != set(lines):
        raise ValueError("Condensate simulation units differ")
    density = b["shared_air"]["condensate"]["density_kg_m3"]
    for mark, result in units.items():
        peak = result["peak_drain_kg_h"] * 1000 / density
        if not 0 <= peak <= lines[mark]["duty_lph"] + 1e-6:
            raise ValueError("Simulated condensate exceeds design " + mark)
        lines[mark].update(peak_lph=peak, annual_kg=result["drain_kg"])
