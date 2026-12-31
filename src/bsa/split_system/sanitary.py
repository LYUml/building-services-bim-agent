"""Source-bound separate WC exhaust and proposed partition transfer paths.

Reuses the attributed source selection and flow rules in bsa.roomair.exhaust.
Room labels and project duties are supplied by the brief. A designed opening
does not establish smoke, acoustic, structural or compartment approval.
"""

from collections import Counter, defaultdict
import math

import shapely as sh

from bsa.field import spaces
from bsa.roomair import exhaust, room_use
from .room_labels import normal

NUMBERS = {
    "per_fixture_lps",
    "per_compartment_lps",
    "transfer_pa",
    "transfer_ms",
    "free_fraction",
    "opening_m",
    "edge_margin_m",
    "minimum_direct_lps",
    "minimum_throw_m",
}
CHOICES = {"labels", "makeup_uses", "through_labels", "protected_guids"}


def validate(b):
    p = b["split"].get("sanitary_exhaust")
    if (
        not isinstance(p, dict)
        or set(p) != NUMBERS | CHOICES | {"basis", "source", "centre_heights_m"}
        or p["basis"] not in ("assumption", "brief")
        or not b["split"].get("balanced_ventilation")
        or not b.get("ifc", {}).get("scope")
    ):
        raise ValueError(
            "Separate sanitary air requires a named floor, source and balanced room ventilation"
        )
    room_use.reference(p["source"])
    for k in NUMBERS:
        room_use.number(p[k], k, True)
    for k in CHOICES:
        v = p[k]
        if (
            not isinstance(v, list)
            or k in ("labels", "makeup_uses")
            and not v
            or any(not isinstance(x, str) or not x.strip() for x in v)
            or len(v) != len({normal(x) if k != "protected_guids" else x for x in v})
        ):
            raise ValueError("Check sanitary " + k)
    if set(p["makeup_uses"]) - set(b["kinds"]) or {
        normal(x) for x in p["labels"]
    }.intersection(normal(x) for x in p["through_labels"]):
        raise ValueError("Conflicting sanitary or donor uses")
    heights = p["centre_heights_m"]
    if (
        not isinstance(heights, list)
        or not heights
        or p["free_fraction"] > 1
        or any(
            room_use.number(x, "transfer height", True)
            <= p["opening_m"] / 2 + p["edge_margin_m"]
            for x in heights
        )
    ):
        raise ValueError("Check transfer opening height or free area")
    return p


def interior(obj, constant, protected, element):
    if obj.GlobalId not in constant or obj.GlobalId in protected:
        return False
    prop = element.get_pset(obj, "Pset_WallCommon") or {}
    return (
        prop.get("IsExternal") is False
        and prop.get("LoadBearing") is False
        and all(
            prop.get(k) in (False, None, "")
            for k in (
                "FireRating",
                "AcousticRating",
                "Compartmentation",
                "SmokeStop",
                "IsFireCompartmentation",
            )
        )
    )


def walls(room):
    return {
        x["wall"]
        for x in room["wall_boundaries"]
        if x["kind"] == "PHYSICAL" and x["boundary"] == "INTERNAL"
    }


