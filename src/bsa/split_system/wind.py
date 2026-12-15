"""Check the proposed condenser outlet against the same hours as the coil model."""

from contextlib import closing
import csv
import math
import sqlite3

import numpy as np

from bsa.roomair import annual, energy
from .performance import DATA

AXES = "metres, +X east +Y north +Z up"
GUIDES = {
    "4P519439-12W": dict(
        units=["RXM25R9", "RXM35R9"],
        page=28,
        **{k: DATA["sources"]["da2"][k] for k in ("url", "sha256")},
    ),
    "4P519439-14P": dict(
        units=["RXM50R", "RXM60R"],
        page=26,
        url="https://www.daikin.eu/content/dam/document-library/Installer-reference-guide/ac/split/RXF-B.ARXF-A.ARXM-R.RXM-R_Installer%20reference%20guide_4PEN519439-14P_English.pdf",
        sha256="2a859855a5861e8988aa6593458705e39fd41e15b6b382a1d2de7eba3374133a",
    ),
}
# Both installer references discuss opposing wind at 18 km/h. Neither
# specifies a direction sector, an annual allowance or a derating curve.
SPEED = 18 / 3.6


def direction(items, name, product):
    """The straight pair enters the rear face. Its direction points outwards."""
    unit = items[name]
    depth = product["size_mm"][1] / 1000
    if unit["comment"] != product["outdoor"]:
        raise ValueError("Wind review model mismatch " + name)
    vectors = []
    for kind in ("G", "L"):
        tag = kind + name[1:]
        pipe = items[tag]
        p, q = np.array(pipe["start"]), np.array(pipe["end"])
        delta = q - p
        length = math.hypot(*delta[:2])
        if not np.isfinite(delta).all() or length < 0.01 or abs(delta[2]) > 0.0002:
            raise ValueError("Check level pipe run for " + name)
        ports = [t for t in unit["ports"] if t["connected"] and t["owners"] == [tag]]
        if len(ports) != 1 or not math.dist(ports[0]["xyz"], q) <= 0.0002:
            raise ValueError("Missing outdoor rear connection " + tag)
        axis = delta[:2] / length
        offset = (np.asarray(unit["xyz"])[:2] - q[:2]) @ axis
        tangent = [math.cos(unit["angle"]), math.sin(unit["angle"])]
        if not (abs(offset - depth / 2) <= 0.0002 and abs(axis @ tangent) < 1e-5):
            raise ValueError("Check outdoor rear face " + name)
        vectors.append(axis)
    if math.dist(*vectors) > 1e-5:
        raise ValueError("Outdoor pipe bearings disagree " + name)
    x, y = vectors[0]
    return math.degrees(math.atan2(x, y)) % 360


def station(path, brief):
    energy.weather(path, brief)
    with path.open(encoding="latin1", newline="") as f:
        values = list(csv.reader(f))[8:]
    # EPW uses the direction FROM which the wind blows, clockwise from north.
    readings = np.full((8760, 2), np.nan)
    for i, r in enumerate(values):
        try:
            azimuth, speed = float(r[20]), float(r[21])
        except (ValueError, IndexError):
            continue
        if 0 <= azimuth <= 360 and 0 <= speed <= 40:
            readings[i] = azimuth, speed
    return readings.T


def compare(azimuth, weather, cool, heat):
    bearing, speed = weather
    if not (bearing.shape == speed.shape == cool.shape == heat.shape and speed.size):
        raise ValueError("Mismatched operating hours")
    valid = np.isfinite(bearing) & np.isfinite(speed)
    projection = speed * np.cos(np.deg2rad(bearing - azimuth))
    # Two project screens, without assigning an aerodynamic correction.
    opposing = valid & (speed >= SPEED) & (projection > 1e-9)
    head = opposing & (projection >= SPEED - 1e-9)
    active = cool | heat
    ids = np.flatnonzero(active & valid)
    peak = None
    if ids.size:
        idx = int(ids[np.argmax(projection[ids])])
        if projection[idx] > 1e-9:
            peak = dict(
                hour_of_year=idx + 1,
                from_deg=float(bearing[idx]),
                speed_ms=float(speed[idx]),
                component_ms=float(projection[idx]),
            )
    return dict(
        discharge_deg=azimuth,
        operating_hours=int(active.sum()),
        missing_during_operation=int((active & ~valid).sum()),
        opposing_hours=int((opposing & active).sum()),
        component_hours=int((head & active).sum()),
        cooling_hours=int((head & cool).sum()),
        heating_hours=int((head & heat).sum()),
        peak=peak,
    )


