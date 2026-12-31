"""Simultaneous exterior sources and station exposure for direct plant routes.

A sum of per-source maxima over one opening bounds the simultaneous
point-source field there. Hoods and heat rejection operate concurrently in
this sensitivity case. The station record is not an operating history.
"""

import csv
import math
from pathlib import Path
import re

import numpy as np

from bsa.split_system import sound, wind
from . import bank_exterior, wind_exposure
from bsa.issue_files import digest
from .design_fields import fields
from .wenta import number


def validate(cfg):
    fields(
        cfg,
        "basis source limit_dba reserve_db near_m directivity intake_gap_m max_aligned_h epw_sha256 powers_dba",
    )
    if (
        cfg["basis"] not in ("assumption", "brief")
        or not isinstance(cfg["source"], str)
        or not cfg["source"].strip()
        or not isinstance(cfg["epw_sha256"], str)
        or not re.fullmatch("[0-9a-f]{64}", cfg["epw_sha256"])
    ):
        raise ValueError(
            "Supply exterior assumptions, design sources and EPW fingerprint"
        )
    for k in ("limit_dba", "reserve_db", "near_m", "directivity", "intake_gap_m"):
        number(cfg[k], k, positive=k != "reserve_db")
    if (
        not 0 <= cfg["reserve_db"] < cfg["limit_dba"] <= 160
        or not 1 <= cfg["directivity"] <= 8
        or type(cfg["max_aligned_h"]) is not int
        or not 0 <= cfg["max_aligned_h"] <= 8760
    ):
        raise ValueError("Check exterior budget, directivity and station hours")
    powers = cfg["powers_dba"]
    fields(powers, "OA EA outdoor")
    for role, products in powers.items():
        if not isinstance(products, dict) or not products:
            raise ValueError("Provide A-weighted sound powers by selection for " + role)
        for name, value in products.items():
            if (
                not isinstance(name, str)
                or not name.strip()
                or number(value, role, positive=True) > 160
            ):
                raise ValueError("Check sound power for " + role)


def weather(source, path):
    if "exterior" not in source:
        if path is not None:
            raise ValueError("Supply exterior criteria before including weather")
        return None
    if "services" not in source or not any(
        "dx" in g for g in source["services"].values()
    ):
        raise ValueError("Exterior review requires an outdoor pair")
    cfg = source["exterior"]
    validate(cfg)
    if path is None:
        raise ValueError("Provide the referenced station EPW for exterior review")
    direction, speed = wind.station(Path(path), dict(simulation=cfg))
    if digest(path) != cfg["epw_sha256"] or not (
        np.isfinite(direction).all() and np.isfinite(speed).all()
    ):
        raise ValueError("Missing or changed station directions or speeds")
    return direction, speed


def inventory(plan, equipment, cfg):
    roles = {}
    for d in plan["ducts"].values():
        role = d["system"]
        if role not in ("OA", "EA"):
            continue
        key = d["a" if role == "OA" else "b"]
        node = plan["nodes"][key]
        if key in roles or node["kind"] != "hood" or not d["q"] > 0:
            raise ValueError("Expected a dedicated outdoor hood at " + key)
        roles[key] = role
    if set(roles.values()) != {"OA", "EA"} or set(roles) != {
        k for k, n in plan["nodes"].items() if n["kind"] == "hood"
    }:
        raise ValueError("Cover every intake and discharge in the exterior review")
    roles.update(
        (k, "outdoor") for k, obj in equipment.items() if obj["kind"] == "outdoor"
    )
    if "outdoor" not in roles.values():
        raise ValueError("Missing outdoor unit in exterior review")
    result = {}
    for key, role in roles.items():
        node = (equipment if role == "outdoor" else plan["nodes"])[key]
        product = node["selection"]
        if product not in cfg["powers_dba"][role]:
            raise ValueError("No exterior sound power for " + key)
        result[key] = dict(
            role=role,
            selection=product,
            xyz=node["xyz"],
            size=node["size"],
            lwa=cfg["powers_dba"][role][product],
        )
    return result


