"""Prepare measured rooms and bind each thermal opening to its architectural identity."""

from collections import defaultdict
import math
import re

from bsa.field import spaces

from . import opening_policy, space_boundaries


def _identities(elements):
    by_id = {}
    guids = set()
    for row in elements:
        key, guid = row.get("id"), row.get("guid")
        if (
            not isinstance(key, str) or not key or key in by_id
            or not isinstance(guid, str) or not guid or guid in guids
        ):
            raise ValueError("Missing or duplicate survey element identity")
        by_id[key] = guid
        guids.add(guid)
    return by_id


def _areas(room, elements, transfers):
    """Reconcile measured glass, the load input and the area assigned to outdoor faces."""
    for window in room["windows"]:
        row = elements[window["id"]]
        override = transfers.get(row["guid"])
        if override is None:
            if row["kind"] != "WINDOW" or window.get("thermal_only"):
                raise ValueError("Expected a measured window at " + row["id"])
            width = spaces.frame(spaces.polygon(row))[0]
            area = round(width * row["h"], 4)  # same m2 precision as spaces.exposure
        else:
            if window.get("thermal_only") is not True or any(
                window.get(key) != override[key] for key in ("east", "north", "center")
            ):
                raise ValueError("Changed assigned glazing face at " + row["id"])
            area = override["modelled_glass_m2"]
        observed = window.get("m2")
        if type(observed) not in (int, float) or not math.isfinite(area) or observed != area:
            raise ValueError("Changed opening area at " + row["id"])
    total = sum(w["m2"] for w in room["windows"])
    edges = room["edges"]
    if (
        type(room.get("glass_m2")) not in (int, float)
        or room["glass_m2"] != total
        or any(
            type(e["glass"]) not in (int, float) or e["glass"] < 0
            or (e["glass"] and not e["out"])
            for e in edges
        )
        or not math.isclose(
            sum(e["glass"] for e in edges), total, rel_tol=0,
            abs_tol=len(room["windows"]) * opening_policy.AREA_TOLERANCE_M2,
        )
    ):
        raise ValueError("Glass area differs between load and facade at " + room["id"])


def verify_glazing(data, model, *, cfg=None):
    """Check room coverage and ownership in one pass over thermal assignments."""
    if "ifc_sha256" in model and model["ifc_sha256"] != data["ifc_sha256"]:
        raise ValueError("Different source for IFC window boundaries")
    by_id = _identities(data["elements"])
    zones = model["zones"]
    ids = {zone["id"] for zone in zones}
    scope = model.get("scope_ids", ids)
    if (
        not ids or not ids <= by_id.keys() or len(ids) != len(zones)
        or len(scope) != len(ids) or set(scope) != ids
        or "ifc_rooms" in model and model["ifc_rooms"].keys() != ids
    ):
        raise ValueError("Missing or duplicate rooms for IFC window boundaries")
    transfers = model.get("thermal_openings", {})
    if cfg is not None:
        selected = {by_id.get(key) for key in ids}
        if transfers != opening_policy.allocation(data, selected, cfg):
            raise ValueError("Thermal openings differ from the survey and project decision")
    elements = {r["id"]: r for r in data["elements"]}
    additions = defaultdict(set)
    for guid, item in transfers.items():
        if by_id.get(item.get("id")) != guid or item.get("owner") not in data["rooms"]:
            raise ValueError("Unknown thermal opening or room " + guid)
        contact = data.get("opening_contacts", {}).get(guid)
        fraction = item.get("fraction")
        if (
            not contact or any(item.get(k) != v for k, v in contact.items())
            or type(fraction) not in (int, float) or not 0 < fraction <= 1
            or item.get("modelled_glass_m2") != contact["opening_m2"] * fraction
        ):
            raise ValueError("Thermal opening differs from its source contact " + guid)
        additions[item["owner"]].add(guid)
    seen = set()
    for room in zones:
        ident = room["id"]
        key = by_id.get(ident)
        if (
            key not in data["rooms"]
            or data["rooms"][key].get("id", ident) != ident
            or "ifc_rooms" in model and model["ifc_rooms"][ident].get("guid") != key
        ):
            raise ValueError("Room identity changed for IFC window boundaries at " + ident)
        actual = {by_id.get(w["id"]) for w in room["windows"]}
        expected = {g for g in data["rooms"][key]["exterior_windows"] if g not in transfers}
        expected.update(additions[key])
        if (
            not expected or None in actual or expected != actual
            or seen.intersection(actual) or len(actual) != len(room["windows"])
        ):
            raise ValueError("Check external IFC window boundaries for space " + key)
        if cfg is not None or "glass_m2" in room or "edges" in room:
            _areas(room, elements, transfers)
        seen.update(actual)


def drawing_label(value, fallback, length):
    if not value or len(value) > length or not re.fullmatch(r"[A-Za-z0-9._ /+-]+", value):
        return fallback
    return value


def architecture(data, brief, scope):
    cfg = brief["ifc"]
    if not isinstance(scope, dict) or not scope or set(scope) - data["rooms"].keys():
        raise ValueError("Select existing IFC space GUIDs")
    if set(scope.values()) - set(brief["kinds"]):
        raise ValueError("Unrecognised room use in the brief")
    if data["pending"]:
        raise ValueError("Unresolved geometry in the IFC survey")
    space_boundaries.check_rooms(data, scope)
    connections = space_boundaries.adopt(data, scope, cfg)
    if held := space_boundaries.selected_holds(data, scope):
        raise ValueError("Check IFC FootPrint and body before sizing " + ", ".join(held))
    for name, width in (("building", 18), ("source", 80), ("credit", 118)):
        v = cfg.get(name)
        if not isinstance(v, str) or not v.strip() or len(v) > width or not v.isprintable():
            raise ValueError("Check IFC source label " + name)
    m = dict(
        building=cfg["building"], site=data["site_guid"], credit=cfg["credit"],
        source=cfg["source"], units="metres, +X east +Y north +Z up",
        ifc_sha256=data["ifc_sha256"], building_guid=data["building_guid"],
        rotation_to_north_deg=data["rotation_to_north_deg"],
        scope_ids=sorted(data["rooms"][guid]["id"] for guid in scope),
        elements=[dict(r, kind=scope.get(r["guid"], r["kind"])) for r in data["elements"]],
    )
    m["ifc_rooms"] = {}
    if "facade_context" in data:
        m["facade_context"] = data["facade_context"]
    if openings := opening_policy.allocation(data, scope, cfg):
        m["thermal_openings"] = openings
    if data.get("shading_assemblies"):
        m["shading_assemblies"] = data["shading_assemblies"]
    m["ifc_floors"] = {}
    for guid in scope:
        r = data["rooms"][guid]
        m["ifc_rooms"][r["id"]] = dict(
            guid=guid, number=drawing_label(r["number"], r["id"], 10),
            windows=r["exterior_windows"],
            **(dict(connection_review=connections[guid]) if guid in connections else {}),
            **(dict(boundary_source=r["boundary_source"]) if "boundary_source" in r else {}),
            **(dict(wall_boundaries=r["wall_boundaries"]) if "wall_boundaries" in r else {}),
        )
        m["ifc_floors"][r["floor"]] = drawing_label(r["storey"], r["floor"], 28)
    return m
