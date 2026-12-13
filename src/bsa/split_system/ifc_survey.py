"""Read explicit IFC rooms and openings into the normal partitioned HVAC workflow."""

from collections import Counter
import json
import math
from pathlib import Path
import re

import ifcopenshell
import ifcopenshell.geom as geom
import ifcopenshell.util.element as rel
import ifcopenshell.util.unit as unit
from shapely import affinity

from bsa import workspace
from bsa.plant.issue import digest, save
from .ifc_section import body
from .intake import intake

TYPES = {
    "IfcSpace": ("area", "UNASSIGNED"),
    "IfcWall": ("separator", "WALL"),
    "IfcColumn": ("separator", "COLUMN"),
    "IfcDoor": ("opening", "DOOR"),
    "IfcWindow": ("opening", "WINDOW"),
}


def north_angle(model):
    directions = set()
    for ctx in model.by_type("IfcGeometricRepresentationContext", include_subtypes=False):
        if ctx.TrueNorth:
            x, y = ctx.TrueNorth.DirectionRatios[:2]
            if not math.isfinite(math.hypot(x, y)) or not math.hypot(x, y):
                raise ValueError("Invalid IFC true north")
            directions.add(round(math.degrees(math.atan2(x, y)), 9))
    if len(directions) != 1:
        raise ValueError("One explicit consistent IFC true north required")
    return directions.pop()


def survey(path, fingerprint):
    model = ifcopenshell.open(str(path))
    sites = model.by_type("IfcSite")
    buildings = model.by_type("IfcBuilding")
    if len(buildings) != 1 or len(sites) > 1 or len(model.by_type("IfcProject")) != 1:
        raise ValueError("One IFC project and building required")
    units = model.by_type("IfcProject")[0].UnitsInContext
    lengths = [q for q in units.Units if getattr(q, "UnitType", None) == "LENGTHUNIT"] if units else []
    if len(lengths) != 1 or not lengths[0].is_a("IfcSIUnit") or lengths[0].Name != "METRE":
        raise ValueError("One explicit SI length unit required")
    rotation = north_angle(model)
    settings = geom.settings()
    settings.set("use-world-coords", True)
    # Collect full wall sections. The native context cuts voids at their own Z.
    settings.set("disable-opening-subtractions", True)
    rows, pending, rooms = [], [], {}
    seen = set()

    def reject(obj, reason):
        pending.append(dict(guid=obj.GlobalId, step=obj.id(), kind=obj.is_a(), reason=reason))

    for typ, (category, kind) in TYPES.items():
        for item in model.by_type(typ):
            guid = item.GlobalId
            if not guid or guid in seen:
                raise ValueError("Missing or duplicate IFC GUID")
            seen.add(guid)
            level = rel.get_aggregate(item) if category == "area" else rel.get_container(item)
            if not level or not level.is_a("IfcBuildingStorey"):
                reject(item, "No storey relationship")
                continue
            try:
                p, z, h, mode, geom_id = body(settings, item)
            except (RuntimeError, ValueError) as ex:
                reject(item, str(ex))
                continue
            p = affinity.rotate(p, rotation, origin=(0, 0))
            tag = category[0] + str(item.id())
            floor = "F" + str(level.id())
            rows.append(dict(
                id=tag, floor=floor, unit="", usage="UNASSIGNED",
                category=category, kind=kind, wkt=p.wkt, z=z, h=h,
                guid=guid, section=mode, geometry_guid=geom_id,
            ))
            if category == "area":
                rooms[guid] = dict(
                    id=tag, floor=floor, storey=level.Name, number=item.Name,
                    label=item.LongName, section_m2=p.area, z=z, height_m=h,
                    exterior_windows=sorted({
                        b.RelatedBuildingElement.GlobalId
                        for b in (item.BoundedBy or ())
                        if b.RelatedBuildingElement
                        and b.RelatedBuildingElement.is_a("IfcWindow")
                        and b.InternalOrExternalBoundary.startswith("EXTERNAL")
                    }),
                )
    for wall in model.by_type("IfcCurtainWall"):
        reject(wall, "Curtain wall assembly needs a verified glazing and frame survey")
    for opening in model.by_type("IfcOpeningElement"):
        if not opening.HasFillings and any(
            r.RelatingBuildingElement.is_a("IfcWall") for r in opening.VoidsElements
        ):
            reject(opening, "Unfilled wall opening needs an exclusion")
    if not rooms:
        raise ValueError("No usable IfcSpace sections")
    return dict(
        schema="bsa.ifc-room-survey/1",
        ifc_sha256=fingerprint,
        building_guid=buildings[0].GlobalId,
        site_guid=sites[0].GlobalId if sites else None,
        metres_per_input_unit=unit.calculate_unit_scale(model),
        rotation_to_north_deg=rotation,
        inventory=dict(Counter(r["kind"] for r in rows)),
        rooms=rooms,
        elements=rows,
        pending=pending,
        construction_approved=False,
        scope="World SI mid-height sections with full body height. Verify vertical variations, ceiling, structure, glazing, use and installation access separately.",
    )


