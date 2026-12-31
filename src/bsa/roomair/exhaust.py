"""Source and transfer duties for separate exhaust on a retained IFC floor.

adjacent_source and exhaust_duty adapt OpenStudio(R) standards,
Copyright (c) 2008-2023, Alliance for Sustainable Energy, LLC.
See ventilation.LICENSE and ventilation-source.json.
"""

from collections import Counter, defaultdict
import math

import shapely as sh

from bsa.field import spaces, transfer
from bsa.split_system.room_labels import normal
from .room_use import number


def exhaust_duty(parts, fraction):
    """Accumulate the individual extract contributions and the source-zone debit."""
    if number(fraction, "transfer fraction") > 1:
        raise ValueError("Transfer fraction above one")
    volume = math.fsum(
        number(count, "exhaust quantity", True) * number(rate, "exhaust rate", True)
        for count, rate in parts
    )
    if not math.isfinite(volume) or volume <= 0:
        raise ValueError("Positive exhaust required")
    moved = volume * fraction
    return dict(extract_lps=volume, transfer_lps=moved, direct_lps=volume - moved)


def adjacent_source(choices, preferences):
    """Apply the requested source use order, then largest adjacent floor area."""
    for use in preferences:
        eligible = [r for r in choices if r["use"] == use]
        if eligible:
            return min(eligible, key=lambda r: (-r["section_m2"], r["guid"]))
    return None


def validate(policy):
    fields = {
        "basis",
        "source",
        "extract_labels",
        "makeup_priority",
        "protected_guids",
        "per_fixture_lps",
        "per_compartment_lps",
        "max_free_height_m",
        "transfer_ms",
    }
    if (
        not isinstance(policy, dict)
        or policy.keys() != fields
        or policy["basis"] not in ("brief", "assumption")
        or not normal(policy["source"])
        or not policy["source"].isprintable()
    ):
        raise ValueError("Identify the project exhaust and transfer policy")
    for field in ("extract_labels", "makeup_priority", "protected_guids"):
        rows = policy[field]
        if (
            not isinstance(rows, list)
            or not rows
            and field != "protected_guids"
            or not all(normal(x) for x in rows)
            or len({normal(x) for x in rows}) != len(rows)
        ):
            raise ValueError("Check " + field)
    labels = {normal(v) for v in policy["extract_labels"]}
    preferred = [normal(v) for v in policy["makeup_priority"]]
    if labels.intersection(preferred):
        raise ValueError("An exhaust room cannot supply makeup")
    for field in (
        "per_fixture_lps",
        "per_compartment_lps",
        "max_free_height_m",
        "transfer_ms",
    ):
        number(policy[field], field, True)
    return labels, preferred


def roles(scope, policy):
    """Only apply this separate service to rooms outside the primary air programme."""
    labels, preferred = validate(policy)
    result = {}
    for guid, r in scope["rooms"].items():
        candidates = set(r["evidence"].values()).intersection(labels.union(preferred))
        if not candidates:
            continue
        if len(candidates) != 1 or r["status"] != "excluded" or r["section_m2"] <= 0:
            raise ValueError("Ambiguous or conflicting exhaust scope " + guid)
        use = candidates.pop()
        result[guid] = dict(
            guid=guid,
            number=r["number"],
            id=r["id"],
            floor=r["floor"],
            section_m2=r["section_m2"],
            use=use,
            role="extract" if use in labels else "makeup",
        )
    if not any(r["role"] == "extract" for r in result.values()):
        raise ValueError("No identified exhaust compartments on the selected floor")
    return result, preferred


def direct_doors(scene, protected):
    """Require a unique pair of rooms meeting one actual door in plan and elevation."""
    adjacent = defaultdict(list)
    rooms = [e for e in scene if e["category"] == "area"]
    for door in scene:
        if door["kind"] != "DOOR" or door["guid"] in protected:
            continue
        touching = [
            r
            for r in rooms
            if door["p"].distance(r["p"]) <= 0.07
            and min(r["z"] + r["h"], door["z"] + door["h"]) > max(r["z"], door["z"])
        ]
        if len(touching) != 2 or any(r["guid"] in protected for r in touching):
            continue
        a, b = touching
        if a["p"].intersection(b["p"]).area > 0.0001:
            continue
        # Do not infer passage merely from a corner near two unrelated rooms.
        span, depth, u, v = spaces.frame(door["p"])
        if span <= depth or span * depth - door["p"].area > 0.0001:
            continue
        x, y = door["p"].centroid.coords[0]
        half = min(0.30, span * 0.4)
        probes = [
            sh.LineString(
                [
                    (
                        x + d * u - sign * v * (depth / 2 + 0.01),
                        y + d * v + sign * u * (depth / 2 + 0.01),
                    )
                    for d in (-half, half)
                ]
            )
            for sign in (-1, 1)
        ]
        if not any(
            a["p"].covers(probes[i]) and b["p"].covers(probes[1 - i]) for i in (0, 1)
        ):
            continue
        adjacent[a["guid"]].append((b["guid"], door))
        adjacent[b["guid"]].append((a["guid"], door))
    return adjacent


