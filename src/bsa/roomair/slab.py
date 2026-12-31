"""Ground-coupled sensitivity using EnergyPlus Kiva and measured model faces."""

import math
import shapely as sh

from .operation import governing

PARAMS = {
    "core_w_mk",
    "core_kg_m3",
    "core_j_kgk",
    "insulation_kg_m3",
    "insulation_j_kgk",
}
NOTE = "Sensitivity only. Verify ground contact, layer order, soil and edge construction. Keep the exposed floor design load."
TITLE = "Ground contact and occupied comfort"


def validate(b):
    if "ground_study" not in b.get("ifc", {}):
        return
    p = b["ifc"]["ground_study"]
    if (
        not isinstance(p, dict)
        or set(p) != PARAMS | {"source", "basis", "max_gap_m", "insulation_names"}
        or p["basis"] != "assumption"
        or not isinstance(p["source"], str)
        or not p["source"].strip()
        or not p["source"].isprintable()
        or len(p["source"]) > 110
        or not p["source"].isascii()
        or not b.get("split")
        or "operating_hours" not in b["simulation"]
        or type(p["max_gap_m"]) not in (int, float)
        or not 0 <= p["max_gap_m"] <= 0.05
        or not isinstance(p["insulation_names"], list)
        or not p["insulation_names"]
        or any(not isinstance(s, str) or not s.strip() for s in p["insulation_names"])
        or len(set(p["insulation_names"])) != len(p["insulation_names"])
        or any(
            type(p[t]) not in (int, float) or not math.isfinite(p[t]) or p[t] <= 0
            for t in PARAMS
        )
    ):
        raise ValueError("Review the IFC ground study assumptions")


def inputs(evidence, p, u):
    if evidence.get("reason"):
        return dict(reason=evidence["reason"])
    if abs(evidence["gap_m"]) > p["max_gap_m"]:
        return dict(reason="Slab outside the assumed grade band")
    layers = [t for t in evidence["layers"] if t["thickness_m"] != 0]
    total = sum(t["thickness_m"] for t in layers)
    if (
        not layers
        or not math.isclose(total, evidence["depth_m"], abs_tol=1e-5)
        or any(not t["name"] or t["thickness_m"] <= 0 for t in layers)
    ):
        return dict(reason="Check material thickness against the slab solid")
    insulation = [t["name"] in p["insulation_names"] for t in layers]
    if (
        not any(insulation)
        or all(insulation)
        or sum(a != b for a, b in zip(insulation, insulation[1:])) != 1
    ):
        return dict(reason="Check the assumed continuous insulation against IFC layers")
    outer = round(
        sum(
            t["thickness_m"]
            for t, chosen in zip(layers, insulation, strict=True)
            if chosen
        ),
        7,
    )
    core = round(total - outer, 7)
    # Retain the same nominal assembly resistance as the exposed-floor study.
    resistance = 1 / u - 0.17 - core / p["core_w_mk"]
    if not math.isfinite(resistance) or resistance <= 0:
        return dict(reason="Core exceeds the available thermal resistance")
    return dict(
        core_m=core,
        insulation_m=outer,
        insulation_w_mk=outer / resistance,
        height_m=round(evidence["top_m"] - evidence["grade_m"], 6),
        exposed_m=evidence["perimeter_m"],
    )


