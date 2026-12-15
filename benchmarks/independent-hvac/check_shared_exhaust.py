"""Read the KIT sanitary exhaust exercise independently of the author and solver."""

from collections import defaultdict
import math

import ezdxf
import ifcopenshell
import ifcopenshell.geom as geom
from ifcopenshell.util import element, shape
import numpy as np
import networkx as nx

from check_pressure import reference, physical
from check_program import require, read, sha


def sources(path, task):
    from check_shared_air import office_level, SOURCE

    require(sha(path) == SOURCE, "separate ventilation development IFC")
    model = ifcopenshell.open(path)
    level = office_level(model, task["ifc"]["scope"])
    settings = geom.settings()
    settings.set("use-world-coords", True)

    def bounds(el):
        form = geom.create_shape(settings, el)
        a, b = shape.get_bbox(shape.get_vertices(form.geometry))
        return list(zip(a, b, strict=True))

    require(not model.by_type("IfcFlowTerminal"), "recheck compartment fallback")
    spaces = [o for o in element.get_decomposition(level) if o.is_a("IfcSpace")]

    def doors(room):
        return {
            r.RelatedBuildingElement
            for r in room.BoundedBy
            if r.RelatedBuildingElement and r.RelatedBuildingElement.is_a("IfcDoor")
        }

    rooms = {}
    for target in spaces:
        if target.LongName.split()[0] != "WC":
            continue
        matches = [
            (room, door)
            for room in spaces
            if room.LongName.split()[0] == "Flur"
            for door in doors(room) & doors(target)
        ]
        require(len(matches) == 1, "IFC reciprocal door evidence")
        donor, door = matches[0]
        require(donor.GlobalId not in rooms, "independent corridor")
        for o, code in ((donor, "S"), (target, "X")):
            rows = [
                r.RelatedBuildingElement
                for r in o.BoundedBy
                if r.PhysicalOrVirtualBoundary == "PHYSICAL"
                and r.InternalOrExternalBoundary == "EXTERNAL"
                and r.RelatedBuildingElement
                and r.RelatedBuildingElement.is_a("IfcWall")
            ]
            require(len(rows) == 1, "single outside wall")
            rooms[o.GlobalId] = dict(
                code=code,
                name=o.Name,
                bounds=bounds(o),
                door=door.GlobalId,
                door_id="o" + str(door.id()),
                source=donor.GlobalId,
                from_room=donor.Name,
                wall=rows[0].GlobalId,
                wall_id="s" + str(rows[0].id()),
                wall_bounds=bounds(rows[0]),
            )
    require(len(rooms) == 4, "unexpected KIT transfer scope")
    return rooms


def duct_loss(air, part, q, mm, role):
    length = part["length_m"]
    diameter = part["diameter_mm"]
    require(
        abs(diameter - mm) < 0.001 and abs(part["flow_m3h"] - 3.6 * q) < 0.01,
        "separate fan duct duty",
    )
    ends = [a["origin_m"] for a in part["connectors"]]
    require(
        len(ends) == 2 and abs(math.dist(*ends) - length) < 0.0001,
        "separate duct length",
    )
    v, g, k = reference["loss"](dict(air, rho=1.2), part["flow_m3h"], mm)
    require(
        g <= air["max_pa_m"] and v <= air["velocity_ms"][role],
        "separate ventilation velocity and gradient",
    )
    return length * g + k


