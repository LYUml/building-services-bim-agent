"""Grid upper bounds for one horizontal isothermal outlet, before local siting."""

import math
import numpy as np

from bsa.field import spaces
from bsa.air_coverage import SightGrid, coverage, throw_grid
from bsa.roomair.air_path import diffuser
from . import terminal_catalogue as terminals


def upper(points, radius):
    """A disk cuts each row in one interval of length at most twice its radius.

    Permit each row to place that interval independently. Count the most points
    in any such interval. Repeat over columns and use the tighter upper bound.
    Visibility, ceiling access and walls can only reduce the attainable count.
    """
    p = np.asarray(points, dtype=float)
    if (
        p.ndim != 2
        or p.shape[1] != 2
        or not len(p)
        or not np.isfinite(p).all()
        or not math.isfinite(radius)
        or radius <= 0
    ):
        raise ValueError("Finite reach and a nonempty XY grid required")
    bounds = []
    for axis in (0, 1):
        lines = {}
        for a, b in p[:, [axis, 1 - axis]]:
            lines.setdefault(a, []).append(b)
        count = 0
        for coords in lines.values():
            values = np.sort(coords)
            right = np.searchsorted(values, values + 2 * radius + 1e-9, side="right")
            count += int(np.max(right - np.arange(len(values))))
        bounds.append(count)
    return min(bounds)


def misses(item):
    return sum(
        q["status"] != "pass" for q in item.get("row", {}).get("speed_checks", [])
    )


def use_network(b):
    cfg = b["split"]
    return bool(
        cfg.get("low_tap_reach")
        and cfg.get("low_fan_network", "scope" in b.get("ifc", {}))
    )


def duty(room, coords, fan, b, sight=None):
    """Both L curves at a fixed H trim. Check rail offsets in either order."""

    low = fan["low_fan"]
    if not all(low[k] for k in ("clean", "loaded")):
        return dict(status="Outside", field_verified=False)
    if sight is None:
        sight = SightGrid(spaces.polygon(room))
    x, y, u, v = coords
    span = math.dist((x, y), (u, v))
    delta = b["split"]["setout_tolerance_m"] / span
    offsets = [(x + s * (y - v) * delta, y - s * (x - u) * delta) for s in (-1, 0, 1)]
    radii = [low[k]["t50_m"] for k in ("clean", "loaded")]
    trials = [
        coverage(sight.room, sight.points, pt, radii, stable=True, sight=sight)
        for pt in offsets
    ]
    clean, loaded = map(min, zip(*trials, strict=True))
    return dict(
        status="Check"
        if min(clean, loaded) < b["limits"]["minimum_coverage"]
        else "Model",
        field_verified=False,
        tolerance_mm=round(delta * span * 1000, 6),
        clean=clean,
        loaded=loaded,
        clean_lps=round(low["clean"]["lps"], 6),
        loaded_lps=round(low["loaded"]["lps"], 6),
    )


def network_miss(item):
    return int(
        item.get("row", {}).get("low_duty", {}).get("status", "Model") != "Model"
    )


def priority(item):
    return misses(item), network_miss(item)


def rank(item):
    return item["ok"], -misses(item), -network_miss(item), item["score"]


def assess(room, t, b):
    points = throw_grid(spaces.polygon(room))
    goal = math.ceil(b["limits"]["minimum_coverage"] * len(points))
    device = next(d for d in b["devices"] if d[0] == t["indoor"])
    selected = t.get("terminal", "TMRA")
    options = {}
    for model in terminals.models(b):
        try:
            terminals.check(b, model, device, room)
        except ValueError as e:
            options[model] = dict(reason=str(e))
            continue
        trials = []
        for step in t["speed_checks"]:
            q = step["q_lps"]
            try:
                curve = terminals.rows(model, device[8])
                table = {str(device[8]): [[r[0], r[3], r[4]] for r in curve]}
                radius, _ = diffuser(q, device[8], table)
            except ValueError as e:
                trials.append(dict(lps=q, reason=str(e)))
                continue
            bound = upper(points, radius)
            trials.append(
                dict(
                    lps=q,
                    t50_m=radius,
                    upper_points=bound,
                    minimum_outlets=math.ceil(goal / bound),
                    one_insufficient=bound < goal,
                )
            )
        options[model] = dict(tests=trials)
    if selected not in options or "tests" not in options[selected]:
        raise ValueError("Unverified outlet selection")
    for calc, actual in zip(options[selected]["tests"], t["speed_checks"], strict=True):
        if "coverage" in actual and (
            round(actual["coverage"] * len(points)) > calc.get("upper_points", -1)
            or not math.isclose(actual["t50_m"], calc["t50_m"])
        ):
            raise ValueError("Measured grid result exceeds diffuser bound")
    failed = [v["q_lps"] for v in t["speed_checks"] if v["status"] != "pass"]
    eliminated = [
        model
        for model, v in options.items()
        if any(row.get("one_insufficient") for row in v.get("tests", []))
    ]
    action = (
        "Change model or redesign for multiple outlets"
        if selected in eliminated
        else "Review siting, duty and verified throw"
        if failed
        else "Fixed flow tests pass"
    )
    return dict(
        grid_points=len(points),
        required_points=goal,
        selected=selected,
        failed_lps=failed,
        insufficient_single=eliminated,
        options=options,
        action=action,
    )


