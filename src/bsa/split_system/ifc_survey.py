"""Read explicit IFC rooms and openings into the normal partitioned HVAC workflow."""

from collections import Counter
import json
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import ifcopenshell
import ifcopenshell.geom as geom
import ifcopenshell.util.element as rel
import ifcopenshell.util.placement as placement
import ifcopenshell.util.unit as unit
from shapely import affinity

from bsa import workspace
from bsa.plant.issue import digest, save
from . import ifc_apertures, ifc_connections, ifc_faces, ifc_footprint, ifc_voids, room_scope, storey_choice, wall_cells
from .ifc_section import body
from .intake import intake
from . import window_heads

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
    area_unit = unit.get_project_unit(model, "AREAUNIT")
    settings = geom.settings()
    settings.set("use-world-coords", True)
    # Collect full wall sections. The native context cuts voids at their own Z.
    settings.set("disable-opening-subtractions", True)
    rows, pending, rooms = [], [], {}
    curves = ifc_footprint.space_geometry_settings()
    area_review = {}
    seen = set()
    storeys, hosts, external, constant = {}, {}, {}, set()
    scale = unit.calculate_unit_scale(model)
    missing = not model.by_type("IfcSpace") or any(
        not space.BoundedBy for space in model.by_type("IfcSpace")
    )

    def reject(obj, reason):
        pending.append(dict(guid=obj.GlobalId, step=obj.id(), kind=obj.is_a(), reason=reason))

    for typ, (category, kind) in TYPES.items():
        for item in model.by_type(typ):
            guid = item.GlobalId
            if not guid or guid in seen:
                raise ValueError("Missing or duplicate IFC GUID")
            seen.add(guid)
            trail = None
            if category == "area":
                level = rel.get_aggregate(item)
            else:
                level, trail = ifc_footprint.room_storey(item, rel)
            if not level or not level.is_a("IfcBuildingStorey"):
                reject(item, "No storey relationship")
                continue
            try:
                if category == "area":
                    quantities = ifc_faces.quantities(item, area_unit)
                    p, z, h, mode, geom_id = ifc_footprint.space(
                        item, settings, curves, quantities, rotation, area_review
                    )
                else:
                    p, z, h, mode, geom_id = body(settings, item, constant_walls=constant)
            except (RuntimeError, ValueError) as ex:
                reject(item, str(ex))
                continue
            if guid in area_review:
                ifc_footprint.height_evidence(item, scale, area_review[guid])
            p = affinity.rotate(p, rotation, origin=(0, 0))
            tag = category[0] + str(item.id())
            floor = "F" + str(level.id())
            if missing and floor not in storeys:
                place = level.ObjectPlacement
                storeys[floor] = dict(
                    name=level.Name,
                    z=float(placement.get_local_placement(place)[2, 3]) * scale
                    if place and place.is_a("IfcLocalPlacement") else None,
                )
            if missing and kind == "WALL":
                external[guid] = rel.get_pset(item, "Pset_WallCommon", "IsExternal")
            if kind == "WINDOW" and mode == "void":
                links = item.FillsVoids[0].RelatingOpeningElement.VoidsElements
                if len(links) == 1 and links[0].RelatingBuildingElement.is_a("IfcWall"):
                    hosts[guid] = links[0].RelatingBuildingElement.GlobalId
            rows.append(dict(
                id=tag, floor=floor, unit="", usage="UNASSIGNED",
                category=category, kind=kind, wkt=p.wkt, z=z, h=h,
                guid=guid, section=mode, geometry_guid=geom_id,
                **(dict(storey_path=trail) if trail else {}),
            ))
            if category == "area":
                rooms[guid] = dict(
                    has_boundaries=bool(item.BoundedBy),
                    id=tag, floor=floor, storey=level.Name, number=item.Name,
                    label=item.LongName, names=room_scope.names(item, rel), section_m2=p.area, z=z, height_m=h,
                    wall_boundaries=ifc_faces.walls(item), quantities=quantities,
                    exterior_doors=sorted({
                        b.RelatedBuildingElement.GlobalId
                        for b in (item.BoundedBy or ())
                        if b.RelatedBuildingElement
                        and b.RelatedBuildingElement.is_a("IfcDoor")
                        and b.InternalOrExternalBoundary.startswith("EXTERNAL")
                    }),
                    **(dict(area_source=mode, area_status="review") if guid in area_review else {}),
                    exterior_windows=sorted({
                        b.RelatedBuildingElement.GlobalId
                        for b in (item.BoundedBy or ())
                        if b.RelatedBuildingElement
                        and b.RelatedBuildingElement.is_a("IfcWindow")
                        and b.InternalOrExternalBoundary.startswith("EXTERNAL")
                    }),
                )
    facade_context = window_heads.context(model, settings, rotation, constant, hosts) if rooms else None
    shades = {}
    for wall in model.by_type("IfcCurtainWall"):
        parts = ifc_connections.curtain(wall, settings, rotation) if rooms else None
        if parts:
            ids = {wall.GlobalId, *parts["parts"]}
            if not wall.GlobalId or len(ids) != len(parts["parts"]) + 1 or ids.intersection(seen):
                raise ValueError("Missing or duplicate shading assembly identity")
            seen.update(ids)
            shades[wall.GlobalId] = parts
        else:
            reject(wall, "Curtain wall assembly needs a verified glazing and frame survey")
    voids = ifc_voids.reserve(model, settings, rows, seen, rotation, reject)
    findings = wall_cells.resolve(rows, rooms, storeys, hosts, external, constant) if missing else {}
    ifc_voids.flag_rooms(voids, rows, rooms)
    ifc_connections.inspect(model, rooms, rows, scale, rotation)
    for room in rooms.values():
        room.pop("has_boundaries")
    if not rooms and not findings:
        raise ValueError("No usable IfcSpace sections")
    closed = {}
    levels = storey_choice.levels(model, scale)
    if not rooms:
        from . import ifc_enclosures, ifc_exposure

        # Align face overlays in a single IFC grid. Rounding after rotation can
        # create false floor gaps and lose a wall contact at a split jamb.
        closed, vertical = ifc_enclosures.survey(model, settings, rows, findings, levels, rotation)
        ifc_exposure.annotate(model, settings, closed, rows, external, constant)
        reject(buildings[0], "Wall cells alone do not confirm rooms, occupancies or heights")
    data = dict(
        schema="bsa.ifc-room-survey/1",
        ifc_sha256=fingerprint,
        building_guid=buildings[0].GlobalId,
        storey_evidence=levels,
        site_guid=sites[0].GlobalId if sites else None,
        metres_per_input_unit=scale,
        rotation_to_north_deg=rotation,
        inventory=dict(Counter(r["kind"] for r in rows)),
        **(dict(facade_context=facade_context) if facade_context else {}),
        rooms=rooms,
        elements=rows,
        pending=pending,
        **(dict(shading_assemblies=shades) if shades else {}),
        **(dict(void_review=voids) if voids else {}),
        **(dict(area_review=area_review) if area_review else {}),
        **(dict(wall_sections=findings) if findings else {}),
        **(dict(enclosure_review=closed, vertical_review=vertical) if closed else {}),
        construction_approved=False,
        scope=("World SI space cuts. FootPrint rows retain plan area and body extent for review only. Check section, height, ceiling and access before sizing."
               if area_review else "World SI mid-height sections with full body height. Verify vertical variations, ceiling, structure, glazing, use and installation access separately."),
    )
    if closed:
        from . import ifc_cells
        if voids:
            from . import ifc_passages

            if pairs := ifc_passages.review(model, settings, data):
                data["paired_openings"] = pairs
        data["vertical_review"]["needs_use"] = ifc_cells.screen(data)
    if contacts := ifc_apertures.incidence(data):
        data["opening_contacts"] = contacts
    return data


