"""Explicit office research assumptions for otherwise unconfigured IFC rooms."""

from copy import deepcopy
from math import ceil, fsum, log, prod

PROFILE = "office"
BASIS = "Study assumption from the BSA office profile. Check project loads, equipment and criteria."
ROUTES = ("One shortest path per initial direction, two alternatives per allocation and a bounded "
          "set per feed count. Prefer distinct allocations. Search limits can exclude better routes.")


def coordinate_utilities(brief, room_count):
    """Apply only to a new office template, never to a supplied service brief."""
    # At most 3**4 assignments through four rooms, with two layouts per
    # assignment. Above four rooms the four-room feed limit requires two
    # or three feeds. Allow up to 81 layouts for each of those two counts.
    for name in ("water", "power"):
        routes = brief[name]["routing"]
        if room_count <= 4:
            routes.pop("layouts_per_source_count")
            routes["source"] = ("One shortest path per initial direction and two alternatives per allocation. "
                                "Keep every resulting allocation across the allowed feed counts.")
        else:
            routes["layouts_per_source_count"] = 81
            routes["source"] = ROUTES + " Keep up to 81 layouts per permitted feed count in each layer."
    brief["coordination"] = dict(method="strict_dominance", source=(
        "Office study. Compare all compatible generated networks. Retain replacement witnesses, "
        "preserve energy ties and check the whole product independently. Other routes may perform better."))


def bounds(counts, air, brief, annual, optics):
    """Conservative work counts after routing and before duty, clearance and tariff checks."""
    layouts = {k: sum(row["layouts"] for row in rows) for k, rows in counts.items()}
    feeds = {k: {n for row in rows for n in row["source_counts"]} for k, rows in counts.items()}
    dist, options = air["distribution"], annual["options"]
    annual_count = (layouts["air"] * len(optics["layouts"]) * len(options["heating"]) * len(options["cooling"])
                    * prod(len(dist[k]) for k in ("fans", "controls", "sizing")))
    water = brief["water"]["hardware"]
    power = brief["power"]["hardware"]
    variants = dict(air=annual_count, water=layouts["water"] * len(water["sizing"]) * len(water["supply"]),
                    power=layouts["power"] * len(power["sizing"]))
    groups = prod(len(row) for row in feeds.values())
    possible = prod(variants.values())
    # One winner per criterion and price case, plus at most one per feed tuple.
    issues = min(possible, 4 + len(air["prices"]["scenarios"]) + groups)
    return dict(
        source="Upper bounds before load, clearance and budget checks. Identical annual inputs can share a job.",
        requested=dict(evaluations=air["policy"]["search"]["max_evaluations"],
                       simulations=dist["operation"]["max_simulations"]),
        service_variants=variants, pooled=possible, feed_groups=groups,
        distinct_annual_jobs_max=annual_count, issued_models_max=issues,
        issued_water_trees_max=issues * max(feeds["water"], default=0))


def area(space):
    w, d, _ = space["size_m"]
    return w * d


def _grid(space, area_per_light):
    """Seek near-square cells using integer grid dimensions and an explicit density target."""
    w, d, _ = space["size_m"]
    count = w * d / area_per_light
    return list(min(((i, j) for i in range(1, 33) for j in range(1, 33) if i * j <= 128),
                    key=lambda p: (abs(log(p[0] * p[1] / count))
                                   + .24 * abs(log((w / p[0]) / (d / p[1]))), p)))


def _illumination(spec, spaces, height):
    spec.update(
        power_basis="replace_template_zone_lpd_from_ies_input_watts",
        source=("Regular integer grids near one synthetic fixture per 5, 6.5 or 8 square metres. "
                "Use the IES electrical input per fixture separately in each measured room. "
                "Place optical centres 75 mm below the lowest room top. Closed diffuse rooms, no "
                "daylight, furniture, shadows from routed services, glare checks or product claim."),
        mounting_m=round(height - .075, 6), baseline="full",
        sensors={r["id"]: [max(2, min(16, ceil(v))) for v in r["size_m"][:2]] for r in spaces},
        layouts={},
    )
    for name, target in (("full", 5), ("regular", 6.5), ("sparse", 8)):
        layout = {r["id"]: _grid(r, target) for r in spaces}
        if layout not in spec["layouts"].values():
            spec["layouts"][name] = layout


def _zones(config, spaces, north):
    """Keep the supplied synthetic curves. Scale only the room capacity and airflow allowances."""
    config["source"] = BASIS + " Fixed 20 and 24 deg C setpoints. Test the occupied band independently."
    for field in ("heating", "cooling"):
        selected = config["baseline"][field]
        config["options"][field] = {selected: config["options"][field][selected]}
    b = config["project"]["building"]
    reference = b["hvac"]["zones"][0]
    reference_area = area(b["spaces"][0])
    b["name"] = "Measured rooms with office study assumptions"
    b["source"] = (BASIS + " All measured spaces, opaque exposed faces, no window or solar aperture "
                   "inference. Reuse the synthetic office envelope, weekly schedules, 0.2 ACH infiltration "
                   "and intake assumptions. Equipment data do not represent observed or selected products.")
    b.pop("windows", None)
    b["spaces"] = spaces
    b["north_axis_deg"] = north
    b["hvac"]["zones"] = []
    for s in spaces:
        zone = dict(reference, id=s["id"], source=(
            "Scale the first annual-config.json test PTAC's cooling, resistance heat and air "
            "delivery by floor area. Keep COP, efficiencies and curves for this sensitivity only."))
        for key in ("cooling_capacity_w", "heating_capacity_w", "supply_flow_m3_s"):
            zone[key] *= area(s) / reference_area
        b["hvac"]["zones"].append(zone)
    return b