def study(rooms, rows, b, *, network=False):
    result = {}
    for z, t in zip(rooms, rows, strict=True):
        if t.get("speed_checks"):
            entry = assess(z, t, b)
            if "zone_key" in z:
                entry["zone_key"] = z["zone_key"]
            if network:
                entry["low_duty"] = t["low_duty"]
                if t["low_duty"]["status"] != "Model" and not entry["failed_lps"]:
                    entry["action"] = "Check L duty, filter resistance and coverage"
            result[z["key"]] = entry
    return result


def fields(results):
    for k, t in results.items():
        for model, spec in t["options"].items():
            tested = [v for v in spec.get("tests", []) if "upper_points" in v]
            if not tested:
                continue
            q = min(tested, key=lambda a: a["upper_points"])
            yield [
                k,
                model,
                "Yes" if model == t["selected"] else "-",
                f"{q['lps']:g}",
                f"{q['t50_m']:.3f}",
                str(t["grid_points"]),
                str(t["required_points"]),
                str(q["upper_points"]),
                "Insufficient" if q["one_insufficient"] else "Check layout",
            ]


TITLE = "Can one outlet cover the room?"
SECTOR_TITLE = "Can one outlet cover its service sector?"


def title(results):
    return SECTOR_TITLE if any("zone_key" in t for t in results.values()) else TITLE


NETWORK_TITLE = "Reduced-speed coverage at setting-out limits"


def duties(results):
    for k, t in results.items():
        if "low_duty" in t:
            v = t["low_duty"]
            yield [
                k,
                t["selected"],
                *[
                    f"{v[key]:.2f}" if key in v else "-"
                    for key in ("clean_lps", "loaded_lps")
                ],
                *[
                    f"{100 * v[key]:.2f}%" if key in v else "-"
                    for key in ("clean", "loaded")
                ],
                f"{v['tolerance_mm']:g}" if "tolerance_mm" in v else "-",
                v["status"],
            ]


def pages(results, page, row, txt, ink, rust):
    reviewed = list(duties(results))
    for first in range(0, len(reviewed), 12):
        page(
            NETWORK_TITLE,
            "Predicted L tap with H balancing retained. Each coverage value is the minimum over centre and both depth offsets.",
        )
        pos = [40, 123, 222, 323, 421, 526, 625, 729]
        row(
            120,
            pos,
            [
                "Zone",
                "Outlet",
                "Clean L/s",
                "Filter L/s",
                "Clean",
                "Filter",
                "Offset mm",
                "Result",
            ],
            True,
        )
        for j, line in enumerate(reviewed[first : first + 12]):
            row(148 + 20 * j, pos, line)
        txt(37, 423, "Selection priority", 13, ink, True)
        txt(
            37,
            451,
            "Among retained options, reduce failed fixed-speed tests first, then unresolved L duties and coverage checks before minimising changes.",
        )
        txt(
            37,
            471,
            "Model means both intersections are inside the supported curves and all three positions meet the project coverage target.",
        )
        txt(
            37,
            491,
            "Check indicates a coverage shortfall. Outside indicates an unsupported operating point. Confirm controls, filter and balance on site.",
            10,
            rust,
        )
        txt(
            37,
            511,
            "This sensitivity uses the same duct length and trim throughout. Test actual velocities and comfort after installation.",
            10,
            rust,
        )
    values = list(fields(results))
    for start in range(0, len(values), 12):
        page(
            title(results),
            "Fixed cooling flows. Each compatible model is shown at its most restrictive tabulated or interpolated throw.",
        )
        xs = [40, 100, 180, 260, 330, 405, 475, 552, 657]
        row(
            120,
            xs,
            [
                "Zone",
                "Model",
                "Chosen",
                "L/s",
                "T50 m",
                "Points",
                "Required",
                "Upper bound",
                "One outlet",
            ],
            True,
        )
        for j, line in enumerate(values[start : start + 12]):
            row(148 + j * 20, xs, line)
        txt(36, 422, "Interpreting the bound", 13, ink, True)
        txt(
            36,
            450,
            "Each grid row gets the most favourable interval of twice the throw. Repeat for columns and take the smaller total.",
        )
        txt(
            36,
            470,
            "If the bound is below the requirement, moving this single outlet cannot meet the target. Change the terminal or redesign the distribution.",
        )
        txt(
            36,
            490,
            "A higher bound still needs a feasible position. See fan speed sensitivity for actual grid counts as percentages at the design location.",
        )
        txt(
            36,
            510,
            "Review out-of-range flows and verify cooling performance in operation. The bound does not measure occupied-zone air speed.",
            10,
            rust,
        )


def verify(text, results):
    body = " ".join(text.split())
    network = list(duties(results))
    if network and (
        NETWORK_TITLE not in body or any(body.count(" ".join(v)) != 1 for v in network)
    ):
        raise ValueError("Check reduced-speed coverage and duty")
    values = list(fields(results))
    if values and (
        title(results) not in body or any(body.count(" ".join(v)) != 1 for v in values)
    ):
        raise ValueError("Check the single-outlet coverage comparison")