def verify_glazing(data, model):
    by_id = {e["id"]: e["guid"] for e in data["elements"]}
    seen = set()
    for room in model["zones"]:
        key = by_id[room["id"]]
        actual = {by_id[w["id"]] for w in room["windows"]}
        expected = set(data["rooms"][key]["exterior_windows"])
        for guid, item in model.get("thermal_openings", {}).items():
            expected.discard(guid)
            if item["owner"] == key:
                expected.add(guid)
        if not expected or expected != actual or seen.intersection(actual) or len(actual) != len(room["windows"]):
            raise ValueError("Check external IFC window boundaries for space " + key)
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
    ifc_voids.check_rooms(data, scope)
    connections = ifc_connections.adopt(data, scope, cfg)
    if held := ifc_footprint.selected_holds(data, scope):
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
    if openings := ifc_apertures.allocation(data, scope, cfg):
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


def assemble(data, brief, scope):
    m = architecture(data, brief, scope)
    if not brief.get("split"):
        raise ValueError("An explicit split retrofit brief is required")
    survey_model = intake(m, brief)
    verify_glazing(data, survey_model)
    return survey_model


def prepare(data, brief):
    cfg = brief["ifc"]
    if not cfg.get("ifc_sha256") or cfg["ifc_sha256"] != data["ifc_sha256"]:
        raise ValueError("Bind the room schedule to the original IFC digest")
    if "scope" in cfg:
        raise ValueError("Use the storey scope survey for a named IFC task")
    model = assemble(data, brief, cfg["rooms"])
    if any(not group for group in model["mounts"].values()):
        raise ValueError("No available facade bay for at least one selected space")
    return model


