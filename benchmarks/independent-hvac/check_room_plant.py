"""Read the chosen room service faces and exterior endpoints without design imports."""

import math
import shapely as sh
from shapely.affinity import rotate

from parity import require


def verify_intake(
    spec, key, room, outline, exposure, duty, source, plan, items, printed
):
    """Read fresh-air design loads, allowed coils and reopened plant independently."""
    cfg = spec["ventilation"]
    row = duty["intake"]
    tag = row["unit"]
    data = cfg.get("intake_dx", {}).get(key)
    require(("plant" in row) == (data is not None), "Intake pair registration " + key)
    if data is None:
        printed(
            [
                room["number"],
                tag,
                "Missing",
                row.get("drain", {}).get("target", "Missing"),
                row["wall"],
                *[
                    f"{duty['required'][k]:.1f} / Check"
                    for k in ("cooling_w", "heating_w")
                ],
            ]
        )
        return None
    options = [
        cfg["intake"],
        *spec.get("simulation", {}).get("intake_coils", {}).get("options", []),
    ]
    peak = {
        field: max(c[field] for c in options) for field in ("cooling_w", "heating_w")
    }
    require(
        data["net_at_runs"] is True
        and data["compatible"] == cfg["intake"]["selection"]
        and all(data[k] >= v for k, v in peak.items())
        and type(data["service_side"]) is int
        and data["service_side"] in (-1, 1)
        and row["access"]["side"] == data["service_side"]
        and row["plant"]["wall"] == row["wall"]
        and "total_m" in row["plant"],
        "Intake operating range or access " + tag,
    )
    line = cfg["intake_drain"]
    outlet = dict(line["C"], offset_m=row["drain"]["offset_m"])
    require(
        outlet["offset_m"] in outlet.pop("offsets_m"), "Unapproved drainage position"
    )
    # The same three pipe axes, outdoor cabinet and air break are required
    # on both the ventilation machine and a room recirculation unit.
    group = dict(data, compatible=[data["compatible"]], drain=dict(line, C=outlet))
    basis = dict(plant={key: group}, units=[dict(cfg["intake"], **peak)])
    return verify(
        basis, key, room, outline, exposure, duty, row, source, plan, items, printed
    )


