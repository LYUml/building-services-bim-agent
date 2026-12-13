"""Independently reproduce the seasonal comparison on the controlled KIT issue."""

from argparse import ArgumentParser
from datetime import date, timedelta
from pathlib import Path
import json

import ezdxf
import numpy as np
from pypdf import PdfReader
from pythermalcomfort.models import pmv_ppd_iso
from check_program import read, require
from check_shared_annual import calculate, close
from check_wall_cells import issued
from measurements import annual


def sample(source, proposal):
    data = {}
    outcome = calculate(source, proposal, hourly=data)
    require(not outcome["failed"], "Annual services")
    result, details = annual(
        data,
        {key: dict(occupied_ending_hours=list(range(9, 18))) for key in data["zones"]},
    )
    proof = read(source / "balance.json")
    require(close(result["peak_kw"], proof["hvac_peak_hour_kw"]), "peak demand")
    for k, r in details.items():
        r["heater_kwh"] = proof["zones"][k]["trim_kwh"]
    result["local_kwh"] = round(sum(r["heater_kwh"] for r in details.values()), 6)
    return data, result, details


def reversal(data):
    periods = np.repeat(
        [5 <= (date(2025, 1, 1) + timedelta(days=i)).month <= 9 for i in range(365)], 24
    )
    work = np.isin(np.arange(8760) % 24, range(8, 17))
    evidence = {}
    for tag, mask, clo in (("summer", periods, 0.6), ("winter", ~periods, 1.0)):
        t, mrt, rh = [
            np.asarray(data[k])[work & mask] for k in ("db_c", "mrt_c", "rh_pct")
        ]
        evidence[tag] = []
        for vr in (0.1, 0.2):
            pc = pmv_ppd_iso(
                tdb=t,
                tr=mrt,
                vr=vr,
                rh=rh,
                met=1.1,
                clo=clo,
                round_output=False,
                limit_inputs=True,
            )
            require(
                np.isfinite(pc.pmv).all() and np.isfinite(pc.ppd).all(),
                "Unrated sample",
            )
            bad = (pc.ppd > 10) | (abs(pc.pmv) > 0.5)
            evidence[tag].append(
                dict(
                    warm=int((bad & (pc.pmv > 0)).sum()),
                    cold=int((bad & (pc.pmv < 0)).sum()),
                )
            )
    if all(
        sum(side * (r["warm"] - r["cold"]) for r in evidence[tag]) > 0
        for side, tag in [(1, "winter"), (-1, "summer")]
    ):
        return evidence


