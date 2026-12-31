"""Cooling traverse and balancing records. Measurements remain separate from the forecast."""

from datetime import date
from hashlib import sha256
from importlib.util import find_spec
import json
import math
import os
from pathlib import Path

import shapely as sh

from bsa import workspace
from bsa.field import spaces
from bsa.roomair.energy import sha

CRITERIA = dict(
    flow_tolerance=0.10,
    imbalance_fraction=0.10,
    static_tolerance_pa=5.0,
    min_in_band=0.80,
    edt_c=[-1.5, 1.0],
    max_air_speed_ms_exclusive=0.35,
    basis="Project cooling traverse only. SI EDT per AIRAH Feb 2014 Eq. 1, ASHRAE Handbook Applications 2015 ch.57. Verify sampling and calibration separately.",
)


def draft_check(temperature, control, speed):
    """Apply the same project screen to a point or a simultaneous sample."""
    draft = temperature - control - 8 * (speed - 0.15)
    lo, hi = CRITERIA["edt_c"]
    return draft, lo <= draft <= hi and speed < CRITERIA["max_air_speed_ms_exclusive"]


def traverse(room):
    # Four separated interior quadrant points, three heights above the room floor.
    poly = spaces.polygon(room).buffer(-0.6)
    if poly.is_empty:
        return []
    x, y, u, v = poly.bounds
    points = []
    for a in range(2):
        for b in range(2):
            sub = sh.box(
                x + a * (u - x) / 2,
                y + b * (v - y) / 2,
                x + (a + 1) * (u - x) / 2,
                y + (b + 1) * (v - y) / 2,
            ).intersection(poly)
            if sub.area < 0.1:
                continue
            p = sh.maximum_inscribed_circle(sub, tolerance=0.01).coords[0]
            for z in (0.1, 0.6, 1.1):
                points.append(
                    dict(
                        xyz_m=[round(p[0], 4), round(p[1], 4), z],
                        temperature_c=None,
                        speed_ms=None,
                    )
                )
    return points


def template(rooms, receipt, service, hashes):
    result = {}
    for z in rooms:
        k = z["key"]
        j = k[1:]
        obj = receipt["items"]
        result[k] = dict(
            supply_uid=obj["S" + j]["uid"],
            return_uid=obj["R" + j]["uid"],
            unit_uid=obj["U" + j]["uid"],
            outdoor_uid=receipt["services"]["items"]["O" + j]["uid"],
            supply_lps=None,
            return_lps=None,
            static_pa=None,
            control_c=None,
            drain_test_ok=None,
            receptor_verified=None,
            traverse=traverse(z),
        )
    return dict(
        schema="bsa.split-traverse/1",
        basis={
            k: hashes[k] for k in ("Model", "Brief", "Revit", "Readback", "Services")
        },
        conditions="Clean filter, H tap, all circuits cooling. XY survey metres, Z above finished floor. Total dBA including background at each listed window.",
        measured=False,
        date=None,
        instruments=None,
        calibration_due=None,
        record_sha256=None,
        rooms=result,
        windows={
            w["id"]: dict(xyz_m=w["xyz"], dba=None)
            for n in service["noise"].values()
            for w in n["receivers"]
        },
    )


def number(x, lo, hi):
    if x is None:
        return None
    if type(x) not in (int, float) or not math.isfinite(x) or not lo <= x <= hi:
        raise ValueError("Invalid field reading or unit")
    return x


def assess(t, doc, service, limit, evidence=None):
    fails = []
    missing = []
    rows = {}
    if set(doc) != set(t) or any(
        t[k] != doc[k] for k in ("schema", "basis", "conditions")
    ):
        raise ValueError("Issue or traverse mismatch")
    if doc["measured"] is not True or not evidence:
        missing.append("Measured record required")
    if evidence and evidence != doc["record_sha256"]:
        raise ValueError("Unmatched field evidence")
    if not isinstance(doc["instruments"], str) or not doc["instruments"].strip():
        missing.append("Instrument identification")
    if (
        not doc["date"]
        or not doc["calibration_due"]
        or date.fromisoformat(doc["date"])
        > min(date.today(), date.fromisoformat(doc["calibration_due"]))
    ):
        missing.append("Calibration on test date")
    for group in ("rooms", "windows"):
        if set(doc[group]) != set(t[group]):
            raise ValueError("Missing or additional stations")
    for k, r in t["rooms"].items():
        v = doc["rooms"][k]
        if set(r) != set(v) or any(r[a] != v[a] for a in r if a.endswith("_uid")):
            raise ValueError("Changed room or UID " + k)
        a = service["rooms"][k]["air"]
        q = a["target_lps"]
        s = number(v["supply_lps"], 0, 5000)
        ret = number(v["return_lps"], 0, 5000)
        pa = number(v["static_pa"], -500, 5000)
        control = number(v["control_c"], 0, 50)
        for name, x, target, tol in (
            ("supply", s, q, CRITERIA["flow_tolerance"] * q),
            ("return", ret, q, CRITERIA["flow_tolerance"] * q),
            ("static", pa, a["fan_pa"], CRITERIA["static_tolerance_pa"]),
        ):
            if x is None:
                missing.append(k + " " + name)
            elif abs(x - target) > tol:
                fails.append(k + " " + name)
        if (
            s is not None
            and ret is not None
            and abs(s - ret) > CRITERIA["imbalance_fraction"] * q
        ):
            fails.append(k + " imbalance")
        for label in ("drain_test_ok", "receptor_verified"):
            if v[label] is False:
                fails.append(k + " " + label)
            elif v[label] is not True:
                missing.append(k + " " + label)
        edt = []
        for p, f in zip(r["traverse"], v["traverse"], strict=True):
            if p["xyz_m"] != f["xyz_m"]:
                raise ValueError("Changed sample location " + k)
            vel = number(f["speed_ms"], 0, 20)
            temp = number(f["temperature_c"], 0, 60)
            if None in (control, temp, vel):
                continue
            draft, in_band = draft_check(temp, control, vel)
            edt.append(
                dict(
                    xyz_m=p["xyz_m"],
                    edt_c=draft,
                    in_band=in_band,
                )
            )
        band = None
        if len(edt) != 12:
            missing.append(k + " incomplete traverse")
        else:
            band = sum(u["in_band"] for u in edt) / len(edt)
            if band < CRITERIA["min_in_band"]:
                fails.append(k + " cooling distribution")
        rows[k] = dict(
            target_lps=q,
            supply_lps=s,
            return_lps=ret,
            static_pa=pa,
            fan_pa=a["fan_pa"],
            supply_error_pct=100 * (s / q - 1) if s is not None else None,
            points=edt,
            fraction=band,
        )
    for k, w in t["windows"].items():
        field = doc["windows"][k]
        if field["xyz_m"] != w["xyz_m"]:
            raise ValueError("Changed window " + k)
        dba = number(field["dba"], 0, 180)
        if dba is None:
            missing.append("Receiver " + k)
        elif dba > limit:
            fails.append("Receiver " + k)
    if not t["windows"]:
        missing.append("Window survey")
    return dict(
        status="fail" if fails else "review" if missing else "pass",
        failed=fails,
        pending=missing,
        criteria=dict(CRITERIA, window_dba=limit),
        basis=t["basis"],
        rooms=rows,
        windows=doc["windows"],
        record_sha256=evidence,
        construction_approved=False,
        scope="Comparison against project test tolerances. No certification of instrument accuracy, record authenticity, code compliance or whole-room ADPI.",
    )


