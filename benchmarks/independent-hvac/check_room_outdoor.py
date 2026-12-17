"""Check dedicated outdoor paths from observed ports, solids and air schedules."""

import math
import shapely as sh
from shapely.affinity import rotate
from parity import require


def peak_coils(spec, required):
    """Rebuild the set from the brief, separately from the author's trial list."""
    cfg = spec.get("simulation", {}).get("intake_coils", {})
    equipment = {"Base": spec["ventilation"]["intake"]}
    for option in cfg.get("options", []):
        require(option["code"] not in equipment, "Duplicate intake option")
        equipment[option["code"]] = option
    return {
        code: unit
        for code, unit in equipment.items()
        if all(
            unit[k] + 1e-7 >= required[k]
            for k in ("sensible_w", "latent_w", "cooling_w", "heating_w")
        )
    }


def check_selection(spec, required, tag, control):
    capable = peak_coils(spec, required)
    if "intake_coils" in spec.get("simulation", {}):
        require(control.get("intake") == tag, "Intake control identity " + tag)
        name = control.get("coil")
    else:
        name = "Base"
    require(name in capable, "Intake design duty " + tag)
    return capable[name]


def bodies(elements):
    for mark, e in elements.items():
        if "axis_m" in e:
            p = sh.LineString([pt[:2] for pt in e["axis_m"]])
            if p.length > 1e-6:
                yield mark, p.buffer(e["diameter_mm"] / 2000, cap_style="flat")
            else:
                yield mark, sh.Point(p.coords[0]).buffer(e["diameter_mm"] / 2000)
        else:
            yield (
                mark,
                sh.MultiPoint(
                    [pt[:2] for pt in e["service_body"]["vertices_m"]]
                ).convex_hull,
            )


def check_outlet(points, port, angle, grade):
    """The 48 mm square drain collar tips with the pipe. Check both leading corners."""
    x, y, z = port["origin_m"]
    c, s = math.cos(angle), math.sin(angle)
    slope = math.atan(grade)
    lip = 0.024 * math.sin(slope)
    rise = 0.024 * math.cos(slope)
    normal = (s * math.cos(slope), -c * math.cos(slope), -math.sin(slope))
    require(math.dist(port["normal"], normal) < 1e-5, "Intake drain direction")
    tips = [
        (x + s * lip + c * t, y - c * lip + s * t, z + rise) for t in (-0.024, 0.024)
    ]
    for tip in tips:
        require(min(math.dist(tip, p) for p in points) < 1e-5, "Intake drain collar")
    return tips