def schedule(data, b):
    if "scope" not in b["ifc"]:
        rooms = b["ifc"].get("rooms", {})
        held = data["pending"] or ifc_footprint.selected_holds(data, rooms) or ifc_voids.affected(data, rooms)
        return (None if held else prepare(data, b)), None
    scope, report = room_scope.classify(data, b)
    if not report["issues"]:
        try:
            model = assemble(data, b, scope)
        except ValueError as exc:
            report["issues"].append(dict(code="room_envelope", reason=str(exc)))
        else:
            room_scope.evaluate(model, b, report)
            if not report["issues"]:
                model["ifc_scope"] = report
                return model, report
    return None, report


def inspect(model, out, brief):
    paths = [Path(model).resolve()]
    if brief:
        paths.append(Path(brief).resolve())
    d = Path(out).resolve()
    if (
        not all(map(workspace.allowed, paths))
        or not workspace.intake_output(d)
        or d.exists()
    ):
        raise ValueError("Use project files and a fresh output folder")
    before = list(map(digest, paths))
    data = survey(paths[0], before[0])
    building = report = None
    if brief:
        data["brief_sha256"] = before[1]
        source = json.loads(paths[1].read_text(encoding="utf-8-sig"))
        building, report = schedule(data, source)
        if building and any(r.get("base") for r in building["zones"]):
            from . import ifc_ground

            data["ground_screen"] = ifc_ground.screen(
                paths[0], building, data["metres_per_input_unit"]
            )
        if building and "ceiling_study" in source["ifc"]:
            from . import ifc_ceiling

            building["ceiling_screen"] = data["ceiling_screen"] = (
                ifc_ceiling.screen(paths[0], building, data["metres_per_input_unit"], source)
            )
        if building and "ground_study" in source["ifc"]:
            from bsa.roomair import slab

            building["ground_screen"] = data.get(
                "ground_screen",
                dict(
                    ifc_sha256=building["ifc_sha256"],
                    site=building["site"],
                    field_verified=False,
                    rooms={},
                ),
            )
            slab.prepare(building, source, building["zones"])
        if building and "partition_study" in source["ifc"]:
            from . import ifc_partition
            from bsa.roomair import partition

            building["partition_screen"] = data["partition_screen"] = (
                ifc_partition.screen(paths[0], building, data["metres_per_input_unit"])
            )
            partition.prepare(building, source, building["zones"])
        if building and "sanitary_exhaust" in (source.get("split") or {}):
            from . import sanitary

            try:
                study = sanitary.survey(paths[0], data, building, source)
            except ValueError as exc:
                if not report:
                    raise
                report["issues"].append(dict(code="sanitary_exhaust", reason=str(exc)))
                building = None
            else:
                building["sanitary"] = study
                report["sanitary_exhaust"] = study
    if before != list(map(digest, paths)):
        raise ValueError("Changed IFC or brief during survey")
    return d, data, building, report


