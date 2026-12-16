"""Read-only verification of room-based recirculation from native geometry."""

import math

import ezdxf
import shapely as sh
from shapely import affinity
from parity import read, require, sha


def regions(room, points):
    """Clip by pairwise bisectors, independently of the designer's Voronoi construction."""
    extent = 4 * room.length
    for a in points:
        region = room
        for b in points:
            if b == a:
                continue
            x, y = [(u + v) / 2 for u, v in zip(a, b)]
            dx, dy = [(u - v) * extent / math.dist(a, b) for u, v in zip(a, b)]
            half = sh.Polygon(
                [
                    (x - dy, y + dx),
                    (x + dy, y - dx),
                    (x + dy + dx, y - dx + dy),
                    (x - dy + dx, y + dx + dy),
                ]
            )
            region = region.intersection(half)
        require(region.area > 0, "Empty supply area")
        yield a, region


def farthest(room, points):
    return max(
        math.dist(p, a)
        for a, region in regions(room, points)
        for p in sh.get_coordinates(region)
    )


def check_bay(block, node, equipment, plan, room, record, zones):
    require(
        "unavailable" not in block and block["mark"] == block["name"],
        "Invalid native bay",
    )
    width, depth, height = equipment["size"]
    h = equipment["access_m"]
    x, y, z = node["origin_m"]
    angle = plan["angle"]
    shapes = []
    for pts, elev in (
        (block["upper"], z + height / 2),
        (block["lower"], z - height / 2),
    ):
        poly = sh.Polygon([p[:2] for p in pts])
        require(
            poly.is_valid and all(abs(p[2] - elev) < 1e-5 for p in pts),
            "Native access height",
        )
        local = affinity.rotate(poly, -angle, origin=(x, y), use_radians=True)
        sign = 1 if local.centroid.x > x else -1
        require(
            sign == record["side"] and sign in equipment.get("access_sides", (1, -1)),
            "Unapproved access end",
        )
        edge = x + sign * width / 2
        check = sh.box(edge, y - depth / 2, edge + sign * h, y + depth / 2)
        require(local.symmetric_difference(check).area < 1e-6, "Access on wrong end")
        shapes.append(poly)
    p = shapes[0]
    require(
        room.covers(p)
        and p.symmetric_difference(shapes[1]).area < 1e-6
        and abs(block["volume_m3"] - depth * h * height) < 1e-7
        and p.symmetric_difference(sh.from_wkt(record["wkt"])).area < 1e-6,
        "Maintenance volume",
    )
    idx = [i for i, q in enumerate(zones) if p.symmetric_difference(q).area < 1e-6]
    require(len(idx) == 1, "Maintenance area missing or moved on DWG")
    zones.pop(idx[0])
    return p


def check_dimensions(cad, drawing, level, source, elements):
    """Recover each face-to-face span or duct length from independent native ports."""
    allowed = {}
    ends = {}
    for network in source["circuits"].values():
        unit = network["unit"]
        if source["nodes"][unit]["floor"] != level:
            continue
        for mark, row in network["ducts"].items():
            allowed[mark] = elements[mark]["axis_m"]
            if unit not in (row["a"], row["b"]):
                continue
            other = row["b"] if unit == row["a"] else row["a"]
            if source["nodes"][other]["kind"] == "terminal":
                (conn,) = elements[other]["connectors"]
                ends.setdefault(unit, {})[network["system"]] = conn["origin_m"]
    for unit, sides in ends.items():
        if sides.keys() == {"S", "E"}:
            allowed["span/" + unit] = [sides["S"], sides["E"]]
    claimed = {
        **drawing["dimensioned_ducts_mm"],
        **{"span/" + k: v for k, v in drawing.get("terminal_spans_mm", {}).items()},
    }
    seen = set()
    require(cad.units == 4 and claimed, "No full-scale room dimensions")
    for d in cad.modelspace().query("DIMENSION"):
        require(
            d.dimtype in (0, 1)
            and d.dxf.text in ("<>", "", None)
            and d.override().get("dimlfac", 1) == 1,
            "Dimension override",
        )
        points = [p.vec2 for p in (d.dxf.defpoint2, d.dxf.defpoint3)]
        hits = []
        for mark, axis in allowed.items():
            a, b = axis
            xy = [(1000 * x, 1000 * y) for x, y, z in axis]
            if abs(a[2] - b[2]) < 1e-6 and any(
                max(math.dist(x, y) for x, y in zip(order, points)) <= 0.01
                for order in [xy, xy[::-1]]
            ):
                hits.append(mark)
        require(
            len(hits) == 1 and hits[0] not in seen and hits[0] in claimed,
            "Unknown or repeated room dimension",
        )
        mark = hits[0]
        mm = 1000 * math.dist(*allowed[mark])
        require(
            abs(mm - claimed[mark]) <= 0.01 and abs(d.get_measurement() - mm) <= 0.01,
            "Dimension value " + mark,
        )
        seen.add(mark)
    require(seen == claimed.keys(), "Missing room dimensions")


