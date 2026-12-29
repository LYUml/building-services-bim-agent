"""Explicit EnergyPlus 25.2 geometry for occupied-room design comparisons."""

import math
from pathlib import Path
import hashlib
import subprocess
import csv
import shutil
from collections import Counter
from datetime import datetime, timedelta
import shapely as sh

VERSION = "25.2.0-cf7368216c"


def zone_steps(b):
    """Minute steps for new named IFC studies. Keep historical inputs replayable."""
    default = 60 if "scope" in b.get("ifc", {}) else 4
    count = b.get("simulation", {}).get("zone_timesteps_per_hour", default)
    if type(count) is not int or count <= 0 or count > 60 or 60 % count:
        raise ValueError("EnergyPlus zone timesteps per hour must divide 60")
    return count


def sha(p):
    with Path(p).open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def weather(file, b):
    if sha(file) != b["simulation"]["epw_sha256"]:
        raise ValueError("EPW hash mismatch")
    with Path(file).open(encoding="latin1", newline="") as fp:
        rows = list(csv.reader(fp))
    site = rows[0]
    if site[0] != "LOCATION" or len(rows) != 8768:
        raise ValueError("Incomplete EPW")
    for j, t in enumerate(rows[8:]):
        dt = datetime(2025, 1, 1) + timedelta(hours=j)
        if (
            list(map(int, t[1:4])) != [dt.month, dt.day, dt.hour + 1]
            or not -80 < float(t[6]) < 70
            or not 0 <= float(t[8]) <= 100
        ):
            raise ValueError("Missing EPW hours or invalid weather")
    return list(map(float, site[6:10]))


def horizontal_faces(edges):
    """Pair cap edges with the actual IDF walls, including changes of exposure."""

    def point(p):
        return tuple(round(t, 6) for t in p)

    sides = [(point(e["a"]), point(e["b"])) for e in edges]
    ring = [a for a, _ in sides]
    polygon = sh.Polygon(ring)
    if (
        not polygon.is_valid
        or polygon.is_empty
        or not polygon.exterior.is_ccw
        or any(
            a == b or b != ring[(i + 1) % len(ring)] for i, (a, b) in enumerate(sides)
        )
    ):
        raise ValueError("Open or invalid thermal perimeter")
    # Keep one planar face in convex rooms. Splitting an otherwise continuous
    # floor changes the simulator's interior heat exchange discretization.
    compact = sh.Polygon([e["a"] for e in edges]).simplify(1e-6)
    if compact.equals(compact.convex_hull):
        return [[point(p) for p in list(compact.exterior.coords)[:-1]]]
    # The engine can remove collinear cap vertices but retain the distinct
    # wall surfaces. Constrained triangles keep each such edge explicit.
    triangles = list(sh.get_parts(sh.constrained_delaunay_triangles(polygon)))
    cells = [list(sh.orient_polygons(t).exterior.coords)[:-1] for t in triangles]
    uses = Counter((a, b) for cell in cells for a, b in zip(cell, cell[1:] + cell[:1]))
    for edge in sides:
        if uses.pop(edge, 0) != 1:
            raise ValueError("Thermal cap does not match a wall edge")
    if not sh.union_all(triangles).equals(polygon) or any(
        n != 1 or uses[b, a] != 1 for (a, b), n in uses.items()
    ):
        raise ValueError("Thermal cap interior edge mismatch")
    return cells


