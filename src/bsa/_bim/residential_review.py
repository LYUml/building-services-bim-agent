"""Read-only checks over post-close native observations. Nothing is repaired during grading."""

from collections import Counter, defaultdict
from itertools import permutations
import math

from .port_paths.index import PortRoutes
from .residential_duty import change


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_pair(left, a, right, b):
    """A Revit tap uses a curve station opposite a branch port on the duct skin."""
    p, q = a["xyz_mm"], b["xyz_mm"]
    if left.endswith("-T") or right.endswith("-T"):
        if right in ("SA-M1", "SA-M3"):
            return check_pair(right, b, left, a)
        if left in ("SA-M1", "SA-M3"):
            skin = [p[i] - a["size_mm"][0] / 2 * b["axis"][i] for i in range(3)]
            require(
                abs(abs(b["axis"][0]) - 1) < 0.001 and math.dist(skin, q) < 0.1,
                "Tap does not contact the duct side: " + right,
            )
            return
    require(
        math.dist(p, q) < 0.1
        and math.dist(a["axis"], [-x for x in b["axis"]]) < 0.002
        and math.dist(sorted(a["size_mm"]), sorted(b["size_mm"])) < 0.1,
        "Connector contact or section mismatch: " + left + " to " + right,
    )


def trace(members):
    ports = {}
    graph = defaultdict(set)
    for tag, row in members.items():
        keys = []
        for p in row["ports"]:
            key = (row["id"], p["id"])
            require(key not in ports, "Duplicate connector")
            ports[key] = (tag, p)
            keys.append(key)
        if row["category"] in ("OST_DuctCurves", "OST_DuctFitting"):
            for a, b in permutations(keys, 2):
                graph[a].add(b)
    for key, (tag, p) in ports.items():
        require(len(p["peers"]) == 1, "Open or ambiguous physical port: " + tag)
        other = tuple(p["peers"][0])
        require(
            other in ports
            and other[0] != key[0]
            and ports[other][1]["peers"] == [list(key)],
            "Non-reciprocal physical port: " + tag,
        )
        check_pair(tag, p, *ports[other])
        graph[key].add(other)
    equipment = members["AH-01"]
    require(
        len(equipment["ports"]) == 2, "One supply and one return interface required"
    )
    found, visited = {}, set()
    for p in equipment["ports"]:
        root = (equipment["id"], p["id"])
        paths = PortRoutes(graph, root)
        require(not visited.intersection(paths), "Supply and return short circuit")
        visited.update(paths)
        for node in paths:
            name = ports[node][0]
            if members[name]["category"] != "OST_DuctTerminal":
                continue
            require(
                p["direction"] == ("In" if name == "RA-01" else "Out"),
                "Wrong unit interface: " + name,
            )
            found[name] = [list(item) for item in paths[node]]
    require(visited == set(ports), "Detached duct or terminal")
    return found


def pressure(readback, duties, limit):
    systems = readback["systems"]
    require(len(systems) == 2, "Expected two air systems")
    result = {}
    for system in systems:
        require(
            system["well_connected"] and not system["multiple_networks"],
            "Disconnected system",
        )
        side = "supply" if "Supply Air" in system["name"] else "return"
        sections = system["sections"]
        total = sum(duties)
        expected = [total] * 2 if side == "return" else list(duties) + [total]
        if side == "supply":
            for q in duties:
                total -= q
                expected.append(total)
        require(
            len(expected) == len(sections)
            and all(
                abs(a - b) < 0.01
                for a, b in zip(
                    sorted(expected), sorted(s["flow_l_s"] for s in sections)
                )
            ),
            "Section duties differ from downstream demand: " + side,
        )
        peak = system["critical_pa"]
        check = sum(
            s["total_loss_pa"]
            for s in sections
            if s["number"] in system["critical_numbers"]
        )
        require(peak > 0 and abs(peak - check) < 0.01, "Critical section loss mismatch")
        result[side] = peak
    require(
        len(result) == 2 and sum(result.values()) <= limit,
        "Native critical loss or system assignment failed",
    )
    return result


def check_allocation(members, terms):
    differences = []
    for tag, t in sorted(terms.items()):
        value = members[tag].get("flow_l_s")
        if value is None or not math.isfinite(value) or abs(value - t["l_s"]) >= 0.01:
            differences.append(f"{tag} expected {t['l_s']:g}, observed {value} L/s")
    require(not differences, "Duty mismatch: " + " | ".join(differences))