def inspect(
    spec,
    key,
    source,
    issue,
    shell,
    records,
    zones,
    elements,
    losses,
    printed,
    room,
    profile,
    choice,
    local,
    thermal,
    terminals,
    exposed,
    bays,
    hoods,
):
    from check_room_layout import check_bay

    cfg = spec["ventilation"]
    data = choice["ventilation"]
    minimum = thermal["separate"]["lps"]
    q = math.ceil(minimum * 36 - 1e-6) / 10
    require(
        minimum > 0
        and abs(q - data["scheduled_m3h"]) < 1e-6
        and abs(data["required_lps"] - minimum) < 1e-5
        and data["field_verified"] is False,
        "Outdoor duty " + key,
    )
    devices = source["nodes"]
    number = room["number"]
    shapes = dict(bodies(elements))
    openings = []
    for _, _, _, (polygon, lo, hi, _) in shell.openings.values():
        if room["level_m"] < hi and lo < room["level_m"] + profile["height"]:
            openings.append(rotate(polygon, shell.north, origin=(0, 0)))
    groups = {}
    for kind, codes, sign, opposite in (
        ("intake", ("OA", "S"), 1, "E"),
        ("extract", ("X", "EA"), -1, "S"),
    ):
        eq = cfg[kind]
        side = data[kind]
        unit, hood, term, fan = [side[f] for f in ("unit", "hood", "terminal", "fan")]
        runs = {
            v["system"]: (k, v)
            for k, v in source["circuits"].items()
            if v["unit"] == unit
        }
        names = [runs[k][0] for k in codes]
        control = spec["fan_control"]
        require(
            set(codes) == runs.keys()
            and sorted(names) == side["circuits"]
            and source["fans"][fan]
            == dict(control, options=eq["fan_options"], circuits=names)
            and abs(side["q_m3h"] - q) < 1e-5
            and devices[term]["room"] == key
            and side["selection"] == eq["selection"]
            and side["wall"] in exposed,
            "Outdoor fan, exposure or schedule " + unit,
        )
        for tag, family, obj in (
            (unit, "AHU", eq),
            (hood, "hood", cfg["hood"]),
            (term, "terminal", cfg["terminal"]),
        ):
            node = devices[tag]
            connectors = elements[tag]["connectors"]
            air = [p for p in connectors if p["domain"] == "DomainHvac"]
            drains = [p for p in connectors if p["domain"] == "DomainPiping"]
            needs_drain = tag == unit and kind == "intake" and "intake_drain" in cfg
            attached = needs_drain and key in cfg.get("intake_dx", {})
            outlets = [p for p in drains if p["assigned_direction"] == "Out"]
            require(
                node["kind"] == family
                and node["floor"] == devices[local]["floor"]
                and obj["size"] == node["size"]
                and node["selection"] == obj["selection"]
                and obj["min_m3h"] <= q <= obj["max_m3h"]
                and (family == "AHU" or node["loss_pa"] == obj["loss_pa"])
                and len(air) == (2 if family == "AHU" else 1)
                and len(drains) == int(needs_drain) + 2 * int(attached)
                and len(outlets) == int(needs_drain)
                and sum(p["assigned_direction"] == "Bidirectional" for p in drains)
                == 2 * int(attached)
                and len(connectors) == len(air) + len(drains)
                and all(abs(p["flow_m3h"] - q) < 0.01 for p in air),
                "Outdoor physical duty " + tag,
            )
            sx, sy, sz = obj["size"]
            x, y, z = elements[tag]["origin_m"]
            expected = rotate(
                sh.box(x - sx / 2, y - sy / 2, x + sx / 2, y + sy / 2),
                node["angle"],
                origin=(x, y),
                use_radians=True,
            )
            points = elements[tag]["service_body"]["vertices_m"]
            # The coordination family places its solid case 12 mm inside
            # the envelope. Only the connector collars reach the end faces.
            panel = expected.buffer(-0.012, join_style="mitre")
            casing = expected
            allowed = expected.buffer(1e-5)
            if needs_drain:
                tips = check_outlet(
                    points, outlets[0], node["angle"], cfg["intake_drain"]["grade"]
                )
                require(
                    all(
                        allowed.covers(sh.Point(v[:2]))
                        or min(math.dist(t, v) for t in tips) < 1e-5
                        for v in points
                    ),
                    "Unexpected intake projection",
                )
                expected = expected.union(
                    sh.MultiPoint([t[:2] for t in tips])
                ).convex_hull
                allowed = expected.buffer(1e-5)
            require(
                not panel.is_empty
                and allowed.covers(shapes[tag])
                and all(abs(v[2] - z) < sz / 2 + 1e-5 for v in points)
                and all(
                    min(math.dist((i, j, k), v) for v in points) < 1e-5
                    for i, j in panel.exterior.coords
                    for k in (z - sz / 2 + 0.012, z + sz / 2 - 0.012)
                ),
                "Outdoor body " + tag,
            )
            for port in air:
                pos = port["origin_m"]
                require(
                    math.dist(
                        pos,
                        [
                            x + sy / 2 * port["normal"][0],
                            y + sy / 2 * port["normal"][1],
                            z,
                        ],
                    )
                    < 1e-5
                    and casing.boundary.distance(sh.Point(pos[:2])) < 1e-5
                    and shapes[tag].distance(sh.Point(pos[:2])) < 1e-5,
                    "Outdoor collar " + tag,
                )
            shapes[tag] = expected
        track = [hood, unit, term][::sign]
        for code, a, b in zip(codes, track, track[1:]):
            _, network = runs[code]
            (mark,) = network["ducts"]
            d = network["ducts"][mark]
            e = elements[mark]
            require(
                all(
                    network[k] == eq[k]
                    for k in ("fixed_pa", "reserve_pa", "available_pa")
                )
                and (a, b) == (d["a"], d["b"])
                and abs(spec["run_k"] - d["k"]) < 1e-8
                and abs(e["flow_m3h"] - q) < 0.01
                and e["length_m"] >= spec["min_run_m"] - 1e-5,
                "Outdoor connection " + mark,
            )
            if hood in (a, b):
                wall = shell.walls[exposed[side["wall"]]][1][0]
                boundary = rotate(wall, shell.north, origin=(0, 0))
                axis = sh.LineString([v[:2] for v in e["axis_m"]])
                chord = axis.intersection(boundary)
                require(
                    chord.length > 0
                    and side["probe"] == mark + "@" + side["wall"]
                    and not shapes[hood].intersects(room_poly := profile["outline"])
                    and room_poly.covers(shapes[unit])
                    and room_poly.covers(shapes[term]),
                    "Wrong facade " + hood,
                )
                section = chord.buffer(
                    e["diameter_mm"] / 2000 + spec["clearance"]["opening_margin_m"],
                    cap_style="flat",
                )
                gap = min(
                    (
                        min(shapes[hood].distance(p), section.distance(p))
                        for p in openings
                    ),
                    default=None,
                )
                require(
                    (gap is None and side["opening_clear_m"] is None)
                    or (
                        gap is not None
                        and side["opening_clear_m"] is not None
                        and abs(gap - side["opening_clear_m"]) < 2e-5
                        and gap >= cfg["opening_clear_m"] - 1e-5
                    ),
                    "Opening distance " + hood,
                )
        row = records.pop(side["access"]["mark"])
        require(
            row["id"] == issue["native_review"]["access_zones"][key + "/" + kind]["id"],
            "Missing outdoor access " + unit,
        )
        bays[unit] = check_bay(
            row,
            elements[unit],
            eq,
            devices[unit],
            profile["outline"],
            side["access"],
            zones[devices[unit]["floor"]],
        )
        selected = issue["fan_selections"][fan]
        pa = sum(max(losses[k].values()) for k in names) + control["added_filter_pa"]
        watts = pa * q / 3600 / eq["fan_options"][selected]["efficiency"]
        point = elements[term]["origin_m"][:2]
        require(
            abs(watts - side["loaded_w"]) < 1e-4
            and issue["filter_response"][fan]["minimum_fraction"]
            >= control["minimum_retained_fraction"] - 1e-7
            and all(
                math.dist(point, v) >= spec["min_separation_m"] - 1e-5
                for v in terminals[opposite]
            ),
            "Outdoor operating point or spacing " + unit,
        )
        printed(
            [
                number,
                unit,
                fan,
                hood,
                side["wall"],
                term,
                f"{watts:.2f}",
                f"{eq['access_m']:.3f}",
                "Check" if gap is None else f"{gap:.3f}",
            ]
        )
        groups[kind] = (unit, shapes[hood], point, watts)
        hoods[hood] = (kind, shapes[hood])
    a, hi, vi, load = groups["intake"]
    b, hx, vx, _ = groups["extract"]
    edge = hi.distance(hx)
    span = math.dist(vi, vx)
    require(
        edge >= cfg["hood_clear_m"] - 1e-5
        and span >= spec["min_separation_m"] - 1e-5
        and abs(edge - data["hood_clear_m"]) < 1e-5
        and abs(span - data["terminal_separation_m"]) < 1e-5,
        "Outdoor separation " + key,
    )
    printed(
        [
            number,
            a,
            b,
            f"{minimum:.2f}",
            f"{q:.1f}",
            f"{q:.1f}",
            f"{edge:.3f}",
            f"{span:.3f}",
        ]
    )
    ratio = q / (3.6 * minimum)
    peak = {k: ratio * v for k, v in thermal["separate"].items() if k != "lps"}
    peak["sensible_w"] += load
    peak["cooling_w"] = peak["sensible_w"] + peak["latent_w"]
    reserved = {k: v * (1 + spec["reserve_fraction"]) for k, v in peak.items()}
    offered = check_selection(
        spec, reserved, a, source.get("controls", {}).get(local, {})
    )
    capacities = []
    require(abs(data["supply_fan_w"] - load) < 1e-4, "Supply heat " + a)
    for k in ("sensible_w", "latent_w", "cooling_w", "heating_w"):
        required = reserved[k]
        require(
            abs(peak[k] - data["peak"][k]) < 1e-4
            and abs(required - data["required"][k]) < 1e-4,
            "Outdoor rating " + k,
        )
        capacities.append(f"{required:.1f} / {offered[k]:.1f}")
    try:
        printed([number, a, f"{load:.2f}", *capacities])
    except ValueError as exc:
        raise ValueError(
            f"Check printed capacity for room {number}, {a}, coil {offered.get('code', 'Base')}. "
            "Expected W " + ", ".join(capacities)
        ) from exc
    return data