def duties(sql, base, keys):
    """Bind each pair of hourly masks to an independently checked coil energy sum."""
    if energy.sha(sql) != base["sql_sha256"] or set(keys) != set(base["zones"]):
        raise ValueError("Wind comparison scope or simulation changed")
    masks = {}
    with closing(sqlite3.connect(sql.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        _, _, values = annual.series(db)
        for key in keys:
            cool = values(
                key + " PTHP COOLING COIL", "Cooling Coil Total Cooling Energy"
            )
            heat = values(key + " PTHP HEATING COIL", "Heating Coil Heating Energy")
            for duty, kind in ((cool, "cooling"), (heat, "heating")):
                annual.equal(
                    duty.sum() / 3_600_000,
                    base["zones"][key][kind + "_thermal_kwh"],
                    key + " " + kind,
                )
            masks[key] = cool > 0, heat > 0
    return masks


def evaluate(m, b, service, receipt, results, folder, *, profiles=None):
    """Use only validated base-run records and reopened service connections."""
    base = results["base"]
    chart = {name: code for code, g in GUIDES.items() for name in g["units"]}
    products = {v["outdoor"]: v for v in DATA["devices"].values()}
    sql = folder / "base/eplusout.sql"
    epw = folder / "base/climate.epw"
    if (
        energy.sha(sql) != base["sql_sha256"]
        or results["weather_sha256"] != b["simulation"]["epw_sha256"]
    ):
        raise ValueError("Wind comparison needs the original annual calculation")
    out = dict(
        status="review",
        site_verified=False,
        speed_ms=SPEED,
        guides=GUIDES,
        weather_sha256=results["weather_sha256"],
        sql_sha256=base["sql_sha256"],
        units={},
        basis="Station wind and hours of simulated coil duty. The proposed outlet is opposite the paired connections. Verify the grille, local wind, reflections and any baffle on site.",
    )
    if m.get("units") != AXES:
        out["reason"] = "Survey true north and axis convention required"
        return out
    weather = station(epw, b)
    out["missing_weather_hours"] = int((~np.isfinite(weather[1])).sum())
    zones = {k: v.get("zone_key", k) for k, v in service["rooms"].items()}
    masks = duties(sql, base, set(zones.values()))
    for key, v in service["rooms"].items():
        tag = "O" + key[1:]
        model = v["outdoor"]
        angle = direction(receipt["services"]["items"], tag, products[model])
        profile = weather, *masks[zones[key]]
        if profiles is not None:
            profiles[key] = profile
        out["units"][tag] = dict(
            model=model, guide=chart[model], **compare(angle, *profile)
        )
    return out


def label(name, data):
    if not data["units"]:
        return name + "   /   Confirm survey north before wind assessment"
    v = data["units"][name]
    missing = "   /   incomplete weather" if v["missing_during_operation"] else ""
    return (
        f"{name}   /   Outlet {v['discharge_deg']:.1f} deg true   /   Opposing component >= 5 m/s"
        f"   /   {v['component_hours']} modelled h" + missing
    )


def verify_sheet(export, sheet, level, data):
    import ezdxf

    x0, y0 = sheet["window"][:2]
    scale = sheet["scale"]
    entries = [
        ((v.dxf.insert.x - x0) / scale, (v.dxf.insert.y - y0) / scale, v.dxf.text)
        for v in ezdxf.readfile(export).modelspace().query("TEXT")
    ]
    height = min(178.0, 406 / len(level["rooms"]))
    for i, r in enumerate(level["rooms"], 1):
        tag = "O" + r["key"][1:]
        y = 530 - height * i
        if [v for a, b, v in entries if abs(a - 240) < 0.05 and abs(y - b) < 0.05] != [
            label(tag, data)
        ]:
            raise ValueError("Reopened wind note " + tag)


TITLE = "Wind at the proposed outdoor outlets"


def fields(tag, values):
    peak = values["peak"]
    return [
        tag,
        values["model"],
        f"{values['discharge_deg']:.1f}",
        values["operating_hours"],
        values["opposing_hours"],
        values["component_hours"],
        values["cooling_hours"],
        values["heating_hours"],
        values["missing_during_operation"],
        f"{peak['component_ms']:.2f}" if peak else "-",
    ]


def verify_report(text, data):
    content = " ".join(text.split())
    if TITLE not in content:
        raise ValueError("Missing wind review page")
    for tag, v in data["units"].items():
        if " ".join(map(str, fields(tag, v))) not in content:
            raise ValueError("Wind report values " + tag)


def pages(data, page, row, txt, ink, rust):
    units = sorted(data["units"].items())
    if not units:
        page(TITLE, "True north could not be established from the model.")
        txt(36, 136, data["reason"], 12, rust, True)
        return
    for first in range(0, len(units), 12):
        page(
            TITLE,
            "Station winds during simulated heating or cooling duty. Bearings clockwise from true north. Check local air movement before installation.",
        )
        cols = [41, 103, 195, 269, 339, 419, 500, 563, 626, 702]
        row(
            125,
            cols,
            [
                "Unit",
                "Model",
                "Outlet deg",
                "Active h",
                "Against h",
                "Axial h",
                "Cool h",
                "Heat h",
                "Missing h",
                "Peak m/s",
            ],
            True,
        )
        for i, (tag, v) in enumerate(units[first : first + 12]):
            row(150 + 18 * i, cols, fields(tag, v))
        for i, line in enumerate(
            [
                "The gas and liquid lines enter the proposed rear face. Verify the actual grille, wind direction and space for a baffle.",
                "Against counts active hours with station wind at least 5 m/s and a positive component towards the outlet.",
                "Axial counts hours when that component alone reaches 5 m/s. Cool and heat split those hours by coil duty.",
                "Active means positive modelled coil output during the hour. It does not establish continuous fan operation.",
                "Peak is the largest opposing component during operation. Missing station readings contribute no counts.",
                f"Weather hours without usable wind data     {data['missing_weather_hours']} of 8,760. No corrections for facade shelter, height or local turbulence.",
                "Daikin installer references     4P519439-12W p28 and 4P519439-14P p26. Opposing wind guidance starts at 18 km/h.",
                "The two hourly screens are project diagnostics. They establish neither recirculation nor a quantified capacity change.",
            ]
        ):
            txt(37, 391 + i * 19, line, 10, rust if i in (0, 7) else ink, i in (0, 7))
