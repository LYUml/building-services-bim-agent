"""Separate EnergyPlus runs for demonstrably independent constant-volume air handlers.

All domains use the same complete weather year. Reject coupling at the IDF boundary.
Keep each engine result intact and sum electricity at coincident hours.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import math
import re
import sqlite3

import numpy as np

from bsa.roomair import annual, energy
from . import bank_control
from bsa.issue_files import save, digest


POLICY = "independent_air_handlers"
# Closed list for the single-line objects emitted by energy.idf and bank_control.
# New exchanges, shadow objects and plant types need a coupling review first.
LOCAL_OBJECTS = frozenset(
    """
Version SimulationControl Building Timestep Site:Location RunPeriod
GlobalGeometryRules Material Material:NoMass WindowMaterial:SimpleGlazingSystem
Construction ScheduleTypeLimits Schedule:Compact Schedule:Constant
ThermostatSetpoint:DualSetpoint Zone BuildingSurface:Detailed
FenestrationSurface:Detailed ZoneInfiltration:DesignFlowRate Lights
ElectricEquipment OtherEquipment ZoneControl:Thermostat
ZoneHVAC:EquipmentConnections ZoneHVAC:EquipmentList ZoneHVAC:IdealLoadsAirSystem
EnergyManagementSystem:Sensor EnergyManagementSystem:Actuator
EnergyManagementSystem:Program EnergyManagementSystem:OutputVariable
EnergyManagementSystem:ProgramCallingManager Output:Variable Output:Meter
Output:SQLite Output:Table:SummaryReports
""".split()
)


def enabled(s):
    value = s.get("thermal_domains", "floor")
    if value not in ("floor", POLICY):
        raise ValueError("Unknown annual thermal domains")
    return value == POLICY


def check_faces(text, owners):
    """An exterior surface may only see sky or surfaces within this domain."""
    outward = []
    vertices = {k: [] for k in set(owners.values())}
    seen, zones, supply, exterior, windows, surfaces = (set() for _ in range(6))
    if (
        "GlobalGeometryRules,UpperLeftCorner,CounterClockWise,World;"
        not in text.splitlines()
    ):
        raise ValueError("Require world coordinates with consistent outward normals")
    for line in text.splitlines():
        obj, *fields = line.rstrip(";").split(",")
        if obj not in LOCAL_OBJECTS or line.count(";") != 1 or not line.endswith(";"):
            raise ValueError("Unsupported or coupled annual object " + obj)
        if obj == "Zone":
            if len(fields) != 1 or fields[0] in zones:
                raise ValueError("Duplicate or transformed thermal zone")
            zones.add(fields[0])
        if obj == "ZoneHVAC:EquipmentConnections":
            k = fields[0]
            if k in supply or fields != [
                k,
                k + "Equip",
                k + "Inlet",
                "",
                k + "Zone",
                k + "Return",
            ]:
                raise ValueError("Shared or incorrect zone air connection " + k)
            supply.add(k)
        if obj == "FenestrationSurface:Detailed":
            if len(fields) < 9 or fields[1] != "Window" or fields[4]:
                raise ValueError("Unsupported fenestration boundary")
            windows.add(fields[3])
        if obj != "BuildingSurface:Detailed":
            continue
        if len(fields) < 20 or fields[0] in surfaces:
            raise ValueError("Incomplete or repeated surface")
        name, zone, mode = fields[0], fields[3], fields[5]
        surfaces.add(name)
        if (
            mode not in {"Outdoors", "Adiabatic"}
            or zone not in owners
            or fields[6]
            or fields[7] != ("SunExposed" if mode == "Outdoors" else "NoSun")
        ):
            raise ValueError("Coupled boundary " + name)
        seen.add(zone)
        points = np.asarray(fields[11:], dtype=float).reshape((-1, 3))
        if (
            len(points) < 3
            or len(points) != int(fields[10])
            or not np.isfinite(points).all()
        ):
            raise ValueError("Invalid outer face " + name)
        vertices[owners[zone]].extend(points)
        if mode == "Outdoors":
            exterior.add(name)
            normal = np.cross(points[1] - points[0], points[2] - points[0])
            length = np.linalg.norm(normal)
            if length < 1e-9:
                raise ValueError("Cannot establish outward face " + name)
            outward.append((name, owners[zone], points[0], normal / length))
    if windows - exterior:
        raise ValueError("Non-exterior glazing cannot be separated")
    if not owners or not (seen == zones == supply == owners.keys()):
        raise ValueError("Missing thermal zone shell")
    for name, owner, origin, normal in outward:
        for handler, points in vertices.items():
            if (
                handler != owner
                and np.max((np.asarray(points) - origin) @ normal) > 1e-7
            ):
                raise ValueError(
                    "Possible shading across air handlers at "
                    + name
                    + ". Use the floor simulation for both issues."
                )
    return len(outward)


def domains(rooms, banks, b, site):
    owners = {}
    units = {}
    for bank in banks:
        tag = "AH" + bank["tag"]
        if not re.fullmatch("AH[0-9]+[EW]", tag) or tag in units or not bank["rooms"]:
            raise ValueError("Invalid air handler domain")
        units[tag] = bank
        for key in bank["rooms"]:
            if key in owners:
                raise ValueError("Multiple handlers for " + key)
            owners[key] = tag
    if (
        not owners
        or {r["key"] for r in rooms} != owners.keys()
        or len(owners) != len(rooms)
    ):
        raise ValueError("Annual domain coverage")
    floor = bank_control.model(rooms, banks, b, site)
    count = check_faces(floor, owners)
    return {
        k: ([r for r in rooms if owners[r["key"]] == k], [u]) for k, u in units.items()
    }, count


def combine(outputs, nfaces):
    if not outputs:
        raise ValueError("No annual domains")
    total = np.zeros(8760)
    zones = {}
    systems = {}
    warnings = []
    first = next(iter(outputs.values()))[0]
    fixed = (
        "hours",
        "occupied_h",
        "operating_h",
        "zone_steps",
        "vr_ms",
        "sensitivity_ms",
        "measured_airflow",
        "product_verified",
        "construction_approved",
    )
    for tag, (record, profile) in outputs.items():
        if (
            any(record[k] != first[k] for k in fixed)
            or record["hours"] != 8760
            or set(record["systems"]) != {tag}
            or zones.keys() & record["zones"].keys()
        ):
            raise ValueError("Different calendar, air handler or repeated room")
        hourly_kwh = np.asarray(profile, dtype=float)
        monthly_kwh = np.asarray(record["hvac_by_month_kwh"], dtype=float)
        electric = record["hvac_kwh"]
        peak = record["hvac_peak_hour_kw"]
        if (
            hourly_kwh.shape != (8760,)
            or not np.isfinite(hourly_kwh).all()
            or hourly_kwh.min() < 0
            or not math.isfinite(electric)
            or not math.isfinite(peak)
            or abs(hourly_kwh.sum() - electric) > 1e-6
            or abs(hourly_kwh.max() - peak) > 1e-6
            or monthly_kwh.shape != (12,)
            or not np.isfinite(monthly_kwh).all()
            or monthly_kwh.min() < 0
            or abs(monthly_kwh.sum() - electric) > 1e-6
        ):
            raise ValueError("Incomplete or incorrect hourly electrical ledger")
        if not record["zones"] or any(
            r["unit"] != tag for r in record["zones"].values()
        ):
            raise ValueError("Room assigned to incorrect annual domain")
        faults = {
            k: v["issues"]
            for k, v in {**record["zones"], **record["systems"]}.items()
            if v["issues"]
        }
        sensitive = [
            k
            for k, v in record["zones"].items()
            if v["sensitivity"]["status"] != "pass"
        ]
        if (
            record["failed"] != faults
            or record["sensitivity_review"] != sensitive
            or record["status"]
            != (
                "fail"
                if faults or sensitive
                else "review"
                if record["warnings"]
                else "pass"
            )
        ):
            raise ValueError("Inconsistent domain decision")
        total += hourly_kwh
        zones.update(record["zones"])
        systems.update(record["systems"])
        warnings.extend(record["warnings"])

    def summed(k):
        return math.fsum(part[k] for part, _ in outputs.values())

    failed = {k: t["issues"] for k, t in {**systems, **zones}.items() if t["issues"]}
    sensitivity = [k for k, t in zones.items() if t["sensitivity"]["status"] != "pass"]
    monthly = np.sum(
        [part["hvac_by_month_kwh"] for part, _ in outputs.values()], axis=0
    )
    if monthly.shape != (12,) or abs(monthly.sum() - total.sum()) > 1e-6:
        raise ValueError("Annual and monthly electrical ledgers differ")
    separate = [
        r["separate_fans_kwh"] for r, _ in outputs.values() if "separate_fans_kwh" in r
    ]
    if len(separate) > 1:
        raise ValueError("Separate ventilation charged to multiple domains")
    return dict(
        **({"separate_fans_kwh": separate[0]} if separate else {}),
        **{k: first[k] for k in fixed},
        thermal_domains=POLICY,
        exterior_faces_checked=nfaces,
        area_m2=summed("area_m2"),
        zones=zones,
        systems=systems,
        failed=failed,
        hvac_kwh=float(total.sum()),
        hvac_peak_hour_kw=float(total.max()),
        hvac_by_month_kwh=monthly.tolist(),
        lights_plugs_kwh=summed("lights_plugs_kwh"),
        scope_kwh=summed("scope_kwh"),
        worst_unmet_h=max(r["unmet_h"] for r in zones.values()),
        min_comfort=min(r["comfort"]["fraction"] for r in zones.values()),
        min_sensitivity=min(r["sensitivity"]["fraction"] for r in zones.values()),
        sensitivity_review=sensitivity,
        warnings=warnings,
        status="fail" if failed or sensitivity else "review" if warnings else "pass",
    )


def proof(root, groups, result):
    return dict(
        thermal_domains=POLICY,
        status=result["status"],
        balance=digest(root / "balance.json"),
        systems={tag: digest(root / tag / "proof.json") for tag in groups},
    )


def run(out, rooms, banks, b, weather, exe):
    from .bank_annual import one

    groups, count = domains(rooms, banks, b, energy.weather(weather, b))
    out.mkdir(parents=True, exist_ok=False)

    def simulate(tag):
        hourly = []
        return one(out / tag, *groups[tag], b, weather, exe, hourly=hourly), hourly

    with ThreadPoolExecutor(max_workers=min(4, len(groups))) as jobs:
        outputs = dict(zip(groups, jobs.map(simulate, groups), strict=True))
    result = combine(outputs, count)
    save(out / "balance.json", result)
    save(out / "proof.json", proof(out, groups, result))
    return result


def replay(out, rooms, banks, b, safe):
    from .bank_review import check_json, single

    if not banks:
        raise ValueError("Missing thermal systems")
    tag = "AH" + banks[0]["tag"]
    if not re.fullmatch("AH[0-9]+[EW]", tag):
        raise ValueError("Invalid bank label")
    groups, count = domains(
        rooms, banks, b, energy.weather(safe(out / tag / "climate.epw"), b)
    )
    outputs = {}
    for key, group in groups.items():
        hourly = []
        outputs[key] = single(out / key, *group, b, safe, hourly=hourly), hourly
    result = combine(outputs, count)
    check_json(safe(out / "balance.json"), result)
    check_json(safe(out / "proof.json"), proof(out, groups, result))
    return result


def series(folder, tag):
    if not re.fullmatch("AH[0-9]+[EW]", tag):
        raise ValueError("Invalid handler profile reference")
    path = folder / tag / "eplusout.sql"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return annual.series(db)