def _electric(b, light, watts):
    """Use a common planning load across options. Do not rely on low annual averages."""
    connected = {}
    evidence = {}
    plug_density = b["operation"]["equipment"]["watts_per_m2"]
    for space, unit in zip(b["spaces"], b["hvac"]["zones"], strict=True):
        uid = space["id"]
        circuits = [w * d for w, d in (row[uid] for row in light["layouts"].values())]
        loads = dict(
            equipment_w=area(space) * plug_density, lighting_w=max(circuits) * watts,
            unit_fan_w=unit["supply_flow_m3_s"] * unit["fan_pressure_pa"] / unit["fan_efficiency"],
            peak_coil_w=max(unit["heating_capacity_w"] / unit["heating_efficiency"],
                            unit["cooling_capacity_w"] / unit["cooling_cop"]),
        )
        connected[uid] = ceil(fsum(loads.values()) / 100) / 10
        evidence[uid] = dict(**loads, electrical_kw=connected[uid])
    return connected, evidence


def _routing(site, params, names, count, levels):
    n = len(names)
    site["service"].update(source_kinds=list(names), transit_kinds=[])
    site["connections"].update(
        source_count=max(2, min(3, n)), terminals_per_room=2 if n <= 3 else 1,
        source=(BASIS + " Candidate horizontal service interfaces in the selected plane in any room. "
                "Vertical plant, risers and terminals beyond these faces are excluded."))
    site["layer"]["source"] = (BASIS + " Level below the lowest room top. No penetration of physical "
                               "solids. Room interfaces without represented solids may be traversed.")
    params.update(source=ROUTES, max_sources=min(n, 3), max_rooms_per_source=min(n, 4),
                  paths_per_exit=1, layouts_per_assignment=2, layouts_per_source_count=count)
    if "levels_m" in site:
        site["levels_m"] = list(levels)
    else:
        site["layer"]["above_floor_m"], = levels


def _extend(schedules, field, total):
    # Extend only the selector. A larger flow still has to pass all hardware screens.
    for rows in schedules.values():
        rows[-1][field] = max(rows[-1][field], total)


def configure(templates, data, watts):
    """All example capacities and costs are hypothetical. Every field is retained for editing."""
    annual, light, air, brief = (deepcopy(templates[k]) for k in ("annual", "optics", "air", "brief"))
    spaces = data["spaces"]
    names = [r["id"] for r in spaces]
    height = min(s["size_m"][2] for s in spaces)
    if not 1 <= len(names) <= 6:
        raise ValueError("The office routing profile supports one to six measured spaces on one level")
    if max(abs(s["origin_m"][2] - spaces[0]["origin_m"][2]) for s in spaces) > 1e-7:
        raise ValueError("The office routing profile covers a common floor level only")
    if height <= 1.8:
        raise ValueError("Room height does not support the office profile's reserved service layers")
    _illumination(light, spaces, height)
    b = _zones(annual, spaces, data["orientation"]["north_axis_deg"])
    power_kw, loads = _electric(b, light, watts)
    duties = b["operation"]["ventilation"]["flow_m3_s_per_m2"] * 1000
    air_l_s = {s["id"]: duties * area(s) for s in spaces}
    site = air["site"]
    site["model"] = dict(adapter="ifc", frame=data["frame"], sha256=data["sha256"], kinds_by_uid=data["zones"])
    site["service"].update(by_kind_l_s_m2=dict.fromkeys(names, duties),
                           source=BASIS + " Use the office area airflow in annual-config.json.")
    dist = air["distribution"]
    dist["operation"].update(zones=data["zones"], source=BASIS + " All room GUIDs as measured.")
    dist["common_items"][0]["quantity"] = len(names)
    _extend(dist["sizing"], "through_l_s", fsum(air_l_s.values()))
    dist["source"] = BASIS + " Office supply sections and performance limits apply at each routed feed."
    dist["controls"]["hold"]["step_pa"] = 10
    dist["controls"]["hold"]["source"] = BASIS + " Common fixed command per tree, rounded up in 10 Pa steps."
    water, power = brief["water"], brief["power"]
    water_l_s = dict.fromkeys(names, .1)
    water["service"].update(by_kind_l_s=water_l_s,
                             source=BASIS + " Apply the 0.10 L/s Annex study withdrawal in each room.")
    power["service"].update(by_kind_kw=power_kw, source=(
        BASIS + " Connected allowance rounded up to 0.1 kW using the larger electric heating or "
        "rated cooling input, recirculation fan, largest lighting layout and full plug load."))
    _extend(water["hardware"]["sizing"], "through_l_s", fsum(water_l_s.values()))
    _extend(power["hardware"]["sizing"], "through_kw", fsum(power_kw.values()))
    top, middle, low = (round(height - offset, 6) for offset in (.33, .57, .78))
    _routing(site, air["routing"], names, 3, [top])
    _routing(water, water["routing"], names, 2, [middle, low])
    _routing(power, power["routing"], names, 2, [middle, top])
    brief["policy"].update(criterion="minimax_regret", source=(
        "Research default for unknown prices. Minimize worst opportunity cost across the four example "
        "scenarios. Also show reference cost, energy, initial cost and an illustrative weight of 2."))
    brief["source"] = (BASIS + " All IFC rooms treated as occupied offices. No observed use, utility "
                       "locations, concealed space, window properties, equipment or market prices inferred.")
    estimates = dict(air_l_s=air_l_s, water_l_s=water_l_s, power=loads, fixture_input_w=watts)
    return dict(brief=brief, annual=annual, optics=light, air=air), estimates