def prepare(m, b, rooms):
    validate(b)
    screen = m.get("ground_screen")
    if "ground_study" not in b.get("ifc", {}):
        if screen is not None:
            raise ValueError("Ground comparison needs a source assumption")
        return None
    if (
        not screen
        or not m.get("ifc_sha256")
        or m["ifc_sha256"] != screen["ifc_sha256"]
        or screen["site"] != m["site"]
        or screen["field_verified"] is not False
    ):
        raise ValueError("Missing IFC ground screen")
    p = b["ifc"]["ground_study"]
    result = dict(assumption=p, rooms={}, status="review", site=screen["site"])
    if not any(r["base"] for r in rooms) or screen.get("reason"):
        result["reason"] = screen.get("reason", "No base rooms in the selected scope")
        return result
    if {r["id"] for r in rooms if r["base"]} != set(screen["rooms"]):
        raise ValueError("Missing IFC ground face evidence")
    for r in rooms:
        if not r["base"]:
            continue
        e = screen["rooms"][r["id"]]
        if "reason" not in e:
            length = sum(math.dist(t["a"], t["b"]) for t in r["edges"] if t["out"])
            if (
                abs(r["z"] - e["top_m"]) > 0.001
                or not math.isclose(
                    e["area_m2"], r["sim_area_m2"], rel_tol=1e-5, abs_tol=1e-5
                )
                or not math.isclose(e["perimeter_m"], length, abs_tol=1e-6)
                or abs(e["top_m"] - e["underside_m"] - e["depth_m"]) > 1e-6
                or abs(e["underside_m"] - e["grade_m"] - e["gap_m"]) > 1e-6
            ):
                raise ValueError("Ground evidence differs from thermal geometry")
        result["rooms"][r["key"]] = dict(
            id=r["id"], evidence=e, **inputs(e, p, b["loads"]["base"])
        )
    if any("reason" in q for q in result["rooms"].values()):
        result["reason"] = "Resolve every affected floor before running the comparison"
    return result


def active(study):
    return study is not None and "reason" not in study


def floor(put, room, study):
    """One foundation per room. Internal triangulation edges have no exposure."""
    k = room["key"]
    p = study["assumption"]
    q = study["rooms"][k]
    core, skin, edge, slab, foundation = [
        name + k for name in ("Core", "Skin", "Edge", "Slab", "Soil")
    ]
    put(
        "Material",
        core,
        "MediumSmooth",
        q["core_m"],
        p["core_w_mk"],
        p["core_kg_m3"],
        p["core_j_kgk"],
    )
    put(
        "Material",
        skin,
        "MediumRough",
        q["insulation_m"],
        q["insulation_w_mk"],
        p["insulation_kg_m3"],
        p["insulation_j_kgk"],
    )
    put("Construction", edge, core)
    put("Construction", slab, skin, core)
    put("Foundation:Kiva", foundation, *([""] * 11), q["height_m"], 0, edge)
    polygon = sh.Polygon([e["a"] for e in room["edges"]]).simplify(1e-6)
    ring = list(polygon.exterior.coords)[:-1]
    put(
        "BuildingSurface:Detailed",
        k + "F",
        "Floor",
        slab,
        k,
        "",
        "Foundation",
        foundation,
        "NoSun",
        "NoWind",
        "",
        len(ring),
        *(round(x, 6) for a in reversed(ring) for x in (*a, room["z"])),
    )
    put(
        "SurfaceProperty:ExposedFoundationPerimeter",
        k + "F",
        "TotalExposedPerimeter",
        q["exposed_m"],
    )
    put("Output:Variable", k + "F", "Surface Inside Face Temperature", "Hourly")


def readings(con, study, b):
    import numpy as np
    from .hourly_meters import series

    _, hour, value = series(con)
    occupied = np.isin(hour, b["simulation"]["awake_hours"])
    records = {}
    for key, q in study["rooms"].items():
        surfaces = con.execute(
            """SELECT c.Name,s.Area FROM Surfaces s JOIN Constructions c
        USING(ConstructionIndex) WHERE s.SurfaceName=? AND s.ClassName='Floor'""",
            (key + "F",),
        ).fetchall()
        if (
            len(surfaces) != 1
            or surfaces[0][0] != "SLAB" + key
            or not math.isclose(surfaces[0][1], q["evidence"]["area_m2"], rel_tol=1e-5)
        ):
            raise ValueError("Missing simulated ground floor " + key)
        surface = value(key + "F", "Surface Inside Face Temperature", "C")
        records[key] = dict(
            mean_occupied_floor_c=float(surface[occupied].mean()),
            min_occupied_floor_c=float(surface[occupied].min()),
        )
    return records