def verify(
    folder,
    capture,
    issue,
    source,
    native,
    losses,
    fields,
    *,
    model=None,
    outlet_rows=None,
    maps=None,
):
    file = folder / "layout.json"
    spec = read(file)
    plan = read(folder / "plan.json")
    survey = plan["room_layout"]
    vent = spec.get("ventilation", {}).get("rooms", [])
    count_units = len(spec["rooms"]) + 2 * len(vent)
    require(
        ("ventilation" in spec) == bool(vent)
        and len(vent) == len(set(vent))
        and set(vent) <= spec["rooms"].keys(),
        "Ventilation scope",
    )
    require(
        sha(file) == issue["layout_sha256"] == survey["brief_sha256"]
        and sha(folder / "plan.json") == issue["plan_sha256"]
        and survey["brief"] == spec
        and spec["schema"] == "bsa.routed-layout/1"
        and spec["service"]
        == issue["layout_service"]
        == ("local_with_balanced_ventilation" if vent else "local_recirculation_only")
        and all(
            source[k] == spec[k]
            for k in ["rooms", "source", "ifc_sha256", "clearance", "limits"]
        )
        and spec["rooms"].keys()
        == spec["loads"].keys()
        == survey["issued"].keys()
        == survey["rooms"].keys(),
        "Layout basis or scope",
    )
    require(
        "report" in issue
        and issue["report"]["annual_simulation"] == ("simulation" in spec),
        "Study report scope",
    )
    records = {x["mark"]: x for x in native["access_zones"]}
    require(
        len(records) == len(native["access_zones"]) == count_units,
        "Access inventory",
    )
    elements = {v["mark"]: v for v in native["elements"]}
    zones = {}
    for i, level in enumerate(plan["storeys"], 1):
        cad = ezdxf.readfile(capture / f"sheet-{i:02}/source-export.dxf")
        check_dimensions(
            cad, issue["drawings"][f"M-{100 + i}"], level, source, elements
        )
        zones[level] = []
        for line in cad.modelspace().query('*[layer=="H-ACCESS"]'):
            require(
                line.dxftype() == "LWPOLYLINE" and line.closed and not line.has_arc,
                "Access hatch boundary",
            )
            zones[level].append(
                sh.Polygon([(x / 1000, y / 1000) for x, y in line.get_points("xy")])
            )

    def printed(row):
        require(
            sum(fields[i : i + len(row)] == row for i in range(len(fields))) == 1,
            "Missing room result " + row[0],
        )

    results = {}
    footprints = {}
    devices = source["nodes"]
    if "thermal" in spec:
        import check_room_thermal

        require(model and sha(model) == spec["ifc_sha256"], "Missing thermal reference")
        shell = check_room_thermal.Shell(model)
    units = {r["unit"] for r in survey["issued"].values()}
    plant = spec.get("plant", {})
    expected_services = {survey["issued"][k]["unit"] for k in plant}
    if "intake_drain" in spec.get("ventilation", {}):
        expected_services.update(
            survey["issued"][k]["ventilation"]["intake"]["unit"] for k in vent
        )
    require(
        set(source.get("services", {})) == expected_services,
        "Unexpected plant attachments",
    )
    for key, chosen in survey["issued"].items():
        require(("ventilation" in chosen) == (key in vent), "Wrong outdoor room " + key)
        if key in vent:
            units.update(
                chosen["ventilation"][k]["unit"] for k in ("intake", "extract")
            )
    bays, hoods = {}, {}
    require(
        {k for k, n in devices.items() if n["kind"] == "AHU"} == units
        and len(units) == count_units
        and len(source["circuits"]) == 2 * count_units,
        "Room equipment mapping",
    )
    controlled = "fan_control" in spec
    require(
        ("fans" in source) == controlled
        and (not controlled or len(source["fans"]) == count_units),
        "Room fan inventory",
    )
    for key, choice in survey["issued"].items():
        unit = choice["unit"]
        number = plan["room_numbers"][key]
        # The plotted IFC number can differ from the stable native room key.
        (room,) = [
            r
            for r in native["enclosures"]
            if r["kind"] == "Room" and r["number"] == key
        ]
        (loop,) = room["loops"]
        p = sh.Polygon([v[:2] for edge in loop for v in edge[:-1]])
        task = spec["loads"][key]
        load = task["fixed_sensible_w"] + p.area * task["sensible_w_m2"]
        row = survey["rooms"][key]
        (equipment,) = [
            u for u in spec["units"] if u["selection"] == devices[unit]["selection"]
        ]
        require(
            choice["selection"] == equipment["selection"]
            and choice["sensible_w"] == equipment["sensible_w"],
            "Selected equipment " + key,
        )
        extra = {}
        require(("fan" in choice) == controlled, "Room fan assignment " + key)
        if controlled:
            fan = choice["fan"]
            tag = fan["mark"]
            circuits = sorted(
                k for k, r in source["circuits"].items() if r["unit"] == unit
            )
            require(
                len(circuits) == 2
                and source["fans"].get(tag)
                == dict(
                    spec["fan_control"],
                    circuits=circuits,
                    options=equipment["fan_options"],
                )
                and issue["fan_selections"][tag] == fan["selected"],
                "Room fan basis " + key,
            )
            clean = math.fsum(max(losses[k].values()) for k in circuits)
            loaded = clean + spec["fan_control"]["added_filter_pa"]
            fraction = issue["filter_response"][tag]["minimum_fraction"]
            limit = spec["fan_control"]["minimum_retained_fraction"]
            watts = (
                loaded
                * choice["scheduled_m3h"]
                / 3600
                / equipment["fan_options"][fan["selected"]]["efficiency"]
            )
            require(
                fraction is not None
                and fraction >= limit - 1e-9
                and fan["minimum_retained_fraction"] == limit
                and abs(fan["retained_fraction"] - fraction) < 1e-7
                and abs(fan["loaded_w"] - watts) < 1e-4
                and abs(fan["loaded_pa"] - loaded) < 1e-4
                and abs(fan["clean_pa"] - clean) < 1e-4,
                "Room operating point " + key,
            )
            extra["fan"] = fan
        if "thermal" in spec:
            thermal = check_room_thermal.verify(
                shell,
                spec,
                key,
                room,
                p,
                row["thermal"],
                plan["room_cells"][key]["cut_m"],
                unit,
                equipment,
                printed,
            )
            load = thermal["design"]["sensible_w"]
            extra["thermal"] = thermal
        minimum = max(
            task["min_m3h"],
            3600 * load / (spec["cp_j_kgk"] * spec["delta_k"] * spec["limits"]["rho"]),
        )
        size = load * (1 + spec["reserve_fraction"])
        require(
            equipment["size"] == devices[unit]["size"]
            and equipment["sensible_w"] >= size - 1e-4
            and all(
                abs(row[k] - v) < 1e-4
                for k, v in (
                    ("area_m2", p.area),
                    ("load_w", load),
                    ("required_w", size),
                    ("required_m3h", minimum),
                )
            ),
            "Room duty " + key,
        )
        rec = records.pop(choice["access"]["mark"])
        require(
            rec["id"] == issue["native_review"]["access_zones"][key]["id"],
            "Native bay identity",
        )
        bay = check_bay(
            rec,
            elements[unit],
            equipment,
            devices[unit],
            p,
            choice["access"],
            zones[devices[unit]["floor"]],
        )
        bays[unit] = bay
        totals = {}
        terminals = {}
        supply = []
        length = 0.0
        joints = set()
        press = []
        for k, network in source["circuits"].items():
            if network["unit"] != unit:
                continue
            code = network["system"]
            require(
                all(
                    equipment[f] == network[f]
                    for f in ("fixed_pa", "reserve_pa", "available_pa")
                ),
                "Unit pressure basis",
            )
            press.append(max(losses[k].values()))
            points = terminals[code] = []
            volumes = []
            for duct, r in network["ducts"].items():
                part = elements[duct]
                require(
                    abs(r["k"] - spec["run_k"]) < 1e-8
                    and part["length_m"] >= spec["min_run_m"] - 1e-6,
                    "Run constraint " + duct,
                )
                length += part["length_m"]
                axis = sh.LineString([q[:2] for q in part["axis_m"]])
                strip = axis.buffer(part["diameter_mm"] / 2000, cap_style="flat")
                require(
                    p.buffer(1e-6).covers(strip)
                    and bay.distance(strip) >= spec["clearance"]["clearance_m"] - 1e-6,
                    "Run in maintenance zone " + duct,
                )
                for tag in (r["a"], r["b"]):
                    n = devices[tag]
                    if tag == unit:
                        continue
                    require(
                        n["kind"] in ("joint", "terminal")
                        and n["size"] == spec[n["kind"]]["size"],
                        "Cabinet size " + tag,
                    )
                    device = elements[tag]
                    pts = device["service_body"]["vertices_m"]
                    envelope = sh.MultiPoint([v[:2] for v in pts]).convex_hull
                    require(
                        p.buffer(1e-6).covers(envelope)
                        and bay.distance(envelope)
                        >= spec["clearance"]["clearance_m"] - 1e-6,
                        "Family in maintenance zone " + tag,
                    )
                    if n["kind"] == "joint":
                        joints.add(tag)
                        continue
                    (port,) = device["connectors"]
                    vol = port["flow_m3h"]
                    bounds = spec["terminal"]
                    rated = code == "S" and "supply_outlets" in spec
                    if rated:
                        supply.append(tag)
                    require(
                        n["room"] == key
                        and (
                            rated
                            or n["loss_pa"] == bounds["loss_pa"]
                            and n["selection"] == bounds["selection"]
                            and "loss_curve" not in n
                        )
                        and bounds["min_m3h"] - 1e-6 <= vol <= bounds["max_m3h"] + 1e-6,
                        "Terminal duty " + tag,
                    )
                    volumes.append(vol)
                    points.append(device["origin_m"][:2])
            totals[code] = sum(volumes)
        count = len(terminals["S"])
        q = totals["S"]
        radius = farthest(p, terminals["S"])
        require(
            ("outlets" in choice) == ("supply_outlets" in spec), "Outlet schedule scope"
        )
        if "supply_outlets" in spec:
            import check_room_outlets

            extra["outlets"] = check_room_outlets.verify(
                spec,
                choice,
                supply,
                regions(p, terminals["S"]),
                elements,
                devices,
                plan,
                outlet_rows,
                printed,
            )
            if "plan_limits" in spec["supply_outlets"]:
                import check_outlet_plan

                footprints[key] = check_outlet_plan.check(
                    spec["supply_outlets"]["plan_limits"],
                    key,
                    p,
                    regions,
                    choice["outlets"],
                    elements,
                    printed,
                    number,
                )
                extra["coverage"] = footprints[key]["row"]
        gap = min(math.dist(a, b) for a in terminals["S"] for b in terminals["E"])
        require(
            len(terminals["E"]) == count
            and abs(q - totals["E"]) < 0.001
            and minimum - 1e-4 <= q <= equipment["max_m3h"] + 1e-6
            and radius <= spec["max_plan_distance_m"] + 1e-5
            and gap >= spec["min_separation_m"] - 1e-5,
            "Coverage or air balance " + key,
        )
        facts = dict(
            scheduled_m3h=q,
            max_plan_distance_m=radius,
            separation_m=gap,
            pairs=count,
            straight_m=length,
            joints=len(joints),
            worst_pa=max(press),
        )
        require(
            all(abs(choice[k] - v) < 0.0001 for k, v in facts.items()),
            "Layout quantities " + key,
        )
        printed(
            [
                number,
                unit,
                f"{p.area:.2f}",
                f"{load:.1f}",
                f"{size:.1f}",
                f"{equipment['sensible_w']:.1f}",
                str(count),
                f"{minimum:.1f}",
                f"{q:.1f}",
            ]
        )
        printed(
            [
                number,
                unit,
                str(len(row["options"])),
                f"{length:.3f}",
                str(len(joints)),
                f"{max(press):.2f}",
                f"{radius:.3f}",
                f"{gap:.3f}",
                f"{equipment['access_m']:.3f}",
            ]
        )
        if key in vent:
            import check_room_outdoor

            exposed = {
                f["mark"]: f["wall"]
                for f in row["thermal"]["envelope"]["faces"]
                if f["role"] == "exposed" and f["opposite"] == "EXTERNAL"
            }
            profile = dict(
                outline=p, height=plan["levels"][plan["nodes"][unit]["floor"]]["h"]
            )
            extra["ventilation"] = check_room_outdoor.inspect(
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
                unit,
                thermal,
                terminals,
                exposed,
                bays,
                hoods,
            )
            import check_room_plant

            checked = check_room_plant.verify_intake(
                spec,
                key,
                room,
                p,
                row["thermal"]["envelope"]["faces"],
                extra["ventilation"],
                source,
                plan,
                elements,
                printed,
            )
            if checked is not None:
                extra["intake_dx"] = checked
        if key in vent and "intake_drain" in spec["ventilation"]:
            import check_routed_condensate

            extra["intake_drain"] = check_routed_condensate.tap(
                spec, key, source, plan, elements
            )
        require(("plant" in choice) == (key in plant), "Plant registration " + key)
        if key in plant:
            import check_room_plant

            extra["plant"] = check_room_plant.verify(
                spec,
                key,
                room,
                p,
                row["thermal"]["envelope"]["faces"],
                thermal,
                choice,
                source,
                plan,
                elements,
                printed,
            )
        results[key] = dict(
            unit=unit, load_w=load, access_m=equipment["access_m"], **facts, **extra
        )
    require(not records and not any(zones.values()), "Extra access areas")
    if footprints or maps:
        import check_outlet_plan

        require(maps, "No independent coverage map")
        check_outlet_plan.verify(maps, footprints, elements)
        maps.clear()
    if "supply_outlets" in spec:
        screens = {
            tag: r for z in survey["issued"].values() for tag, r in z["outlets"].items()
        }
        states = [v for r in screens.values() for v in r["states"].values()]
        detail = {}
        if footprints:
            groups = [list(c["outlets"].values()) for c in survey["issued"].values()]
            detail = dict(
                minimum_wall_m=min(r["wall_m"] for r in screens.values()),
                minimum_room_coverage=min(
                    math.fsum(r["states"][phase]["covered_m2"] for r in group)
                    / math.fsum(r["assigned_m2"] for r in group)
                    for group in groups
                    for phase in ("clean", "unchanged_speed", "reset")
                ),
            )
        require(
            issue["outlet_screen"]
            == dict(
                status="isothermal_screen_only",
                scope="local_supply",
                field_verified=False,
                devices=len(screens),
                assumed=sorted(
                    t for t, v in screens.items() if v["basis"] == "assumption"
                ),
                minimum_reach_fraction=min(r["reach_fraction"] for r in states),
                max_nc_bound=max(v["nc_bound"] for v in states),
                nearest_edge_m=min(r["near_m"] for r in screens.values()),
                maximum_overrun_m=max(v["overrun_m"] for v in states),
                **detail,
            ),
            "Outlet evidence rollup",
        )
    elif "outlet_screen" in issue:
        require(
            issue["outlet_screen"]
            == dict(scope="local_supply", status="no_ratings", field_verified=False),
            "Unrated outlets",
        )
    if vent:
        import check_room_outdoor

        check_room_outdoor.clear(spec, source, elements, bays, hoods)
    return results