def idf(
    rooms, design, b, site, shgc, targets=(), *, cooling=None, shared=None, ground=None
):
    config = b["simulation"]
    params = b["loads"]
    lines = []

    def put(*fields):
        if any(c in str(t) for t in fields for c in ";,!\n\r"):
            raise ValueError("Unexpected model field")
        lines.append(",".join(str(t) for t in fields) + ";")

    put("Version", 25.2)
    put("SimulationControl", "No", "No", "No", "No", "Yes")
    system = "Room heat pumps" if shared is None else "Shared air"
    put("Building", system, 0, "Suburbs", 0.04, 0.4, "FullExterior", 45, 6)
    put("Timestep", zone_steps(b))
    put("Site:Location", "Station", *site)
    put(
        "RunPeriod",
        "Calendar",
        1,
        1,
        2025,
        12,
        31,
        2025,
        "Wednesday",
        "No",
        "No",
        "No",
        "No",
        "No",
    )
    put("GlobalGeometryRules", "UpperLeftCorner", "CounterClockWise", "World")
    put("ScheduleTypeLimits", "Fraction", 0, 1, "Continuous")
    put("Schedule:Constant", "Constant", "Fraction", 1)
    slots = []
    for i in range(1, 25):
        slots.extend(
            [
                f"Until: {i:02d}:00",
                1 if i in config["awake_hours"] else config["gain_fraction_off"],
            ]
        )
    put("Schedule:Compact", "Use", "Fraction", "Through: 12/31", "For: AllDays", *slots)
    timed = shared is None and "operating_hours" in config
    if timed and "room_program" not in b:
        raise ValueError("Scheduled ventilation requires a room programme")
    if "room_program" in b:
        from . import program

        program.schedule(put, config)
        if timed:
            program.schedule(put, config, operating=True)
            for key in ("Running", "Occupied"):
                put("Output:Variable", key, "Schedule Value", "Hourly")
    exposed = {key for key in ("base", "roof") if any(r[key] for r in rooms)}
    if ground is not None:
        exposed.discard("base")
    if any(e["out"] for r in rooms for e in r["edges"]):
        exposed.add("wall")
    for name in ["wall", "base", "roof"]:
        if name not in exposed:
            continue
        put("Material:NoMass", "R" + name, "MediumSmooth", 1 / params[name] - 0.17)
        put("Construction", name, "R" + name)
    if any(
        not r["roof"] or not r["base"] or any(not e["out"] for e in r["edges"])
        for r in rooms
    ):
        put("Material", "Interior", "MediumSmooth", 0.1, 1.4, 2100, 880)
        put("Construction", "Shared", "Interior")
    if any(
        r["key"] not in targets and any(e["glass"] > 1e-7 for e in r["edges"])
        for r in rooms
    ):
        put("WindowMaterial:SimpleGlazingSystem", "Clear", params["glass"], shgc, 0.60)
        put("Construction", "Window", "Clear")
    if targets:
        if not set(targets) <= {r["key"] for r in rooms if r["glass_m2"] > 0}:
            raise ValueError("Missing solar control glazing")
        put(
            "WindowMaterial:SimpleGlazingSystem",
            "Selective",
            params["glass"],
            config["variant_shgc"],
            0.60,
        )
        put("Construction", "SolarTarget", "Selective")
    settings = b.get("_room_heat_c", {})
    if shared is None:
        from .preheat import thermostats

        thermostats(put, b)
        put(
            "HVACTemplate:Thermostat",
            "Control",
            "",
            params["heat_c"],
            "",
            params["cool_c"],
        )
        for key, value in sorted(settings.items()):
            put(
                "HVACTemplate:Thermostat",
                key + "Control",
                "",
                value,
                "",
                params["cool_c"],
            )
    elif settings or cooling is not None or "room_program" not in b:
        raise ValueError("Shared air requires room gains and common setpoints")

    def surface(zone, name, kind, exposed, coords):
        condition = "Outdoors" if exposed else "Adiabatic"
        put(
            "BuildingSurface:Detailed",
            name,
            kind,
            dict(Floor="base", Roof="roof", Wall="wall")[kind] if exposed else "Shared",
            zone,
            "",
            condition,
            "",
            "SunExposed" if exposed else "NoSun",
            "WindExposed" if exposed else "NoWind",
            "",
            len(coords),
            *(round(t, 6) for pt in coords for t in pt),
        )

    for r, t in zip(rooms, design, strict=True):
        k = r["key"]
        z = r["z"]
        top = z + r["h"]
        put("Zone", k)
        faces = horizontal_faces(r["edges"])
        coupled = ground is not None and r["base"]
        if coupled:
            from . import slab

            slab.floor(put, r, ground)
        for n, ring in enumerate(faces):
            part = str(n) if len(faces) > 1 else ""
            if not coupled:
                surface(
                    k,
                    k + "F" + part,
                    "Floor",
                    r["base"],
                    [[*pt, z] for pt in reversed(ring)],
                )
            surface(k, k + "C" + part, "Roof", r["roof"], [[*pt, top] for pt in ring])
        for i, e in enumerate(r["edges"]):
            a, c = e["a"], e["b"]
            tag = k + "W" + str(i)
            surface(k, tag, "Wall", e["out"], [[*a, top], [*a, z], [*c, z], [*c, top]])
            if e["glass"] > 1e-7:
                s = math.sqrt(e["glass"] / math.dist(a, c) / r["h"])
                if s >= 1:
                    raise ValueError("Glazing does not fit " + tag)

                def point(x, y):
                    return [
                        round(u + (v - u) * (0.5 + x * s * 0.5), 6)
                        for u, v in zip([*a, z], [*c, top])
                    ][:2] + [round(z + (0.5 + y * s * 0.5) * r["h"], 6)]

                put(
                    "FenestrationSurface:Detailed",
                    tag + "G",
                    "Window",
                    "SolarTarget" if k in targets else "Window",
                    tag,
                    "",
                    "",
                    "",
                    1,
                    4,
                    *(
                        v
                        for j, h in [(-1, 1), (-1, -1), (1, -1), (1, 1)]
                        for v in point(j, h)
                    ),
                )
        put(
            "ZoneInfiltration:DesignFlowRate",
            k + "Air",
            k,
            "Constant",
            "AirChanges/Hour",
            "",
            "",
            "",
            params["ach"],
            1,
            0,
            0,
            0,
        )
        put(
            "Lights",
            k + "L",
            k,
            "Use",
            "Watts/Area",
            "",
            config["light_w_m2"],
            "",
            0,
            0.4,
            0.2,
            1,
        )
        put(
            "ElectricEquipment",
            k + "P",
            k,
            "Use",
            "Watts/Area",
            "",
            config["equipment_w_m2"],
            "",
            0,
            0.3,
            0,
        )
        if "room_program" in b:
            program.objects(
                put, k, program.requirements(r, b, central=shared is not None)
            )
        else:
            put(
                "OtherEquipment",
                k + "Moist",
                "None",
                k,
                "Use",
                "Watts/Area",
                "",
                params["latent_w_m2"],
                "",
                1,
                0,
                0,
            )
        if shared is not None:
            if t["key"] != k:
                raise ValueError("Shared air room order")
            continue
        row = next(q for q in b["devices"] if q[0] == t["indoor"])
        rate = t["q_lps"] / 1000
        capacity, shr = row[2], round(row[3] / row[2], 7)
        if cooling is not None:
            capacity = cooling[k]["gross_w"]
            shr = cooling[k]["gross_shr"]
        put(
            "HVACTemplate:Zone:PTHP",
            k,
            k + "Control" if k in settings or k in b.get("_preheat", {}) else "Control",
            rate,
            rate,
            0,
            "",
            "",
            "Flow/Zone",
            0,
            0,
            0,
            "Running" if timed else "",
            "",
            "DrawThrough",
            config["fan_efficiency"],
            round(
                config["fan_internal_pa"] + t.get("balanced_pa", t["external_pa"]), 5
            ),
            0.9,
            "SingleSpeedDX",
            "",
            capacity,
            shr,
            config["base_cooling_cop"],
            "SingleSpeedDXHeatPump",
            "",
            row[4],
            config["base_heating_cop"],
            -15,
            5,
            "ReverseCycle",
            "Timed",
            0.058333,
            "Electric",
            "",
            0,
            0,
        )
    if shared is not None:
        shared(put)
    put("Output:SQLite", "SimpleAndTabular")
    if "control_study" in b or timed or config.get("verify_setpoints"):
        for mode in ("Heating", "Cooling"):
            put(
                "Output:Variable",
                "*",
                "Zone Thermostat " + mode + " Setpoint Temperature",
                "Hourly",
            )
    put("Output:Table:SummaryReports", "AnnualBuildingUtilityPerformanceSummary")
    if "room_program" in b:
        codes = [program.SENSIBLE, program.LATENT]
        if shared is None:
            codes = [program.FLOW, program.POWER, *codes]
        for code in codes:
            put("Output:Variable", "*", code, "Hourly")
    room_variables = [
        "Zone Mean Air Temperature",
        "Zone Mean Radiant Temperature",
        "Zone Air Relative Humidity",
        "Zone Heating Setpoint Not Met Time",
        "Zone Cooling Setpoint Not Met Time",
    ]
    plant_variables = [
        "Cooling Coil Total Cooling Energy",
        "Heating Coil Heating Energy",
        "Cooling Coil Electricity Energy",
        "Heating Coil Electricity Energy",
        "Fan Electricity Energy",
    ]
    for code in room_variables + (plant_variables if shared is None else []):
        put("Output:Variable", "*", code, "Hourly")
    for met in [
        "Electricity:Facility",
        "Heating:Electricity",
        "Cooling:Electricity",
        "Fans:Electricity",
        "InteriorLights:Electricity",
        "InteriorEquipment:Electricity",
    ]:
        if shared is not None and met in {
            "Heating:Electricity",
            "Cooling:Electricity",
            "Fans:Electricity",
        }:
            continue
        for freq in ["Hourly", "Monthly", "RunPeriod"]:
            put("Output:Meter", met, freq)
    return "\n".join(lines) + "\n"