def opening(wall, room, source, scene, p):
    """Sample both faces of the same rectangular partition, with a clear border."""
    box = wall["p"]
    if not box.equals(box.envelope):
        return
    left = box.bounds
    axis = int(left[2] - left[0] > left[3] - left[1])
    side = 1 - axis
    depth = left[axis + 2] - left[axis]
    across = (left[axis] + left[axis + 2]) / 2
    margin = p["edge_margin_m"]
    half = p["opening_m"] / 2
    width = margin + half
    polygons = [t["p"] for t in (wall, room, source)]
    start = max(q.bounds[side] for q in polygons) + width
    stop = min(q.bounds[side + 2] for q in polygons) - width
    if stop < start:
        return
    for h in p["centre_heights_m"]:
        z = room["z"] + h
        if any(
            not t["z"] + width <= z <= t["z"] + t["h"] - width
            for t in (wall, room, source)
        ):
            continue
        for fraction in (0.5, 0.25, 0.75, 0.125, 0.875, 0.0, 1.0):
            along = round(start + fraction * (stop - start), 6)

            def section(a, c):
                return (
                    sh.box(along - width, a, along + width, c)
                    if axis
                    else sh.box(a, along - width, c, along + width)
                )

            sides = (
                section(left[axis] - 0.02, left[axis]),
                section(left[axis + 2], left[axis + 2] + 0.02),
            )
            if not any(
                room["p"].buffer(0.0001).covers(x)
                and source["p"].buffer(0.0001).covers(y)
                for x, y in (sides, sides[::-1])
            ):
                continue
            band = section(left[axis] - 0.01, left[axis + 2] + 0.01)
            if any(
                t["category"] != "area"
                and t["guid"] != wall["guid"]
                and min(z + width, t["z"] + t["h"]) > max(z - width, t["z"])
                and t["p"].intersects(band)
                for t in scene
            ):
                continue
            point = [along, along, round(z, 6)]
            point[axis] = round(across, 6)
            yield dict(
                wall=wall["id"],
                guid=wall["guid"],
                centre_m=point,
                axis=axis,
                opening_m=p["opening_m"],
                depth_m=round(depth, 6),
                approval="required",
            )


def flow(fixtures, p):
    qty = len(fixtures)
    result = exhaust.exhaust_duty(
        [(qty or 1, p["per_fixture_lps" if qty else "per_compartment_lps"])], 1.0
    )
    net = p["opening_m"] ** 2 * p["free_fraction"]
    speed = result["transfer_lps"] / 1000 / net
    if speed > p["transfer_ms"] + 1e-8:
        raise ValueError("Insufficient transfer free area at the specified velocity")
    return dict(
        result,
        fixtures=fixtures,
        quantity_basis="fixtures" if qty else "one_compartment",
        net_m2=net,
        velocity_ms=speed,
        transfer_pa=p["transfer_pa"],
        field_verified=False,
    )


def distribute(groups, donors, p):
    """Retry another authorised donor when a shared direct exhaust runs short."""
    order = sorted(groups, key=lambda g: (len(groups[g]), g))
    attempts = 0
    debits = Counter()

    def take(i):
        nonlocal attempts
        if i == len(order):
            return {}
        guid = order[i]
        choices = dict(groups[guid])
        while choices:
            best = exhaust.adjacent_source(
                [donors[k] for k in choices], p["makeup_uses"]
            )
            if not best:
                break
            attempts += 1
            if attempts > 10000:
                raise ValueError("Sanitary donor search limit")
            k = best["guid"]
            row = choices.pop(k)
            q = row["transfer_lps"]
            if best["available_lps"] - debits[k] - q < p["minimum_direct_lps"] - 1e-8:
                continue
            debits[k] += q
            rest = take(i + 1)
            if rest is not None:
                return {guid: dict(row, donor=k, zone=best["key"]), **rest}
            debits[k] -= q
        return None

    result = take(0)
    if result is None:
        raise ValueError("No joint makeup assignment within room flow budgets")
    return result, dict(+debits), attempts