def audit(root, folder):
    d = folder / "issued"
    f = d / "study"
    report = issued(root, folder, same_annual=False)
    rec = read(f / "comparison.json")
    require(rec == read(folder / "design.json.study/comparison.json"), "default study")
    require(
        report["selected"] == "seasonal" and rec["search_policy"] == "seasonal-trim/1",
        "selection",
    )
    trial = rec["attempts"]["seasonal"]
    require(
        trial["parent"] == "selective" and not trial["effect"]["holds"],
        "qualified fixed request",
    )
    base = read(f / "selective.json")
    require(base == read(root / "air-1/issued/plan.json"), "fixed design changed")
    new = read(d / "plan.json")
    changes = {}
    affected = set()
    for unit in new["banks"]:
        if settings := unit.pop("seasonal_trim", {}):
            changes.update(settings)
            affected.update(unit["rooms"])
    require(base == new, "unexpected physical or control change")
    zones = {r["id"]: r["number"] for r in base["scope"]["rooms"].values()}
    number = {k: zones[r["id"]] for u in base["banks"] for k, r in u["rooms"].items()}
    raw, before, rooms = sample(f / "selective", base)
    _, after, new_rooms = sample(d / "annual", read(d / "performance.json"))
    _, sim, proposed = sample(f / "seasonal", read(f / "seasonal.json"))
    require(
        proposed.keys() == new_rooms.keys()
        and close(sim["hvac_kwh"], after["hvac_kwh"], 0.1)
        and all(close(sim[k], after[k]) for k in sim if k != "hvac_kwh"),
        "annual reproduction",
    )
    require(
        after["hvac_kwh"] < before["hvac_kwh"] - 0.1
        and after["peak_kw"] <= before["peak_kw"] * 1.01,
        "peak and energy constraints",
    )
    require(after["comfort_pct"] >= before["comfort_pct"], "minimum comfort")
    candidates = {}
    for u in base["banks"]:
        for key, t in u.get("trim_target", {}).items():
            if 0.15 < t < 0.85 and rooms[key]["heater_kwh"] > 0:
                reason = reversal(raw["zones"][key])
                if reason:
                    candidates[key] = reason
    require(
        candidates and candidates == trial["seasonal_evidence"],
        "wrong seasonal symptoms",
    )
    require(
        changes == {k: dict(winter=0.15, summer=0.85) for k in candidates},
        "affected rooms",
    )
    message = "Oct-Apr 23.15 C / May-Sep 23.85 C"
    labels = ", ".join(sorted(number[k] for k in changes))
    require(
        read(d / "reopened.json")["survey"]["control"]
        == {k: "Heat trim " + message for k in changes},
        "RVT controls",
    )
    tags = [
        " ".join(t.dxf.text.split())
        for t in ezdxf.readfile(d / "M-601/reopened/source-export.dxf")
        .modelspace()
        .query("TEXT")
        if t.dxf.layer == "H-NOTE"
    ]
    require(tags.count(message + " | " + labels) == 1, "DWG controls")
    body = " ".join(
        " ".join(
            p.extract_text() for p in PdfReader(d / "Performance.pdf").pages
        ).split()
    )
    program = (d / "annual/model.idf").read_text()
    calendar = "IF (Month >= 5) && (Month <= 9)"
    require(program.count(calendar) == len(changes), "controller count")
    for k in changes:

        def request(t):
            return f"SET Want{k} = {23 + t:.8f} + ((H{k} + ({t:.8f} * Gradient)) / Capacity)"

        require(
            ",".join((calendar, request(0.85), "ELSE", request(0.15), "ENDIF"))
            in program,
            "EMS " + k,
        )
    delta = after["hvac_kwh"] - before["hvac_kwh"]
    peak = after["peak_kw"] - before["peak_kw"]
    effect = trial["effect"]
    require(
        close(sim["hvac_kwh"] - before["hvac_kwh"], effect["delta_kwh"])
        and close(peak, effect["delta_peak_kw"]),
        "study delta",
    )
    require(
        "Annual HVAC change %+.1f kWh" % delta in body
        and "Peak hour change %+.4f kW" % peak in body,
        "report totals",
    )
    rows = {}
    changed = set()
    for k, r in rooms.items():
        now = new_rooms[k]
        require(
            now["inside_h"] == proposed[k]["inside_h"]
            and close(
                [now["unmet_h"], now["heater_kwh"]],
                [proposed[k]["unmet_h"], proposed[k]["heater_kwh"]],
            ),
            "reopened zone " + k,
        )
        hours = [v - w for v, w in zip(now["inside_h"], r["inside_h"], strict=True)]
        unmet = now["unmet_h"] - r["unmet_h"]
        local = now["heater_kwh"] - r["heater_kwh"]
        require(min(hours) >= -1 and unmet <= 1e-6, "nearby room " + k)
        if k not in affected:
            require(
                hours == [0, 0] and abs(unmet) <= 1e-6 and abs(local) <= 0.1,
                "unaffected bank " + k,
            )
        if hours != [0, 0] or abs(unmet) > 1e-6 or abs(local) > 1e-6:
            changed.add(k)
            row = effect["rooms"][k]
            require(
                row["inside_h"] == hours
                and close([unmet, local], [row["unmet_h"], row["trim_kwh"]]),
                "ledger " + k,
            )
        if k in changes or k in changed:
            cells = "- - - -"
            if k in changes:
                warm = sum(v["warm"] for v in candidates[k]["winter"])
                cold = sum(v["cold"] for v in candidates[k]["summer"])
                cells = f"23.15 23.85 {warm} {cold}"
            require(
                f"{number[k]} {k} {cells} {hours[0]:+d} {hours[1]:+d} {local:.3f}"
                in body,
                "report " + k,
            )
        rows[number[k]] = dict(
            id=k,
            inside_h=now["inside_h"],
            change_h=hours,
            unmet_h=now["unmet_h"],
            heater_change_kwh=round(local, 6),
        )
    require(changed == set(effect["rooms"]), "effect completeness")
    return dict(
        delivery=report,
        fixed=before,
        seasonal=after,
        change_pct=round(100 * delta / before["hvac_kwh"], 4),
        controls=labels,
        rooms=rows,
        measured=False,
    )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.root, args.folder), indent=2, allow_nan=False))