def opening_levels(sources, windows, cfg):
    if not windows:
        raise ValueError("No surveyed windows for exterior review")
    project = sound.receiver_field(windows, dict(whole_window=True))
    levels = {}
    distance = {}
    for key, item in sources.items():
        p = item["xyz"]
        distances, terms = sound.contribution(
            p, item["lwa"], project(p), cfg["directivity"]
        )
        if distances.min() < cfg["near_m"] - 1e-7:
            raise ValueError(
                "Unresolved near field from "
                + key
                + " at "
                + windows[int(distances.argmin())]["id"]
            )
        levels[key] = terms + bank_exterior.EXACT_DB
        distance[key] = distances
    total = sound.dbsum(list(levels.values()), axis=0)
    return [
        dict(
            w,
            total_dba=float(total[i]),
            contributions_dba={k: float(t[i]) for k, t in levels.items()},
            distances_m={k: float(d[i]) for k, d in distance.items()},
        )
        for i, w in enumerate(windows)
    ]


def exposure(sources, station):
    direction, speed = station
    moving = speed > 0
    all_hours = np.ones(8760, dtype=bool)
    result = []
    for key, item in sources.items():
        if item["role"] == "OA":
            continue
        for mark, rec in sources.items():
            if rec["role"] != "OA":
                continue
            counts = []
            for delta in wind_exposure.SHIFTS:
                radians = np.deg2rad(direction + delta)
                path = wind_exposure.alignment(
                    item, rec, moving, all_hours, -np.sin(radians), -np.cos(radians)
                )
                if path["aligned_h"] is None:
                    raise ValueError(
                        "Unresolved intake exposure from " + key + " to " + mark
                    )
                counts.append(path["aligned_h"])
            result.append(
                dict(
                    source=key,
                    intake=mark,
                    gap_m=path["plan_m"] - path["half_width_m"],
                    rise_m=path["rise_m"],
                    hours=counts,
                    worst_h=max(counts),
                )
            )
    return result


def evaluate(cfg, windows, station, sources, *, option=None):
    results = opening_levels(sources, windows, cfg)
    critical = max(results, key=lambda w: w["total_dba"])
    headroom = cfg["limit_dba"] - cfg["reserve_db"] - critical["total_dba"]
    paths = exposure(sources, station)
    worst = max(paths, key=lambda t: t["worst_h"])
    near = min(paths, key=lambda t: t["gap_m"])
    problems = []
    if headroom < -1e-7:
        problems.append(
            f"Sound {critical['total_dba']:.3f} dBA at {critical['id']} above reserved budget"
        )
    if near["gap_m"] < cfg["intake_gap_m"] - 1e-7:
        problems.append(
            f"Intake gap {near['gap_m']:.3f} m at {near['source']} to {near['intake']}"
        )
    if worst["worst_h"] > cfg["max_aligned_h"]:
        problems.append(
            f"Wind alignment {worst['worst_h']} h at {worst['source']} to {worst['intake']}"
        )
    if option is not None:
        option.update(
            peak_dba=critical["total_dba"],
            critical=critical["id"],
            minimum_gap_m=near["gap_m"],
            maximum_h=worst["worst_h"],
            selected=not problems,
        )
    if problems:
        raise ValueError(", ".join(problems))
    return dict(
        criteria=cfg,
        sources=sources,
        windows=results,
        critical=critical["id"],
        peak_dba=critical["total_dba"],
        target_dba=cfg["limit_dba"],
        reserved_db=cfg["reserve_db"],
        headroom_db=headroom,
        field_verified=False,
        calm_h=int(np.count_nonzero(station[1] == 0)),
        shifts_deg=list(wind_exposure.SHIFTS),
        paths=paths,
        maximum_h=worst["worst_h"],
        minimum_gap_m=near["gap_m"],
        reentry_verified=False,
    )


