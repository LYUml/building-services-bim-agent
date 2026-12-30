"""Use the project EPW as a sensitivity study, separately from site evidence."""

import csv
import math
from pathlib import Path

from bsa.field.physics import GetTWetBulbFromTDewPoint
from bsa.roomair import energy
from bsa.unit_selection import winter
from bsa.unit_selection.winter import METHOD as METHOD


def samples(path, b):
    """Keep all exact design-DB matches, including hours without air operation."""
    energy.weather(path, b)
    clock = b["simulation"].get("operating_hours", range(1, 25))
    cold = b["loads"]["cold_c"]
    matched = []
    running = []
    missing = []
    with Path(path).open(encoding="latin1", newline="") as f:
        for index, row in enumerate(csv.reader(f), start=-7):
            if index < 1:
                continue
            dry = float(row[6])
            active = int(row[3]) in clock
            same = dry == cold
            if not (same or active and dry <= winter.OUTDOOR_WB[-1]):
                continue
            rec = dict(hour_ending=index, operating=active, dry_c=dry)
            try:
                dp, p = float(row[7]), float(row[9])
                if not -70 < dp <= dry or not 31000 < p < 120000:
                    raise ValueError("Missing EPW dew point or station pressure")
                wb = GetTWetBulbFromTDewPoint(dry, dp, p)
            except (ValueError, IndexError):
                missing.append(rec)
                continue
            rec.update(dew_c=dp, pressure_pa=p, wet_c=wb)
            if same:
                matched.append(rec)
            if active and dry <= winter.OUTDOOR_WB[-1]:
                running.append(rec)
    if energy.sha(path) != b["simulation"]["epw_sha256"]:
        raise ValueError("EPW changed during the winter check")
    return matched, running, missing


def requested(b):
    cfg = (b.get("split") or {}).get("winter_duty")
    return isinstance(cfg, dict) and cfg.get("method") == METHOD


def prepare(b, path):
    """Only enforce the all-hours weather scenario with declared authority."""
    if not requested(b):
        return b
    winter.validate(b)
    if path is None:
        raise ValueError("Supply --weather for the requested winter study")
    matched, _, missing = samples(path, b)
    cold = b["loads"]["cold_c"]
    if not matched or any(x["dry_c"] == cold for x in missing):
        raise ValueError(
            "Need complete EPW dew point and pressure at the exact winter design dry bulb"
        )
    point = min(matched, key=lambda x: x["wet_c"])
    if not winter.OUTDOOR_WB[0] <= point["wet_c"] <= winter.OUTDOOR_WB[-1]:
        raise ValueError("Coincident winter condition outside available charts")
    spec = b["split"]["winter_duty"]
    resolved = dict(
        source=spec["source"], basis=spec["basis"], wet_bulb_c=point["wet_c"]
    )
    return dict(b, split=dict(b["split"], winter_duty=resolved))


def screen(b, study, path, *, selected=False):
    """Compare steady design losses only. Keep the dynamic meter replay separate."""
    matched, running, missing = samples(path, b)
    if selected and (
        not matched or study["outdoor_wb_c"] != min(x["wet_c"] for x in matched)
    ):
        raise ValueError("Wrong coincident winter selection")
    cold = study["outdoor_db_c"]
    clock = b["simulation"].get("operating_hours", range(1, 25))
    times = tuple(
        (b.get("control_study") or {}).get("preheat", {}).get("hours_ending", [])
    )
    circuits = {}
    for k, q in sorted(study["circuits"].items()):
        if "chart" not in q:
            continue
        zone = q["zone"]
        peak = q["indoor_db_c"]
        occupied = b.get("_room_heat_c", {}).get(zone, b["loads"]["heat_c"])
        if peak <= cold:
            raise ValueError(
                "Winter heat loss requires a positive design temperature difference"
            )
        ua = q["load_w"] / (peak - cold)
        worst = None
        gaps = off_design = unknown = reserve = 0
        for rec in running:
            dry, wb = rec["dry_c"], rec["wet_c"]
            hour = 1 + (rec["hour_ending"] - 1) % 24
            db = (
                b.get("_preheat", {}).get(zone, occupied) if hour in times else occupied
            )
            output = winter.net(q["chart"], db, wb)
            if output is None:
                unknown += 1
                continue
            need = max(0, ua * (db - dry))
            balance = min(output, q["rated_w"]) - need
            if balance < 0:
                gaps += 1
                off_design += int(dry < cold)
            if dry >= cold and balance < (study["margin"] - 1) * need:
                reserve += 1
            if worst is None or balance < worst["balance_w"]:
                worst = dict(
                    **rec, room_c=db, loss_w=need, chart_w=output, balance_w=balance
                )
        circuits[k] = dict(
            governing=worst,
            unfactored_shortfall_h=gaps,
            colder_than_design_shortfall_h=off_design,
            within_design_reserve_shortfall_h=reserve,
            outside_chart_h=unknown,
        )
    return dict(
        epw_sha256=b["simulation"]["epw_sha256"],
        selection_uses_epw=selected,
        operating_hours_ending=list(clock),
        design_match_count=len(matched),
        design_operating_match_count=sum(t["operating"] for t in matched),
        minimum_at_design=min(matched, key=lambda x: x["wet_c"], default=None),
        valid_cold_operating_h=len(running),
        missing=missing,
        circuits=circuits,
        status="review",
    )