def verify(
    spec, key, room, outline, exposure, thermal, choice, source, plan, items, printed
):
    from check_room_thermal import close

    group = spec["plant"][key]
    record = choice["plant"]
    tag = choice["unit"]
    if "reselection" in group:
        from check_routed_capacity import match

        product = source["services"][tag]["dx"]["selection"]
        original = group["dx"]["selection"]
        ref = plan["room_layout"]["rooms"][key]["plant_choice"]
        require(ref.get("upgrade", original) == product, "Outdoor choice " + tag)
        group = match(group, product)
    node = source["nodes"][tag]
    require(
        record["unit"] == tag
        and node["selection"] in group["compatible"]
        and record["ratings"] == {k: group[k] for k in ("cooling_w", "heating_w")}
        and all(
            thermal["required"][k] <= group[k] + 1e-5
            for k in ("cooling_w", "heating_w")
        ),
        "Outdoor unit limits " + tag,
    )
    last = key
    transit = {}
    if "via" in record:
        route = record["via"]
        require(route and "transit" in group, "Unpermitted service passage")
        right = group["transit"]
        transit = dict(via=route, source=right["source"])
        used = {key}
        for step in route:
            room_key = step["room"]
            require(
                room_key in right["rooms"] and room_key not in used,
                "Unexpected transit room",
            )
            used.add(room_key)
            faces = plan["room_layout"]["rooms"][room_key]["thermal"]["envelope"][
                "faces"
            ]
            require(
                all(
                    any(
                        face["role"] == "partition"
                        and face["opposite"] == "INTERNAL"
                        and face["wall"] == step["wall_guid"]
                        for face in sides
                    )
                    for sides in (exposure, faces)
                ),
                "Non-partition on plant route",
            )
            exposure = faces
            last = room_key
    matches = [
        entry
        for entry in exposure
        if entry["role"] == "exposed"
        and entry["opposite"] == "EXTERNAL"
        and entry["mark"] == record["wall"]
    ]
    require(len(matches) == 1, "Unsupported plant crossing " + tag)
    x, y, z = items[tag]["origin_m"]
    theta = node["angle"]
    cosine, sine = math.cos(theta), math.sin(theta)
    products = [v for v in spec["units"] if v["selection"] == node["selection"]]
    require(
        len(products) == 1 and outline.contains(sh.Point(x, y)), "Indoor unit " + tag
    )
    groups = source["services"][tag]
    require(groups.keys() == {"dx", "drain"}, "Room service categories")
    if "total_m" in record:
        length = sum(
            math.dist(*items[groups[kind][code]["mark"]]["axis_m"])
            for kind, code in (("dx", "L"), ("dx", "G"), ("drain", "C"))
        )
        require(close(record["total_m"], length), "Reopened pipe total " + tag)
    common = None
    fields = []
    for kind in ("dx", "drain"):
        g = groups[kind]
        target = g["target"]
        fields.append(target)
        keys = ("C",) if kind == "drain" else ("L", "G")
        remove = {"target", "passage", *keys}
        if kind == "drain":
            require(
                close(g["cooling_kw_th"] * 1000, products[0]["cooling_w"]),
                "Drain thermal duty " + tag,
            )
            remove.add("cooling_kw_th")
        require(
            record["targets"][kind] == target
            and g["passage"] == dict(room=key, wall_guid=matches[0]["wall"], **transit)
            and {k: v for k, v in g.items() if k not in remove}
            == {k: v for k, v in group[kind].items() if k not in keys},
            "Pipe design basis " + target,
        )
        ends = []
        lengths = []
        for code in keys:
            request = group[kind][code]
            line = g[code]
            mark = line["mark"]
            a, b = items[mark]["axis_m"]
            dx, dy = b[0] - a[0], b[1] - a[1]
            run = math.hypot(dx, dy)
            require(
                run > 0
                and any(close(run, v) for v in g["runs_m"])
                and (
                    kind == "drain"
                    or g["minimum_m"] - 1e-6 <= run <= g["maximum_m"] + 1e-6
                )
                and close(a[2] - b[2], g.get("grade", 0) * run)
                and (not lengths or close(run, lengths[0])),
                "Unapproved reopened length or fall " + mark,
            )
            lengths.append(run)
            uv = [(dx * cosine + dy * sine) / run, (dy * cosine - dx * sine) / run]
            face = tuple(round(r) for r in uv)
            if common is None:
                common = face
            require(
                sum(abs(r) for r in face) == 1
                and math.dist(face, uv) < 1e-6
                and face == common,
                "Inconsistent pipe normal " + mark,
            )
            axis = 0 if face[0] else 1
            offset = [
                (a[0] - x) * cosine + (a[1] - y) * sine,
                (a[1] - y) * cosine - (a[0] - x) * sine,
            ]
            require(
                close(offset[axis], face[axis] * node["size"][axis] / 2)
                and close(offset[1 - axis], request["offset_m"])
                and close(a[2] - z, request.get("height_offset_m", 0))
                and all(
                    line[k] == request[k]
                    for k in ("nominal_mm", "bore_mm", "od_mm", "insulation_mm")
                ),
                "Wrong connection location or size " + mark,
            )
            ends.append(b)
            if transit:
                from hashlib import sha256

                basis = sha256(right["source"].encode("utf-8")).hexdigest()[:12]
                start = key
                order = [(step["wall_guid"], step["room"]) for step in route]
                for guid, following in [*order, (matches[0]["wall"], None)]:
                    cuts = [
                        cut
                        for level in plan["levels"]
                        for cut in level["air_openings"]
                        if cut.get("pipe") == code
                        and cut["duct"] == mark
                        and cut["guid"] == guid
                    ]
                    require(
                        len(cuts) == 1
                        and cuts[0]["room"] == start
                        and cuts[0].get("next_room") == following,
                        "Passage report " + mark,
                    )
                    cut = cuts[0]
                    station = math.dist(cut["centre_m"][:2], a[:2])
                    height = round(a[2] + (b[2] - a[2]) * station / run, 9)
                    printed(
                        [
                            tag,
                            mark,
                            plan["room_numbers"][start],
                            cut["wall"],
                            plan["room_numbers"][following]
                            if following
                            else "Outdoors",
                            f"{1000 * cut['opening_m']:.1f}",
                            f"{height:+.4f}",
                            basis,
                        ]
                    )
                    start = following
            require(
                any(
                    c.get("pipe") == code
                    and c["wall"] == record["wall"]
                    and c["duct"] == mark
                    and c["room"] == last
                    for level in plan["levels"]
                    for c in level["air_openings"]
                ),
                "Missing pipe cut " + mark,
            )
        centre = [sum(v[i] for v in ends) / len(ends) for i in range(3)]
        centre[0] += dx / run * g["size"][axis] / 2
        centre[1] += dy / run * g["size"][axis] / 2
        unit = items[target]
        w, h, r = g["size"]
        p, q, t = centre
        expected = rotate(
            sh.box(p - w / 2, q - h / 2, p + w / 2, q + h / 2),
            theta,
            origin=(p, q),
            use_radians=True,
        )
        pts = unit["service_body"]["vertices_m"]
        actual = sh.MultiPoint([v[:2] for v in pts]).convex_hull
        if kind == "drain":
            # Include the actual inclined 48 mm connector face. Its centre
            # lies on the case. The leading edge overhangs by 24 sin(theta) mm.
            slope = math.atan(g["grade"])
            lip = 0.024 * math.sin(slope)
            corners = []
            for lateral in (-0.024, 0.024):
                point = (
                    b[0] - lip * dx / run + dy * lateral / run,
                    b[1] - lip * dy / run - dx * lateral / run,
                    b[2] - 0.024 * math.cos(slope),
                )
                require(
                    min(math.dist(point, v) for v in pts) < 1e-5,
                    "Inclined drain collar " + target,
                )
                corners.append(point[:2])
            expected = sh.union(expected, sh.MultiPoint(corners)).convex_hull
        require(
            math.dist(unit["origin_m"], centre) < 1e-5
            and not unit["pinned"]
            and expected.hausdorff_distance(actual) < 1e-5
            and outline.disjoint(actual.buffer(g["access_m"], join_style="mitre"))
            and close(max(v[2] for v in pts), t + r / 2)
            and close(min(v[2] for v in pts), t - r / 2),
            "Exterior equipment envelope " + target,
        )
    printed(
        [
            room["number"],
            tag,
            *fields,
            record["wall"],
            *[
                f"{thermal['required'][f]:.1f} / {group[f]:.1f}"
                for f in ("cooling_w", "heating_w")
            ],
        ]
    )
    return record