def clear(spec, source, elements, bays, hoods):
    for tag, (kind, p) in hoods.items():
        for other, q in hoods.values():
            require(
                kind == other
                or p.distance(q) >= spec["ventilation"]["hood_clear_m"] - 1e-5,
                "Cross-room intake clearance " + tag,
            )
    parts = dict(bodies(elements))
    for k, bay in bays.items():
        gap = spec["clearance"]["clearance_m"] - 1e-5
        level = source["nodes"][k]["floor"]
        for h, v in bays.items():
            if k != h and source["nodes"][h]["floor"] == level:
                require(bay.distance(v) >= gap, "Intersecting access zones")
        for h, p in parts.items():
            if h == k:
                continue
            el = elements[h]
            if "axis_m" in el:
                z = [v[2] for v in el["axis_m"]]
                low, high = (
                    min(z) - el["diameter_mm"] / 2000,
                    max(z) + el["diameter_mm"] / 2000,
                )
            else:
                heights = [v[2] for v in el["service_body"]["vertices_m"]]
                low, high = min(heights), max(heights)
            z = elements[k]["origin_m"][2]
            half = source["nodes"][k]["size"][2] / 2
            require(
                min(z + half, high) - max(z - half, low) <= -gap
                or bay.distance(p) >= gap,
                "Access clash " + k + " / " + h,
            )