def store(d, data, building, report):
    d.mkdir(parents=True, exist_ok=False)
    save(d / "survey.json", data)
    plates = {}
    if data.get("void_review"):
        observations = list(data["void_review"].values())
        plates.update(
            void_exclusions=sum(r["status"] == "exclude" for r in observations),
            void_holds=sum(r["status"] == "hold" for r in observations),
            rooms_at_voids=len(ifc_voids.affected(data, data["rooms"])),
        )
    if data.get("area_review"):
        from importlib.util import find_spec
        plates.update(area_holds=len(data["area_review"]),
            plan_only=sum(v.get("source") == "plan" for v in data["area_review"].values()))
        if find_spec("reportlab"):
            from . import footprint_plate
            plates.update(footprint_plate.generate(data, d / "Footprints.pdf"))
    if data.get("enclosure_review"):
        from importlib.util import find_spec
        if data.get("paired_openings"):
            pairs = [r for options in data["paired_openings"].values() for r in options]
            plates.update(
                aligned_wall_pairs=sum(r["status"] == "aligned" for r in pairs),
                disputed_wall_pairs=sum(r["status"] == "review" for r in pairs),
                cells_requiring_group=sum(
                    c["coordination"]["status"] == "needs_group"
                    for section in data["enclosure_review"].values() for c in section["cells"]
                ),
            )
        if "vertical_review" in data:
            review = data["vertical_review"]
            plates.update(bounded_cells=review["bounded"], height_holds=review["unresolved"],
                          cells_awaiting_use=review["needs_use"],
                          surface_holds=len(review["pending"]))
            if "ceiling_surfaces" in review:
                plates.update(
                    ceiling_limited_cells=review["limited"],
                    ceiling_surfaces=len(review["ceiling_surfaces"]),
                )
        if find_spec("reportlab"):
            from . import enclosure_plate
            plates.update(enclosure_plate.generate(data,d/"Enclosures.pdf"))
        else:
            plates.update(section_review=None, section_pages=0, section_note="PDF requires the reports profile. See survey.json.")
    if report is not None:
        save(d / "scope.json", report)
    if building is not None:
        save(d / "building.json", building)
    return dict(
        status="prepared" if building is not None else "review",
        survey=str(d / "survey.json"),
        **plates,
        ifc_sha256=data["ifc_sha256"],
        model=str(d / "building.json") if building is not None else None,
        pending=len(data["pending"]),
        rooms=len(data["rooms"]),
        **(dict(shading_assemblies=len(data["shading_assemblies"])) if data.get("shading_assemblies") else {}),
        **(dict(room_connections=sum(r.get("connection_review",{}).get("status")=="covered" for r in data["rooms"].values()))
           if any("connection_review" in r for r in data["rooms"].values()) else {}),
        through_spaces=sum(bool(r.get("storey_path")) for r in data.get("elements", [])),
        **(dict(section_cells=sum(len(x["cells"]) for x in data["enclosure_review"].values()),
                cells_with_door=sum(x["door_linked"] for x in data["enclosure_review"].values()),
                section_holds=sum(len(x["pending"]) for x in data["enclosure_review"].values()))
           if data.get("enclosure_review") else {}),
        **(dict(wall_candidates=sum(len(row.get("candidates", [])) for row in data["wall_sections"].values()),
                unresolved_boundary_spaces=sum(len(row.get("unresolved", [])) for row in data["wall_sections"].values()),
                inferred_spaces=sum(row.get("matched", 0) for row in data["wall_sections"].values()))
           if "wall_sections" in data else {}),
        selected=report["counts"]["selected"]
        if report
        else len(building["scope_ids"])
        if building
        else 0,
        **(
            dict(
                scope=str(d / "scope.json"),
                issues=len(report["issues"]),
                counts=report["counts"],
            )
            if report
            else {}
        ),
        construction_approved=False,
    )