class ExposureConflict(ValueError):
    """Complete geometric routes existed but none passed the exterior screen."""

    def __init__(self, rejected):
        self.rejected = rejected
        super().__init__("No feasible direct pipe layout. " + rejected[0]["reason"])


def prepare(plan, source, floors, data, *, rejected=None):
    windows = sound.survey_windows(
        floors, None, dict(all_storeys=True, whole_window=True)
    )
    if (
        any(v["kind"].startswith("IfcWindow") for v in data["pending"])
        or any(
            e["kind"] == "WINDOW" and e.get("section") != "void"
            for e in data["elements"]
        )
        or len(windows) != data["inventory"].get("WINDOW", 0)
        or len({w["id"] for w in windows}) != len(windows)
    ):
        raise ValueError("Resolve missing or ambiguous window openings before siting")
    cfg = source["exterior"]
    count = sum(len(group) for group in source["services"].values())
    trials = {}

    def check(equipment, pipes):
        if len(equipment) == count:
            sources = inventory(plan, equipment, cfg)
            runs = {
                p["b"]: math.dist(p["start"], p["end"])
                for p in pipes.values()
                if p["service"] == "L"
            }
            if set(runs) != {
                k for k, item in sources.items() if item["role"] == "outdoor"
            }:
                raise ValueError("Incomplete liquid line evidence")
            option = dict(runs_m=runs)
            key = tuple(sorted(runs.items()))
            try:
                review = evaluate(
                    cfg, windows, data["exposure_weather"], sources, option=option
                )
            except ValueError as error:
                # Only a complete, quantified failure permits automatic siting.
                # Never reinterpret missing inputs as a site selection problem.
                if (
                    rejected is not None
                    and "selected" in option
                    and key not in trials
                    and len(rejected) < 32
                ):
                    rejected.append(dict(option, reason=str(error), sources=sources))
                raise
            finally:
                # Changing only a drain must not create another acoustic alternative.
                if "selected" in option:
                    trials[key] = option
            plan["exterior"] = dict(
                review, options=list(trials.values()), station=data["exposure_station"]
            )

    return check


def location(file):
    with Path(file).open(encoding="latin1", newline="") as f:
        row = next(csv.reader(f))
    return dict(city=row[1], country=row[3], station_id=row[5])


def verify(plan, receipt, path):
    expected = plan["exterior"]
    cfg = expected["criteria"]
    station = weather(
        dict(exterior=cfg, services=plan["service_design"]["groups"]), path
    )
    items = inventory(plan, plan["services"]["equipment"], cfg)
    for k, r in items.items():
        model = receipt["services"] if r["role"] == "outdoor" else receipt
        r["xyz"] = model["items"][k]["xyz"]
    windows = [
        {k: w[k] for k in ("id", "xyz", "level", "prism")} for w in expected["windows"]
    ]
    observed = evaluate(cfg, windows, station, items)
    if expected["station"] != location(path):
        raise ValueError("Changed exposure station")
    bank_exterior.compare(expected, observed)
    for k in ("critical", "shifts_deg", "calm_h", "maximum_h", "reentry_verified"):
        if expected[k] != observed[k]:
            raise ValueError("Changed exterior review " + k)
    for a, b in zip(expected["paths"], observed["paths"], strict=True):
        if any(a[k] != b[k] for k in ("source", "intake", "hours", "worst_h")) or any(
            not math.isclose(a[k], b[k], abs_tol=1e-6) for k in ("gap_m", "rise_m")
        ):
            raise ValueError("Changed outdoor path after reopen")
    return {
        k: observed[k]
        for k in (
            "critical",
            "peak_dba",
            "headroom_db",
            "maximum_h",
            "minimum_gap_m",
            "calm_h",
            "field_verified",
            "reentry_verified",
        )
    }