def specified(template):
    """ExpandObjects sends user flows to Sizing:Zone but leaves fan & coil on autosize."""
    rates = {}
    for line in template.splitlines():
        if line.startswith("HVACTemplate:Zone:PTHP,"):
            _, zone, _, q, *_ = line.split(",")
            rates[zone] = float(q)
    return rates


def fixed_flow(expanded, rates):
    import re

    fields = Counter()
    result = []
    key = None
    for line in expanded.splitlines():
        match = re.match(r"^\s*(Z\d+) PTHP", line)
        if match:
            key = match[1]
        if (
            line.lstrip().startswith(",")
            and "Minimum Outdoor Dry-Bulb Temperature for Compressor Operation" in line
        ):
            line = "  0" + line.lstrip()
        if line.strip().lower().startswith("autosize"):
            name = line.split("!-")[-1].strip().split(" {")[0]
            if name in {
                "Cooling Supply Air Flow Rate",
                "Heating Supply Air Flow Rate",
                "Maximum Flow Rate",
                "Rated Air Volume Flow Rate",
            }:
                value = rates[key]
            elif name in {
                "Cooling Outdoor Air Flow Rate",
                "Heating Outdoor Air Flow Rate",
                "No Load Outdoor Air Flow Rate",
                "Resistive Defrost Heater Capacity",
            }:
                value = 0
            elif name == "Maximum Supply Air Temperature from Supplemental Heater":
                value = 50
            else:
                raise ValueError("Unknown sizing field " + name)
            fields[key] += 1
            line = re.sub("autosize", str(value), line, flags=re.I)
        result.append(line)
    if fields != {k: 10 for k in rates}:
        raise ValueError("Unrecognized expansion")
    return "\n".join(result) + "\n"


