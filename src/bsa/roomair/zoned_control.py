"""One combined trial for rooms with different thermal responses.

Use the results of the common heating trials to nominate a setting for
each failing room. No change is accepted before both whole-building runs.
"""

import math


def validate(b):
    cfg = b["control_study"]
    if "solar_control" not in cfg:
        return
    authority = cfg["solar_control"]
    s = b["simulation"]
    if (
        not isinstance(authority, dict)
        or set(authority) != {"source", "basis"}
        or authority["basis"] not in ("assumption", "project")
        or not isinstance(authority["source"], str)
        or not authority["source"].isascii()
        or not authority["source"].isprintable()
        or not authority["source"].strip()
        or len(authority["source"]) > 130
        or any(type(s.get(k)) not in (int, float) for k in ("shgc", "variant_shgc"))
        or not 0 < s["variant_shgc"] < s["shgc"] < 1
    ):
        raise ValueError(
            "Provide solar control authority, basis and a lower conditional SHGC"
        )


def warm(zone, limit):
    """Require observed simulated cooling shortfall and a high PMV tail."""
    p = zone["comfort"]
    high = p.get("pmv_p05_p50_p95", [None])[-1]
    return (
        p["status"] == "fail"
        and not p["unavailable_hours"]
        and type(high) in (int, float)
        and math.isfinite(high)
        and high > limit
        and zone["unmet_cooling_h"] > 0
    )


def propose(b, rooms, targets, results):
    from .control_checks import MODES, room_checks

    first = results[0]
    allowed = b["control_study"]
    by = {r["key"]: r for r in rooms}
    heat = {}
    solar = []
    for key in targets:

        def passes(trial):
            return all(
                not room_checks(first[m]["zones"][key], trial[m]["zones"][key])
                for m in MODES
            )

        options = [r for r in results[1:] if r and passes(r)]
        if options:
            best = min(options, key=lambda t: tuple(t[m]["total_kwh"] for m in MODES))
            heat[key] = best["base"]["zones"][key]["heat_c"]
            if heat[key] not in allowed["heating_c"]:
                raise ValueError("Room trial exceeds thermostat authority")
        elif (
            "solar_control" in allowed
            and by[key].get("glass_m2", 0) > 0
            and any(
                warm(first[m]["zones"][key], b["simulation"]["pmv_limit"])
                for m in MODES
            )
        ):
            solar.append(key)
        else:
            # A remaining failure cannot be resolved with the authorised changes.
            return None
    if not solar and len(set(heat.values())) <= 1:
        return None
    return dict(room_heat_c=heat, solar_targets=solar)


def notes(targets, b):
    return {
        k: f"Proposed solar control / SHGC {b['simulation']['variant_shgc']:g} / verify on site"
        for k in targets
    }


def plan_note(level, annual):
    targets = list(
        dict.fromkeys(
            r.get("zone_key", r["key"])
            for r in level["rooms"]
            if r.get("zone_key", r["key"]) in annual["base"].get("solar_targets", [])
        )
    )
    if targets:
        return (
            f"Proposed SHGC {annual['alternative']['shgc']:g}   /   "
            + ", ".join(targets)
            + "   /   Verify glazing on site."
        )


def verify_sheet(export, sheet, level, annual):
    import ezdxf

    x0, y0 = sheet["window"][:2]
    s = sheet["scale"]
    actual = [
        t.dxf.text
        for t in ezdxf.readfile(export).modelspace().query("TEXT")
        if abs((t.dxf.insert.x - x0) / s - 524) < 0.05
        and abs((t.dxf.insert.y - y0) / s - 85) < 0.05
    ]
    expected = plan_note(level, annual)
    if actual != ([expected] if expected else []):
        raise ValueError("Solar control note differs on " + sheet["number"])


def fields(study, k):
    original = study["attempts"][0]["cases"]
    trial = study["attempts"][-1]
    after = trial["cases"]
    return [
        k,
        "Solar" if k in trial["solar_targets"] else "Heat",
        f"{after['base']['rooms'][k]['heat_c']:g}",
        *[
            str(q[m]["rooms"][k]["comfort"])
            for m in ("base", "near_rating")
            for q in (original, after)
        ],
        *[f"{q['base']['rooms'][k]['unmet_h']:.2f}" for q in (original, after)],
    ]


TITLE = "Individual room responses"


def heading(study):
    trial = study["attempts"][-1]
    return (
        "Applied to the proposal"
        if study["selected"] == len(study["attempts"]) - 1
        else "Rejected after whole-building checks"
    ) + (
        f"    /    Candidate window SHGC {study['shgc']:g} to {study['variant_shgc']:g}"
        if trial["solar_targets"]
        else ""
    )


def pages(study, page, row, txt, ink, rust):
    trial = study["attempts"][-1]
    if "room_heat_c" not in trial or "cases" not in trial:
        return
    for i in range(0, len(study["targets"]), 12):
        page(
            TITLE,
            "Occupied hours meeting both comfort criteria at the primary air speed. P and R denote the primary and near-rating cases.",
        )
        txt(36, 118, heading(study), 12, ink, True)
        xs = [40, 112, 190, 268, 357, 446, 535, 621, 720]
        row(
            148,
            xs,
            [
                "Room",
                "Trial",
                "Heat C",
                "P before",
                "P after",
                "R before",
                "R after",
                "Unmet h",
                "Trial h",
            ],
            True,
        )
        for j, k in enumerate(study["targets"][i : i + 12]):
            row(173 + 20 * j, xs, fields(study, k))
        txt(
            36,
            427,
            "Unmet hours combine heating and cooling in the primary calculation. Both speed assumptions and rating cases enter the decision.",
        )
        txt(
            36,
            451,
            "Each heating candidate passed the local checks in a uniform trial. The combined trial repeats all checks across all rooms.",
        )
        if trial["solar_targets"]:
            authority = study["solar_control"]
            txt(
                36,
                476,
                authority["basis"].capitalize() + "    /    " + authority["source"],
                10,
                ink,
                True,
            )
            txt(
                36,
                500,
                "Solar control is conditional. Check glazing, daylight, cost, facade consent and installation. Sizing retains the original design solar gain.",
                10,
                rust,
                True,
            )
            txt(
                36,
                521,
                "The model changes the whole window SHGC in the listed rooms. U-value and visible transmittance stay fixed. Verify actual products.",
            )


def verify_report(content, study):
    trial = study["attempts"][-1]
    if "room_heat_c" not in trial or "cases" not in trial:
        return
    body = " ".join(content.split())
    pages = (len(study["targets"]) + 11) // 12
    if (
        body.count(TITLE) != pages
        or body.count(" ".join(heading(study).split())) != pages
        or any(body.count(" ".join(fields(study, k))) != 1 for k in study["targets"])
        or trial["solar_targets"]
        and " ".join(study["solar_control"]["source"].split()) not in body
    ):
        raise ValueError("Missing or stale room response in performance report")