def verify(data, plan, order, unit, edited):
    members = {row["mark"]: row for row in data["elements"]}
    require(
        len(members) == len(data["elements"]) and all(members),
        "Missing or duplicate mark",
    )
    paths = trace(members)
    expected = change(plan["outlets"], order["revision"]) if edited else plan["outlets"]
    total = sum(t["l_s"] for t in expected)
    main = sum(t["l_s"] for t in expected if t["xy"][1] < plan["jog_y"])
    readings = {
        "AH-01": total,
        "SA-UP": total,
        "SA-M1": total,
        "SA-M2": main,
        "SA-M3": main,
        "RA-D1": total,
        "RA-D2": total,
    }
    terms = {p["tag"]: p for p in expected}
    terms["RA-01"] = dict(l_s=total, xy=[plan["unit_xy"][0], plan["return_y"]])
    require(set(paths) == set(terms), "Unexpected or unconnected outlets")
    check_allocation(members, terms)
    views = data["view_data"]
    require(
        views["title"] == "M-101"
        and set(views["views"]) == {"L1 air distribution", "Supply section"}
        and all(e["id"] in views["visible"] for e in members.values()),
        "Missing view or invisible service",
    )
    schedules = [r for r in views["schedule"] if r and r[0] and r[0] != "Mark"]
    notes = {r["text"].split()[0]: r for r in views["notes"]}
    require(
        len(schedules) == len(terms) == len(views["notes"])
        and set(notes) == set(terms),
        "Note or schedule count",
    )
    cells = {r[0]: r for r in schedules}
    require(set(cells) == set(terms), "Missing or duplicate terminal schedule entry")
    targets = order["targets"]
    for tag, t in terms.items():
        member = members[tag]
        flow = t["l_s"]
        ret = tag == "RA-01"
        z = unit["ports"]["ReturnAir"]["offset"][2] if ret else targets["terminal_z_mm"]
        require(
            math.dist([*t["xy"], z], member["xyz_mm"]) < 0.1,
            "Location mismatch: " + tag,
        )
        require(math.dist(notes[tag]["xy"], t["xy"]) < 0.1, "Leader mismatch: " + tag)
        neck = order["outlet"]["return_neck_mm" if ret else "neck_mm"]
        face = order["outlet"]["return_face_mm" if ret else "face_mm"]
        require(
            math.dist([neck] * 2, member["ports"][0]["size_mm"]) < 0.1,
            "Neck mismatch: " + tag,
        )
        require(
            notes[tag]["text"].split() == [tag, f"{flow:g}", "L/s", str(neck), "sq"]
            and cells[tag] == [tag, f"BSA {face} x {face}", f"{flow:.1f} L/s"],
            "Stale note or schedule: " + tag,
        )
        if not ret:
            for suffix in ("-B", "-D"):
                readings[tag + suffix] = flow
                require(
                    all(
                        math.dist(p["size_mm"], [neck] * 2) < 0.1
                        for p in members[tag + suffix]["ports"]
                    ),
                    "Branch size mismatch: " + tag,
                )
            route = [p[0] for p in paths[tag]]
            require(
                all(
                    members[tag + suffix]["id"] in route
                    for suffix in ("-T", "-B", "-E", "-D")
                ),
                "Unexpected branch topology: " + tag,
            )
    for key, demand in readings.items():
        require(abs(members[key]["flow_l_s"] - demand) < 0.01, "Duty mismatch: " + key)
    for p in members["AH-01"]["ports"]:
        require(abs(p["flow_l_s"] - total) < 0.01, "Air handler duty mismatch")
    require(
        math.dist(members["AH-01"]["xyz_mm"], [*plan["unit_xy"], 0]) < 0.1,
        "Equipment location mismatch",
    )
    for key in ("SA-M1", "SA-M2", "SA-M3"):
        require(
            all(
                abs(p["xyz_mm"][2] - targets["main_z_mm"]) < 0.1
                and math.dist(p["size_mm"], unit["ports"]["SupplyAir"]["size"]) < 0.1
                for p in members[key]["ports"]
            ),
            "Main elevation or size mismatch: " + key,
        )
    tag = order["revision"]["tag"]
    x, y = terms[tag]["xy"]
    span = abs(x - (plan["unit_xy"][0] if y > plan["jog_y"] else plan["south_x"]))
    (dim,) = views["dimensions"]
    require(abs(dim["mm"] - span) < 0.1, "Stale or unassociated dimension")
    pressures = pressure(
        data["pressure"],
        [t["l_s"] for t in sorted(expected, key=lambda t: -t["xy"][1])],
        unit["esp_pa"],
    )
    conflicts = data["coordination"]["conflicts"]
    require(not conflicts, "Linked solid conflicts: " + str(conflicts[:6]))
    require(not data["warnings"], "Review Revit warnings: " + str(data["warnings"][:2]))
    return dict(
        components=len(members),
        paths=paths,
        flow_l_s=total,
        device=tag,
        device_l_s=terms[tag]["l_s"],
        xyz_mm=members[tag]["xyz_mm"],
        dimension_mm=dim["mm"],
        branch_mm=members[tag + "-B"]["native_length_mm"],
        straight_duct_m=sum(r.get("native_length_mm", 0) for r in members.values())
        / 1000,
        native_pressure_pa=pressures,
        coordination=data["coordination"],
        editable_rows=schedules,
    )


def continuity(base, changed, reports):
    def ids(data):
        v = data["view_data"]
        return (
            sorted((e["mark"], e["uid"]) for e in data["elements"]),
            sorted((n["text"].split()[0], n["uid"]) for n in v["notes"]),
            v["dimensions"][0]["uid"],
            v["schedule_uid"],
            v["plan"],
            v["sheet"],
        )

    require(
        ids(base) == ids(changed), "Model members, notes or schedules were replaced"
    )
    first, last = reports
    require(
        abs(
            last["dimension_mm"]
            - first["dimension_mm"]
            - last["branch_mm"]
            + first["branch_mm"]
        )
        < 0.1,
        "Moved outlet did not resize its branch",
    )