def survey(path, data, m, b):
    import ifcopenshell
    from ifcopenshell.util import element
    from . import ifc_exhaust, ifc_voids, ifc_connections

    p = validate(b)
    scope = m["ifc_scope"]["rooms"]
    levels = {r["floor"] for r in m["zones"]}
    if len(levels) != 1:
        raise ValueError("Sanitary exhaust requires one floor")
    floor = next(iter(levels))
    scene = spaces.parse(m)[floor]
    objects = {e["guid"]: e for e in scene}
    original = ifcopenshell.open(str(path))
    fixtures = ifc_exhaust.inventory(original, floor, scene, m["rotation_to_north_deg"])
    labels = {normal(x) for x in p["labels"]}
    through = {normal(x) for x in p["through_labels"]}
    protected = set(p["protected_guids"])
    if protected - objects.keys():
        raise ValueError("Unknown protected object")
    selected = {}
    passages = []
    for g, t in scope.items():
        evidence = set(t["evidence"].values())
        if names := evidence & labels:
            if (
                len(names) != 1
                or t["status"] != "excluded"
                or g in protected
                or evidence & through
            ):
                raise ValueError("Ambiguous or protected sanitary room " + g)
            selected[g] = next(iter(names))
        elif evidence & through and g not in protected:
            passages.append(g)
    if (
        not selected
        or set(selected.values()) != labels
        or fixtures.keys() - selected.keys()
    ):
        raise ValueError("Check exhaust room names and all WC terminals")
    ifc_voids.check_rooms(data, selected)
    if (
        ifc_connections.conflicts(data, selected)
        or selected.keys() & data.get("area_review", {}).keys()
    ):
        raise ValueError("Check each separate sanitary enclosure")
    donors = {}
    for r in m["zones"]:
        g = m["ifc_rooms"][r["id"]]["guid"]
        if r["kind"] in p["makeup_uses"] and g not in protected:
            donors[g] = dict(
                guid=g,
                key=r["key"],
                use=r["kind"],
                section_m2=r["net_area_m2"],
                available_lps=room_use.requirements(r, b)["outdoor_lps"],
            )
    constant = set(m["facade_context"]["constant_walls"])
    allowed = sorted(
        e["guid"]
        for e in scene
        if e["kind"] == "WALL"
        and interior(original.by_guid(e["guid"]), constant, protected, element)
    )
    groups = defaultdict(dict)
    for i, g in enumerate(sorted(selected), 1):
        duty = flow(fixtures.get(g, []), p)
        for donor in donors:
            common = walls(scope[g]) & walls(scope[donor]) & set(allowed)
            openings = [
                o
                for uid in sorted(common)
                for o in opening(objects[uid], objects[g], objects[donor], scene, p)
            ]
            if not openings:
                continue
            groups[g][donor] = dict(
                duty,
                room=scope[g]["number"],
                terminal=f"WX{i:03d}",
                transfer=dict(openings[0], duct=f"TG{i:03d}"),
                alternatives=len(openings),
            )
        if g not in groups:
            raise ValueError(
                "No clear transfer partition to an authorised room for " + g
            )
    chosen, debits, attempts = distribute(groups, donors, p)
    return dict(
        pairs=chosen,
        makeup_lps=debits,
        extract_lps=math.fsum(debits.values()),
        donors=donors,
        attempts=attempts,
        through=sorted(passages),
        partitions=allowed,
        protected=sorted(protected),
        basis=p["basis"],
        source=p["source"],
        field_verified=False,
        construction_approved=False,
    )


def allocate(m, b, entries):
    if "sanitary_exhaust" not in b["split"]:
        if "sanitary" in m:
            raise ValueError("Unexpected transfer authority")
        return
    p = validate(b)
    if not m.get("sanitary"):
        raise ValueError("Survey sanitary ducts and transfer openings from the IFC")
    result = m["sanitary"]
    debits = Counter()
    for g, r in sorted(result["pairs"].items()):
        k = r["terminal"]
        zone = r["zone"]
        donor = entries["VX" + zone[1:]]
        if (
            donor["guid"] != r["donor"]
            or k in entries
            or r["transfer"]["duct"] != "TG" + k[2:]
            or any(r[x] != v for x, v in flow(r["fixtures"], p).items())
        ):
            raise ValueError("Changed sanitary room allocation")
        debits[r["donor"]] += r["extract_lps"]
        donor["lps"] -= r["extract_lps"]
        if donor["lps"] < p["minimum_direct_lps"] - 1e-8:
            raise ValueError("Insufficient retained exhaust " + zone)
        entries[k] = dict(
            terminal=k,
            fan="F" + k,
            hood="EA" + k,
            code="X",
            zone=zone,
            room=r["room"],
            guid=g,
            lps=r["extract_lps"],
            sanitary=True,
            fan_pa=donor["fan_pa"],
            efficiency=donor["efficiency"],
            transfer=dict(r["transfer"], probe=r["transfer"]["duct"], duct="B" + k),
            minimum_throw_m=p["minimum_throw_m"],
            transfer_pa=p["transfer_pa"],
        )
    if (
        debits != result["makeup_lps"]
        or abs(sum(debits.values()) - result["extract_lps"]) > 1e-6
    ):
        raise ValueError("Source debit differs from sanitary exhaust")