TITLE = "Cold weather during operating hours"
BOUNDARY = "Steady heat loss excludes startup, internal gains and solar gains. Read simulated unmet time separately."


def fields(k, r):
    worst = r["governing"]
    values = (
        ["-"] * 6
        if worst is None
        else [
            str(worst["hour_ending"]),
            f"{worst['dry_c']:.2f}",
            f"{worst['wet_c']:.2f}",
            f"{worst['loss_w']:.1f}",
            f"{worst['chart_w']:.1f}",
            f"{worst['balance_w']:.1f}",
        ]
    )
    return [
        k,
        *values,
        str(r["unfactored_shortfall_h"]),
        str(r["colder_than_design_shortfall_h"]),
        str(r["within_design_reserve_shortfall_h"]),
        str(r["outside_chart_h"]),
    ]


def exact(study):
    point = study["minimum_at_design"]
    line = f"Design dry bulb matches in EPW   {study['design_match_count']} total   /   {study['design_operating_match_count']} during operation."
    if point:
        line += (
            f"   Lowest wet bulb {point['wet_c']:.2f} C at hour {point['hour_ending']}."
        )
    return line


def coverage(study):
    policy = (
        "Selection uses all design matches."
        if study["selection_uses_epw"]
        else "Weather sensitivity only."
    )
    return f"{study['valid_cold_operating_h']} valid operating hours at or below 6 C dry bulb. {len(study['missing'])} missing weather records in the sample. {policy}"


def pages(study, page, row, txt, ink, rust):
    data = sorted(study["circuits"].items())
    xs = [40, 99, 159, 218, 275, 340, 412, 484, 542, 640, 721]
    for i in range(0, len(data), 12):
        page(TITLE, coverage(study))
        row(
            126,
            xs,
            [
                "Circuit",
                "Hour",
                "DB C",
                "WB C",
                "Loss W",
                "Chart W",
                "Net W",
                "Gap h",
                "Colder gap h",
                "Reserve h",
                "No chart h",
            ],
            True,
        )
        for j, (k, r) in enumerate(data[i : i + 12]):
            row(148 + j * 20, xs, fields(k, r))
        txt(
            37,
            403,
            "Hour is the local hour ending with the least available heat after steady room losses. DB and WB refer to outdoor air.",
            10,
            ink,
            True,
        )
        txt(
            37,
            425,
            "Gap counts hours below the loss before margin. Colder gap is the subset below the project design temperature.",
        )
        txt(
            37,
            445,
            "Reserve counts hours at or above the design temperature without the specified margin. Hours outside the chart remain unresolved.",
        )
        txt(37, 471, exact(study), 10, ink, True)
        txt(37, 496, BOUNDARY, 10, rust, True)
        txt(37, 522, "Weather file SHA-256    " + study["epw_sha256"], 9)


def verify_report(text, study):
    body = " ".join(text.split())
    circuits = study["circuits"]
    if any(
        body.count(" ".join(tag.split())) != math.ceil(len(circuits) / 12)
        for tag in (TITLE, coverage(study), exact(study), BOUNDARY)
    ) or any(body.count(" ".join(fields(k, r))) != 1 for k, r in circuits.items()):
        raise ValueError("Winter weather sensitivity differs from report")
