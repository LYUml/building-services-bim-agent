"""Independently bind generated IDF flow objects and native SQLite zone assignments."""

from math import isclose

from . import background


def check_idf(path, brief, rooms):
    """Accept only the generated, constant, one-object-per-zone ventilation model."""
    feeds = brief["_intake"]["zones"]
    served = {r["key"] for r in rooms}
    text = path.read_text(encoding="ascii")
    objects = {}
    for chunk in " ".join(s.split("!", 1)[0] for s in text.splitlines()).split(";"):
        name, *args = (v.strip().upper() for v in chunk.split(","))
        if name.startswith(("ZONEVENTILATION:", "ZONEINFILTRATION:")):
            if (
                name not in ("ZONEVENTILATION:DESIGNFLOWRATE", "ZONEINFILTRATION:DESIGNFLOWRATE")
                or len(args) < 3
            ):
                raise ValueError("Unexpected ventilation or infiltration model")
            key = ("supply" if name.startswith("ZONEVENTILATION:") else "background", args[1])
            if key in objects:
                raise ValueError("Duplicate zone air exchange object")
            objects[key] = args
    if set(objects) != ({("supply", k) for k in feeds} | {("background", k) for k in served}):
        raise ValueError("Wrong IDF air exchange zone coverage")
    for k in served:
        inf = objects["background", k]
        if (
            inf[:7] != [k + "AIR", k, "CONSTANT", "AIRCHANGES/HOUR", "", "", ""]
            or len(inf) != 12
            or float(inf[7]) != background(brief, k)
            or inf[8:] != ["1", "0", "0", "0"]
        ):
            raise ValueError("Incorrect background infiltration for " + k)
    for k, row in feeds.items():
        vent = objects["supply", k]
        if (
            len(vent) != 27
            or vent[:4] != [k + "OUTDOOR", k, "CONSTANT", "FLOW/ZONE"]
            or vent[5:9] != ["", "", "", "INTAKE"]
            or float(vent[4]) != row["flow_l_s"] / 1000
            or float(vent[9]) != row["pressure_pa"]
            or float(vent[10]) != row["total_efficiency"]
            or vent[11:]
            != [
                "1",
                "0",
                "0",
                "0",
                "-100",
                "",
                "100",
                "",
                "-100",
                "",
                "-100",
                "",
                "100",
                "",
                "40",
                "STANDARD",
            ]
        ):
            raise ValueError("Incorrect constant mechanical intake for " + k)


def nominal(con, brief, zones):
    feeds = brief["_intake"]["zones"]
    for table, users, suffix in (
        ("NominalVentilation", feeds, "OUTDOOR"),
        ("NominalInfiltration", zones, "AIR"),
    ):
        rows = con.execute(
            "SELECT ZoneName,ObjectName,ScheduleName,DesignLevel,Volume FROM "
            + table
            + " JOIN Zones USING(ZoneIndex) JOIN Schedules USING(ScheduleIndex)"
        ).fetchall()
        if sorted(r[0] for r in rows) != sorted(users):
            raise ValueError("Unexpected nominal exchange objects in " + table)
        for key, name, schedule, flow, volume in rows:
            expected = (
                feeds[key]["flow_l_s"] / 1000
                if suffix == "OUTDOOR"
                else background(brief, key) * volume / 3600
            )
            if (
                name != key + suffix
                or schedule != "CONSTANT"
                or not isclose(flow, expected, rel_tol=1.0e-8, abs_tol=1.0e-12)
            ):
                raise ValueError("Wrong zone or schedule in " + table)