def balance(vent):
    """Reconcile independent exhaust readings against each occupied donor and wet room."""
    circuits = vent.get("circuits", {})
    wet = {k for k, c in circuits.items() if c["entry"].get("sanitary")}
    if not wet and "sanitary" not in vent:
        return
    study = vent.get("sanitary") or {}
    rows = study.get("pairs", {})
    if (
        not rows
        or len(rows) != len(wet)
        or wet != {r["terminal"] for r in rows.values()}
        or study.get("field_verified") is not False
        or study.get("construction_approved") is not False
    ):
        raise ValueError("Sanitary exhaust inventory or approval mismatch")

    def close(x, y):
        return math.isfinite(x) and math.isfinite(y) and abs(x - y) <= 0.001

    amounts = Counter()
    for g, r in rows.items():
        tag = r["terminal"]
        c = circuits[tag]
        e = c["entry"]
        x = r["transfer"]
        zone = r["zone"]
        if (
            e["terminal"] != tag
            or e["code"] != "X"
            or e["zone"] != zone
            or e["room"] != r["room"]
            or e["guid"] != g
            or e["transfer"] != dict(x, probe=x["duct"], duct="B" + tag)
            or x["approval"] != "required"
            or x["duct"] != "TG" + tag[2:]
            or e["transfer_pa"] != r["transfer_pa"]
            or r["transfer_pa"] <= 0
            or not c["read_lps"] > 0
            or r["field_verified"] is not False
            or not all(
                close(c["read_lps"], v)
                for v in (
                    r["transfer_lps"],
                    r["extract_lps"],
                    e["lps"],
                    r["net_m2"] * 1000 * r["velocity_ms"],
                )
            )
        ):
            raise ValueError("Sanitary duty, source or transfer opening " + tag)
        amounts[r["donor"]] += c["read_lps"]
        if study["donors"][r["donor"]]["key"] != zone:
            raise ValueError("Sanitary donor reference " + tag)
    if amounts.keys() != study["makeup_lps"].keys() or not close(
        sum(amounts.values()), study["extract_lps"]
    ):
        raise ValueError("Sanitary extract total")
    for donor, q in amounts.items():
        zone = study["donors"][donor]["key"]
        pair = [circuits.get("V" + s + zone[1:]) for s in ("S", "X")]
        if any(
            not c
            or c["entry"]["guid"] != donor
            or c["entry"]["zone"] != zone
            or not c["read_lps"] > 0
            for c in pair
        ):
            raise ValueError("Missing occupied donor " + zone)
        supply, retained = [c["read_lps"] for c in pair]
        if (
            not close(supply, study["donors"][donor]["available_lps"])
            or not close(supply - retained, q)
            or not close(q, study["makeup_lps"][donor])
        ):
            raise ValueError("Unbalanced sanitary transfer " + zone)
    return dict(
        compartments=len(rows),
        donors=len(amounts),
        transfer_lps=math.fsum(amounts.values()),
        fixture_count=sum(len(r["fixtures"]) for r in rows.values()),
        field_verified=False,
        construction_approved=False,
    )