def screen(path, task, root, capture, text):
    """For this exercise the room volumes and door assignments follow the IFC directly."""
    air = task.get("shared_alternative", task)["shared_air"]
    request = air["separate_exhaust"]
    policy = request["policy"]
    cfg = request["system"]
    q = policy["per_compartment_lps"]
    require(
        q in (10, 20)
        and policy["per_fixture_lps"] == q
        and policy["transfer_ms"] == 1.5
        and policy["makeup_priority"] == ["Flur"]
        and policy["extract_labels"] == ["WC"]
        and not policy["protected_guids"],
        "KIT compartment conditions",
    )
    expected = sources(path, task)
    perf = read(root / "performance.json")
    service = perf["separate_exhaust"]
    station = read(root / "air-test.json")["separate_exhaust"]
    raw = read(root / "reopened.json")
    items = raw["items"]
    cuts = raw["survey"]["air_openings"]
    issue = read(root / "issue.json")
    parts = {e["mark"]: e for e in read(capture / "services.json")["elements"]}
    paths = {
        r["terminal"]["mark"]: r for r in read(capture / "physical-paths.json")["paths"]
    }
    require(
        len(station) == len(expected)
        and station.keys() == service["circuits"].keys()
        and not service["field_verified"]
        and not service["construction_approved"]
        and service["extract_lps"] == 2 * q,
        "ventilation count",
    )
    [record] = [
        row
        for row in read(capture / "reopen.json")["sheets"]
        if row["sha256"] == issue["sha256"]["M-301"]
    ]
    export = capture / record["export"]
    require(sha(export) == record["export_sha256"], "independent ventilation drawing")
    space = ezdxf.readfile(export).modelspace()
    dims = sorted(d.get_measurement() for d in space.query("DIMENSION"))
    notes = defaultdict(list)
    for t in space.query('TEXT[layer=="H-NOTE"]'):
        pt = t.dxf.insert
        notes[round(pt.y, 3)].append((pt.x, t.dxf.text))
    rows = [[s for _, s in sorted(cells)] for cells in notes.values()]
    lengths = []
    obligations = {}
    used = set()
    marks = set()
    powers = []
    reserved = []
    sound = {}
    for tag, details in station.items():
        guid = details["guid"]
        room = expected[guid]
        extract = room["code"] == "X"
        flow = "ExhaustAir" if extract else "SupplyAir"
        fan = "F" + tag
        hood = ("EA" if extract else "OA") + tag
        route = paths[tag]
        term = parts[tag]
        require(
            guid not in used
            and details["code"] == room["code"]
            and details["room"] == room["name"]
            and route["equipment"]["mark"] == fan
            and route["service"] == flow
            and abs(route["duty_m3h"] - q * 3.6) < 0.001
            and abs(term["displayed_flow"]["m3h"] - q * 3.6) < 0.001
            and all(
                lo < v < hi
                for (lo, hi), v in zip(room["bounds"], term["origin_m"], strict=True)
            ),
            "separate room and captured service " + tag,
        )
        used.add(guid)
        chain = [hood, "D" + hood, fan, "B" + tag, tag]
        graph = physical({k: items[k] for k in chain})
        if extract:
            chain.reverse()
        require(
            nx.shortest_path(graph, chain[0], chain[-1]) == chain
            and all(
                c["classification"] == flow
                for k in chain
                for c in parts[k]["connectors"]
            )
            and {details["uid"], details["fan_uid"], details["hood_uid"]}
            == {parts[k]["unique_id"] for k in [tag, fan, hood]},
            "no connection into the shared return " + tag,
        )
        marks.update(chain)
        line = parts["B" + tag]
        lengths.append(line["length_m"] * 1000)
        mm = round(line["diameter_mm"], 4)
        require(
            mm in cfg["duct_mm"]
            and f"{tag} D{mm:g} {q * 3.6:g} m3/h"
            in set(" ".join(s.split()) for s in raw["labels"]),
            "separate terminal label " + tag,
        )
        [product] = [r for r in cfg["fans"] if r["id"] == parts[fan]["comment"]]
        clean = (
            cfg["hood_pa"]
            + cfg["filter_pa"]
            + cfg["grille_pa"]
            + (cfg["transfer_pa"] if extract else 0)
        )
        clean += duct_loss(air, line, q, mm, "runout") + duct_loss(
            air, parts["D" + hood], q, mm, "weather"
        )
        xp, yp = zip(*product["curve"], strict=True)
        require(min(xp) <= q / 1000 <= max(xp), "no fan extrapolation")
        cap = float(np.interp(q / 1000, xp, yp))
        reserve = air["fan_reserve_pa"]
        extra = air["filter_loading"]["added_pa"]["E" if extract else "S"]
        loaded = clean + extra
        spare = cap - loaded - reserve
        watts = q / 1000 * clean / product["efficiency"]
        c = service["circuits"][tag]
        require(
            spare >= 0
            and abs(watts - c["duty"]["clean_w"]) < 0.001
            and abs(spare - c["duty"]["margin_pa"]) < 0.01
            and abs(details["required_pa"] - clean) < 0.01
            and abs(details["loaded_pa"] - loaded) < 0.01,
            "independent loaded pressure " + tag,
        )
        powers.append(watts)
        reserved.append(spare)
        sound[fan] = (
            parts[fan]["origin_m"],
            product["casing_lwa"],
            "Fan Casing",
            cfg["basis"],
        )
        sound[hood] = (
            parts[hood]["origin_m"],
            product["hood_lwa"],
            "Vent Hood",
            cfg["basis"],
        )
        require(
            f"{fan} {product['casing_lwa']:g} " in text
            and f"{hood} {product['hood_lwa']:g} " in text,
            "separate report source " + tag,
        )
        width, height, blocked, depth = cuts["B" + tag]
        half = mm * 0.0005 + air["opening_margin_m"]
        wall = room["wall_bounds"]
        axis = 0 if wall[0][1] - wall[0][0] < wall[1][1] - wall[1][0] else 1
        centre = list(line["connectors"][0]["origin_m"])
        centre[axis] = sum(wall[axis]) / 2
        lo, hi = sorted(port["origin_m"][axis] for port in line["connectors"])
        require(
            lo < wall[axis][0] < wall[axis][1] < hi
            and abs(depth - wall[axis][1] + wall[axis][0]) < 0.0001
            and abs(width - 2 * half) < 0.0001
            and abs(height - 2 * half) < 0.0001
            and abs(blocked) < 0.0001
            and centre[2] + half + air["opening_head_m"] <= wall[2][1] + 0.0001
            and room["wall"] == c["cut"]["guid"]
            and math.dist(centre, c["cut"]["centre_m"]) < 0.0001,
            "wall opening " + tag,
        )
        duty = [tag, room["name"], fan, product["id"], hood, f"{q * 3.6:g}", f"{mm:g}"]
        ends = [
            f"{cap:.2f}",
            f"{reserve:g}",
            room["wall_id"],
            f"{2000 * half:g}",
            *(f"{1000 * v:.1f}" for v in centre),
            str(round(1000 * depth)),
        ]
        require(
            sum(
                r[:7] == duty
                and r[9:] == ends
                and abs(float(r[7]) - clean) < 0.012
                and abs(float(r[8]) - loaded) < 0.012
                for r in rows
            )
            == 1,
            "outlet schedule " + tag,
        )
        obligations[guid] = dict(lps=q, mm=mm)
        if extract:
            pair = service["transfers"][guid]
            area = math.ceil(q * 10 / policy["transfer_ms"])
            require(
                pair["quantity_basis"] == "one_compartment"
                and pair["donor"] == room["source"]
                and pair["transfer"]["door"] == room["door"] == details["door"]
                and not pair["transfer"]["existing_free_area_credited"]
                and pair["transfer"]["approval_required"]
                and pair["transfer"]["required_free_cm2"] == area
                and pair["transfer_lps"] == q
                and [
                    "T" + tag[2:],
                    room["from_room"],
                    room["name"],
                    room["door_id"],
                    f"{q * 3.6:g}",
                    str(area),
                ]
                in rows,
                "proposed grille " + tag,
            )
            obligations[guid].update(free_cm2=area)
    require(
        np.allclose(sorted(lengths), dims, rtol=0, atol=0.001)
        and used == expected.keys()
        and len(marks) == 5 * len(expected),
        "separate ventilation dimensions and coverage",
    )
    watts = sum(powers)
    hours = 365 * len(task["simulation"]["operating_hours"])
    require(
        abs(watts - service["clean_w"]) < 0.001
        and abs(watts * hours / 1000 - perf["annual"]["separate_fans_kwh"]) < 0.001
        and f"{watts * hours / 1000:.2f} kWh for auxiliary fans" in text,
        "separate annual electricity",
    )
    return dict(
        marks=marks,
        sound=sound,
        terminals=set(station),
        watts=watts,
        details=dict(
            lps_each=q,
            rooms=obligations,
            watts=round(watts, 4),
            margin_pa=round(min(reserved), 3),
        ),
    )