def summary(study, annual):
    if active(study) != ("ground" in annual):
        raise ValueError("Missing or unexpected ground simulation")
    if not active(study):
        return study
    before, case = annual["base"], annual["ground"]
    if case["zones"].keys() != before["zones"].keys():
        raise ValueError("Incomplete foundation comparison")

    def describe(z):
        return dict(
            normal_h=z["comfort"]["inside_hours"],
            sensitive_h=z["sensitivity"]["inside_hours"],
            unmet_h=z["unmet_heating_h"] + z["unmet_cooling_h"],
            status=governing(z)[1],
        )

    result = {}
    for key, row in study["rooms"].items():
        result[key] = dict(
            row,
            primary=describe(before["zones"][key]),
            coupled=describe(case["zones"][key]),
            **case["floor_readings"][key],
        )
    return dict(
        study,
        rooms=result,
        primary_kwh=before["hvac_kwh"],
        coupled_kwh=case["hvac_kwh"],
        sql_sha256=case["sql_sha256"],
        idf_sha256=case["idf_sha256"],
        warnings=len(case["warnings"]),
    )


def fields(key, q):
    if "reason" in q:
        return [key, q["reason"]]
    e = q["evidence"]
    if "coupled" not in q:
        return [key, "Comparison held for another room"]

    def pair(name):
        z = q[name]
        return f"{z['normal_h']} / {z['sensitive_h']}"

    return [
        key,
        f"{e['depth_m'] * 1000:.1f}",
        f"{e['gap_m'] * 1000:+.1f}",
        f"{q['exposed_m']:.2f}",
        f"{q['min_occupied_floor_c']:.1f}",
        pair("primary"),
        pair("coupled"),
        f"{q['coupled']['unmet_h']:.2f}",
        q["coupled"]["status"].upper(),
    ]


def balance(study):
    if not active(study):
        return "Review required. " + study["reason"]
    return (
        f"Annual HVAC electricity    Exposed {study['primary_kwh']:.2f} kWh    /    "
        f"Ground {study['coupled_kwh']:.2f} kWh    /    Change {study['coupled_kwh'] - study['primary_kwh']:+.2f} kWh    /    Simulation warnings {study['warnings']}"
    )


def pages(study, page, row, txt, ink, rust):
    items = sorted(study["rooms"].items())
    xs = [40, 103, 177, 247, 326, 409, 533, 658, 732]
    for i in range(0, max(1, len(items)), 11):
        page(
            TITLE,
            "Occupied hours meeting both limits at the primary and sensitivity speeds. Unmet hours include heating and cooling.",
        )
        row(
            125,
            xs,
            [
                "Room",
                "Slab mm",
                "Gap mm",
                "Edge m",
                "Min C",
                "Exposed h",
                "Ground h",
                "Unmet h",
                "Check",
            ],
            True,
        )
        for j, (k, q) in enumerate(items[i : i + 11]):
            values = fields(k, q)
            row(148 + j * 20, xs if len(values) > 2 else [40, 103], values)
        txt(37, 383, balance(study), 10, ink, True)
        txt(
            37,
            411,
            "Gap runs from terrain to slab underside. Edge is the exterior wall contact. Min C is the lowest occupied hourly floor temperature.",
            10,
        )
        txt(
            37,
            434,
            "Kiva uses a separate foundation per room, insulation below the heavy layer and default soil. See inputs and ground_review for assumptions.",
            10,
        )
        txt(37, 457, study["assumption"]["source"], 10)
        txt(37, 480, NOTE, 10, rust, True)
        if active(study):
            txt(37, 507, "Expanded model SHA-256   " + study["idf_sha256"], 9)
            txt(37, 528, "Hourly database SHA-256   " + study["sql_sha256"], 9)


def verify(text, study):
    body = " ".join(text.split())
    rooms = study["rooms"]
    count = max(1, math.ceil(len(rooms) / 11))
    labels = [TITLE, NOTE, balance(study)]
    if active(study):
        labels += [study["idf_sha256"], study["sql_sha256"]]
    if any(body.count(" ".join(label.split())) != count for label in labels) or any(
        body.count(" ".join(fields(k, q))) != 1 for k, q in rooms.items()
    ):
        raise ValueError("Ground report differs from simulated floors")