def verify_glazing(data, model):
    by_id = {e["id"]: e["guid"] for e in data["elements"]}
    seen = set()
    for room in model["zones"]:
        key = by_id[room["id"]]
        actual = {by_id[w["id"]] for w in room["windows"]}
        expected = set(data["rooms"][key]["exterior_windows"])
        if not expected or expected != actual or seen.intersection(actual):
            raise ValueError("Check external IFC window boundaries for space " + key)
        seen.update(actual)


def drawing_label(value, fallback, length):
    if not value or len(value) > length or not re.fullmatch(r"[A-Za-z0-9._ /+-]+", value):
        return fallback
    return value


def prepare(data, brief):
    cfg = brief["ifc"]
    if not cfg.get("ifc_sha256") or cfg["ifc_sha256"] != data["ifc_sha256"]:
        raise ValueError("Bind the room schedule to the original IFC digest")
    scope = cfg["rooms"]
    if not isinstance(scope, dict) or not scope or set(scope) - data["rooms"].keys():
        raise ValueError("Select existing IFC space GUIDs")
    if set(scope.values()) - set(brief["kinds"]):
        raise ValueError("Unrecognised room use in the brief")
    if data["pending"]:
        raise ValueError("Unresolved geometry in the IFC survey")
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
    m["ifc_floors"] = {}
    for guid in scope:
        r = data["rooms"][guid]
        m["ifc_rooms"][r["id"]] = dict(
            guid=guid, number=drawing_label(r["number"], r["id"], 10),
            windows=r["exterior_windows"],
        )
        m["ifc_floors"][r["floor"]] = drawing_label(r["storey"], r["floor"], 28)
    if not brief.get("split"):
        raise ValueError("An explicit split retrofit brief is required")
    survey_model = intake(m, brief)
    verify_glazing(data, survey_model)
    if any(not group for group in survey_model["mounts"].values()):
        raise ValueError("No available facade bay for at least one selected space")
    return survey_model


def run(model, out, brief=None):
    paths = [Path(model).resolve()]
    if brief:
        paths.append(Path(brief).resolve())
    d = Path(out).resolve()
    if not all(map(workspace.allowed, paths)) or not workspace.intake_output(d) or d.exists():
        raise ValueError("Use project files and a fresh output folder")
    before = list(map(digest, paths))
    data = survey(paths[0], before[0])
    building = None
    if brief:
        data["brief_sha256"] = before[1]
        if not data["pending"]:
            building = prepare(data, json.loads(paths[1].read_text(encoding="utf-8-sig")))
    if before != list(map(digest, paths)):
        raise ValueError("Changed IFC or brief during survey")
    d.mkdir(parents=True)
    save(d / "survey.json", data)
    if building is not None:
        save(d / "building.json", building)
    return dict(
        status="prepared" if building is not None else "review",
        survey=str(d / "survey.json"), ifc_sha256=before[0],
        model=str(d / "building.json") if building is not None else None,
        pending=len(data["pending"]), rooms=len(data["rooms"]),
        selected=len(building["scope_ids"]) if building else 0,
        construction_approved=False,
    )