def run(model, brief, issued, measurements, out, record=None, mapping=None):
    d = Path(issued).resolve()
    paths = list(
        map(
            Path,
            [
                model,
                brief,
                d / "Air.rvt",
                d / "reopened.json",
                d / "services.json",
                d / "issue.json",
                measurements,
            ],
        )
    )
    if record:
        paths.append(Path(record))
    if mapping:
        if not record:
            raise ValueError("Supply the original CSV log with its channel map")
        paths.extend([Path(mapping), d / "field-template.json"])
    out = Path(out).resolve()
    if (
        not all(workspace.allowed(p) for p in paths)
        or not workspace.intake_output(out)
        or out.exists()
    ):
        raise ValueError("Use project inputs and a new output folder")
    hashes = list(map(sha, paths))
    m, b, receipt, service, info, doc = [
        json.loads(paths[i].read_text(encoding="utf-8-sig")) for i in (0, 1, 3, 4, 5, 6)
    ]
    if any(
        info["sha256"][k] != v
        for k, v in zip(("Model", "Brief", "Revit", "Readback", "Services"), hashes)
    ):
        raise ValueError("Changed issue inputs")
    from bsa.roomair import survey

    zones = list(survey.flatten(survey.prepare(m, b)))
    if "parallel_service" in b["split"]:
        from . import service_zones

        links = [
            dict(key=k, zone_key=v["zone_key"]) for k, v in service["rooms"].items()
        ]
        zones = [p["zone"] for p in service_zones.mapping(zones, b, links)]
    t = template(zones, receipt, service, info["sha256"])
    result = assess(
        t, doc, service, b["split"]["window_dba"], hashes[7] if record else None
    )
    if mapping:
        from .air_log import check_log, excursions, read_map, reduce_log

        if (
            info["sha256"]["Traverse"] != hashes[9]
            or json.loads(paths[9].read_bytes()) != t
        ):
            raise ValueError("Changed field template")
        spec = read_map(mapping)
        summary = reduce_log(record, spec, service=service)
        result["pending"].extend(check_log(t, doc, spec, summary, hashes[7], hashes[9]))
        result["pending"].extend(excursions(summary, result))
        result["air_log"] = dict(summary, map_sha256=hashes[8], record_sha256=hashes[7])
    elif record:
        result["pending"].append(
            "Compare transcribed readings with the original record"
        )
    if result["status"] == "pass" and result["pending"]:
        result["status"] = "review"
    if hashes != list(map(sha, paths)):
        raise ValueError("Changed record during review")
    result["measurements_sha256"] = hashes[6]
    # Retain the exact existing JSON bytes, including the system newline convention.
    raw = (
        json.dumps(result, allow_nan=False, indent=2).replace("\n", os.linesep).encode()
    )
    review = out / "field-review.json"
    book = out / "Field-checks.pdf"
    summary = dict(
        status=result["status"],
        review=str(review),
        failed=result["failed"],
        pending=len(result["pending"]),
        construction_approved=False,
    )
    pdf = None
    if find_spec("reportlab") and find_spec("pypdf"):
        from .field_book import render

        pdf, pages = render(
            m["building"], zones, receipt, doc, service, result, sha256(raw).hexdigest()
        )
        summary.update(
            field_book=str(book), field_book_sha256=sha256(pdf).hexdigest(), pages=pages
        )
    else:
        summary.update(
            field_book=None,
            field_book_note="PDF requires the reports profile included with HVAC Setup.",
        )
    if hashes != list(map(sha, paths)):
        raise ValueError("Changed record during field book preparation")
    out.mkdir(parents=True, exist_ok=False)
    review.write_bytes(raw)
    if pdf:
        book.write_bytes(pdf)
    return summary