def propose(door, donor, room, duty, policy):
    """Test a new door transfer with zero credit for unknown gaps or fittings."""
    q = duty["transfer_lps"] * 3.6
    if abs(q * transfer.SCALE - round(q * transfer.SCALE)) > 1e-7:
        raise ValueError("Transfer duty needs a finer flow resolution")
    limits = dict(
        door_ms=policy["transfer_ms"],
        door_free_mm=0,
        transfer_max_clear_height_m=policy["max_free_height_m"],
    )
    if door["h"] <= policy["max_free_height_m"]:
        return None
    answer = transfer.transfers(
        [door], [donor, room], {donor["id"]: ("S", q), room["id"]: ("E", q)}, limits
    )
    if answer["remaining_m3h"] > 0 or len(answer["proposed_openings"]) != 1:
        return None
    (proposed,) = answer["proposed_openings"]
    if proposed["door"] != door["id"] or proposed["kind"] != "door grille":
        raise ValueError("Expected a single transfer at a real door")
    cm2 = proposed["additional_free_cm2"]
    width = min(0.6, 0.8 * proposed["span_m"])
    height = cm2 * 0.0001 / width
    if height > policy["max_free_height_m"] + 1e-9:
        return None
    return dict(
        door=door["guid"],
        element=door["id"],
        centre_m=proposed["xy"],
        width_m=width,
        min_free_height_m=height,
        required_free_cm2=cm2,
        design_ms=duty["transfer_lps"] * 10 / cm2,
        existing_free_area_credited=False,
        approval_required=True,
    )


def design(scene, scope, inventory, policy, *, barriers=()):
    rooms, priorities = roles(scope, policy)
    objects = {e["guid"]: e for e in scene}
    protected = set(policy["protected_guids"])
    if protected - objects.keys():
        raise ValueError("Unknown protected opening or space")
    doors = direct_doors(scene, protected.union(barriers))
    debits = Counter()
    pairs = {}
    for guid, room in sorted(rooms.items()):
        if room["role"] != "extract":
            continue
        fixtures = inventory.get(guid, [])
        duty = exhaust_duty(
            [(len(fixtures), policy["per_fixture_lps"])]
            if fixtures
            else [(1, policy["per_compartment_lps"])],
            1.0,
        )
        candidates = {}
        for other, door in sorted(doors[guid], key=lambda p: p[1]["guid"]):
            if other not in rooms or rooms[other]["role"] != "makeup":
                continue
            passage = propose(door, objects[other], objects[guid], duty, policy)
            if passage:
                candidates.setdefault(other, passage)
        donor = adjacent_source([rooms[k] for k in candidates], priorities)
        if not donor:
            raise ValueError("No eligible direct makeup opening for " + guid)
        source = donor["guid"]
        debits[source] += duty["transfer_lps"]
        pairs[guid] = dict(
            **duty,
            donor=source,
            fixtures=fixtures,
            quantity_basis="fixtures" if fixtures else "one_compartment",
            transfer=candidates[source],
            selected_from=sorted(candidates),
        )
    total = math.fsum(p["extract_lps"] for p in pairs.values())
    if abs(total - math.fsum(debits.values())) > 1e-6:
        raise ValueError("Makeup volume differs from independent extract")
    return dict(
        barriers=sorted(barriers),
        rooms=rooms,
        pairs=pairs,
        makeup_lps=dict(debits),
        extract_lps=total,
        basis=policy["basis"],
        source=policy["source"],
        unused_sources=sorted(
            g for g, r in rooms.items() if r["role"] == "makeup" and g not in debits
        ),
        review="Proposed door grilles. Check actual clear area, fire and acoustic separation, accessibility, exhaust outlets and fan duty. Confirm any compartment allowances on site.",
        construction_approved=False,
    )