def run(model, out, brief=None):
    d, data, building, report = inspect(model, out, brief)
    if brief and report is not None:
        source = json.loads(Path(brief).read_text(encoding="utf-8-sig"))
        air = source.get("shared_alternative", source).get("shared_air", {})
        if "separate_exhaust" in air:
            from . import ifc_exhaust

            try:
                ifc_exhaust.bind(model, data, report, air["separate_exhaust"])
            except ValueError as exc:
                report["issues"].append(dict(code="separate_exhaust", reason=str(exc)))
                building = None
            if digest(model) != data["ifc_sha256"] or digest(brief) != data["brief_sha256"]:
                raise ValueError("IFC or brief changed during exhaust survey")
    result = store(d, data, building, report)
    if report and "sanitary_exhaust" in report:
        study = report["sanitary_exhaust"]
        result["sanitary_exhaust"] = dict(
            extract_lps=study["extract_lps"],
            compartments=len(study["pairs"]),
            donors=len(study["makeup_lps"]),
            openings="proposed",
            approval_required=True,
        )
    if report and "separate_exhaust" in report:
        study = report["separate_exhaust"]
        result["separate_exhaust"] = dict(
            extract_lps=study["extract_lps"],
            compartments=len(study["pairs"]),
            makeup_sources=len(study["makeup_lps"]),
            proposed_transfers=len(study["pairs"]),
            approval_required=True,
        )
    return result


def dispatch(operation, model, brief, out, callback, *, shared=None):
    """Use the same preparation, planning and native issue paths for raw IFC input."""
    d, data, building, report = inspect(model, out, brief)
    if building is not None:
        source = json.loads(Path(brief).read_text(encoding="utf-8-sig"))
        if "separate_exhaust" in source.get("shared_alternative", source).get("shared_air", {}):
            raise ValueError("Separate exhaust requires the shared-air issue path")
    if building is None:
        if shared and report:
            from bsa.plant import system_choice

            if system_choice.allowed(report):
                source = json.loads(Path(brief).read_text(encoding="utf-8-sig"))
                if "shared_alternative" in source:
                    if digest(model) != data["ifc_sha256"] or digest(brief) != data["brief_sha256"]:
                        raise ValueError("IFC or brief changed during system selection")
                    return shared()
        if operation == "review":
            raise ValueError("Cannot reproduce the issued IFC room scope")
        if operation == "design":
            d.parent.mkdir(parents=True, exist_ok=True)
            save(
                d,
                dict(
                    status="review",
                    scope=report,
                    pending=data["pending"],
                    **(dict(void_review=data["void_review"]) if data.get("void_review") else {}),
                    **(dict(area_review=data["area_review"]) if data.get("area_review") else {}),
                    ifc_sha256=data["ifc_sha256"],
                    brief_sha256=data["brief_sha256"],
                    construction_approved=False,
                ),
            )
            return dict(
                status="review", plan=None, review=str(d), construction_approved=False
            )
        return dict(store(d, data, None, report), issue=None)
    d.parent.mkdir(parents=True, exist_ok=True)
    # Use the same JSON serialisation as survey-ifc-air. Native issues snapshot
    # this model, including the room-by-room scope, in inputs/building.json.
    with TemporaryDirectory(dir=d.parent, prefix="ifc-air-") as work:
        path = Path(work) / "building.json"
        save(path, building)
        result = callback(path)
    if digest(model) != data["ifc_sha256"] or digest(brief) != data["brief_sha256"]:
        raise ValueError("Changed IFC or brief during " + operation)
    return dict(
        result,
        ifc_sha256=data["ifc_sha256"],
        **(dict(scope_counts=report["counts"]) if report else {}),
    )