def execute(out, epw, exe, text, *, expand=True):
    import json
    from bsa import energy_completion

    exe = Path(exe).resolve()
    version = subprocess.check_output([exe, "--version"], text=True).strip()
    if VERSION not in version:
        raise ValueError("EnergyPlus 25.2.0 required")
    out.mkdir(parents=True, exist_ok=False)
    (out / "in.idf").write_text(text, encoding="ascii")
    shutil.copyfile(epw, out / "climate.epw")
    with (out / "engine.log").open("w", encoding="utf8") as fp:
        if expand:
            shutil.copyfile(exe.with_name("Energy+.idd"), out / "Energy+.idd")
            subprocess.run(
                [exe.with_name("ExpandObjects.exe")],
                cwd=out,
                stdout=fp,
                stderr=subprocess.STDOUT,
                timeout=90,
                check=True,
            )
            (out / "Energy+.idd").unlink()
            text = fixed_flow((out / "expanded.idf").read_text(), specified(text))
        (out / "model.idf").write_text(text, encoding="ascii")
        job = subprocess.run(
            [exe, "-w", "climate.epw", "model.idf"],
            cwd=out,
            stdout=fp,
            stderr=subprocess.STDOUT,
            timeout=1200,
        )
    done = energy_completion.inspect(out, job.returncode, version, sha(exe))
    (out / "completion.json").write_text(json.dumps(done, indent=2))
    if not done["completion_verified"]:
        raise ValueError("EnergyPlus failed. Inspect " + str(out / "completion.json"))
    from bsa.energy_storage import finish
    finish(out, done)
    return done
