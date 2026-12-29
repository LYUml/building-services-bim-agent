"""Protect each served room against a named, already evaluated reference design."""

import csv
from collections import Counter
from dataclasses import dataclass

from ..readback.codec import load_json
from .policy import keys, number

CHECKS = {"primary": ("comfort", "vr_ms"), "sensitivity": ("sensitivity", "sensitivity_ms")}


def _outside(row, zone, name, hours, speed):
    record = zone[name]
    inside, missing = record["inside_hours"], record["unavailable_hours"]
    if (type(inside) is not int or type(missing) is not int or min(inside, missing) < 0
            or inside + missing > hours or record["hours"] != hours or record["vr_ms"] != speed
            or record["fraction"] != inside / hours or float(row[name + "_fraction"]) != inside / hours):
        raise ValueError("Inconsistent room comfort hours, air speed or fraction")
    outside = hours - inside
    if name == "comfort" and (
        int(row["outside_or_unavailable_h"]) != outside or int(row["comfort_unavailable_h"]) != missing
    ):
        raise ValueError("Missing hours must count towards outside or unavailable hours")
    return outside


def read_rooms(path, row):
    """Reconcile annual counts with the room schedule, source choices, plan and ledger."""
    source = load_json(path / "source.json")
    controls = {k: v for k, v in row["choices"].items() if k != "system"}
    if source["schema"] != "bsa.roomair-inputs/1" or source["choices"] != controls:
        raise ValueError("Room comfort source choices do not match the study")
    sim = source["configuration"]["brief"]["simulation"]
    annual = load_json(path / "annual.json")["base"]
    zones = annual["zones"]
    plan = load_json(path / "plan.json")["rooms"]
    ids = {p["key"]: p["room"] for p in plan}
    if (not ids or len(plan) != len(ids) or len(ids) != len(set(ids.values())) or set(ids) != set(zones)
            or ids != source.get("zone_ids", ids)):
        raise ValueError("Ambiguous room assignment or missing annual zone")
    hours = len(sim["awake_hours"]) * (annual["hours"] // 24)
    if annual["hours"] not in (8760, 8784) or not hours:
        raise ValueError("Expected a full year with awake periods")
    speeds = {k: number(sim[field], field, minimum=0) for k, (_, field) in CHECKS.items()}
    rooms = {}
    with (path / "zones.csv").open(encoding="utf8", newline="") as fp:
        for line in csv.DictReader(fp):
            key = line["zone"]
            if (key in rooms or key not in ids or line["room_id"] != ids[key] or int(line["awake_h"]) != hours):
                raise ValueError("Changed room assignment or awake period")
            rooms[key] = {k: _outside(line, zones[key], name, hours, speeds[k])
                          for k, (name, _) in CHECKS.items()}
    metrics = row["metrics"]
    if (set(rooms) != set(ids) or sum(r["primary"] for r in rooms.values()) != metrics["awake_discomfort_h"]
            or any(min((hours - r[k]) / hours for r in rooms.values()) != metrics["min_" + name + "_fraction"]
                   for k, (name, _) in CHECKS.items())):
        raise ValueError("Room hours disagree with the performance ledger")
    basis = dict(rooms=ids, awake_h=hours, speed_ms=speeds, simulation=sim, inputs=source["inputs"])
    return basis, rooms


@dataclass
class Protection:
    reference: dict
    checks: list
    basis: dict
    observations: dict
    exclusions: dict
    counts: Counter

    def summary(self, selected):
        uid = self.reference["id"]
        ref = self.observations[uid]
        change = None
        if selected:
            current = self.observations[selected["id"]]
            old_metrics = self.reference["metrics"]
            change = dict(
                electricity_kwh=selected["metrics"]["electricity_kwh"] - old_metrics["electricity_kwh"],
                awake_discomfort_h=selected["metrics"]["awake_discomfort_h"] - old_metrics["awake_discomfort_h"],
                outside_or_unavailable_h={z: {k: current[z][k] - old[k] for k in CHECKS} for z, old in ref.items()},
            )
        return dict(
            reference_id=uid, checks=self.checks, room_ids=self.basis["rooms"], speed_ms=self.basis["speed_ms"],
            awake_h_per_room=self.basis["awake_h"], reference_outside_or_unavailable_h=ref,
            compared_count=len(self.observations), excluded_count=len(self.exclusions),
            remaining_count=len(self.observations) - len(self.exclusions),
            worse_counts={z: {k: self.counts[z, k] for k in CHECKS} for z in ref},
            selection_minus_reference=change,
        )


def protect(saved, rule, locate, blocked, *, cache=None):
    """Keep the comparison independent of additional user bounds, weights and locks."""
    if saved["evaluator"] != "roomair":
        raise ValueError("Per-room comfort requires a roomair study")
    keys(rule, {"reference", "checks"}, "Room comfort")
    ref = keys(rule["reference"], saved["variables"], "Room comfort reference")
    checks = rule["checks"]
    if (not isinstance(checks, list) or not checks or any(not isinstance(k, str) or k not in CHECKS for k in checks)
            or len(set(checks)) != len(checks)):
        raise ValueError("Choose primary, sensitivity or both without duplicates")
    rows = [r for r in saved["candidates"] if r["feasible"] and r["id"] not in blocked]
    matches = [r for r in rows if r["choices"] == ref]
    if len(matches) != 1:
        raise ValueError("Reference must identify one evaluated choice passing the study and mounting screens")
    reference, = matches
    data = {} if cache is None else cache

    def evidence(row):
        uid = row["id"]
        if uid not in data:
            data[uid] = read_rooms(locate(uid), row)
        return data[uid]

    basis, limits = evidence(reference)
    report = Protection(reference, checks, basis, {reference["id"]: limits}, {}, Counter())
    for row in rows:
        uid = row["id"]
        if uid == reference["id"]:
            continue
        current, actual = evidence(row)
        if current != basis:
            raise ValueError("Different rooms, inputs or comfort assumptions in the same decision")
        report.observations[uid] = actual
        for zone, previous in limits.items():
            for check in CHECKS:
                if actual[zone][check] > previous[check]:
                    report.counts[zone, check] += 1
                    if check in checks:
                        message = f"{zone} {check} outside or unavailable hours exceed reference"
                        report.exclusions.setdefault(uid, []).append(message)
    return report
