"""Rank occupied storeys from original IFC space sections and a project use map."""

from collections import Counter, defaultdict
import math

import shapely as sh

TITLE = "Storey selection"
RULE = "largest_selected_area"


def levels(model, scale):
    """Keep missing elevations distinct from real zero elevations."""
    from ifcopenshell.util import element, placement

    result = {}
    for s in model.by_type("IfcBuildingStorey"):
        common = element.get_pset(s, "Pset_BuildingStoreyCommon") or {}
        source = None
        z = None
        if s.ObjectPlacement and s.ObjectPlacement.is_a("IfcLocalPlacement"):
            source = "ObjectPlacement"
        elif not s.ObjectPlacement and s.Elevation is not None:
            source = "Elevation"
        if source:
            try:
                height = float(placement.get_storey_elevation(s)) * scale
            except (AttributeError, RecursionError, TypeError, ValueError, IndexError):
                height = math.nan
            if math.isfinite(height):
                z = height
        parent = element.get_aggregate(s)
        result["F" + str(s.id())] = dict(
            guid=s.GlobalId,
            name=s.Name,
            z_m=z,
            basis=source,
            building_guid=parent.GlobalId
            if parent and parent.is_a("IfcBuilding")
            else None,
            entrance=common.get("EntranceLevel"),
            above_ground=common.get("AboveGround"),
        )
    return result


def validate(policy):
    if (
        not isinstance(policy, dict)
        or policy.get("rule") != RULE
        or set(policy) - {"rule", "entrance_guid"}
        or (
            "entrance_guid" in policy
            and (
                not isinstance(policy["entrance_guid"], str)
                or not policy["entrance_guid"].strip()
            )
        )
    ):
        raise ValueError(
            "Provide the largest_selected_area rule and optional entrance_guid"
        )


def access(options, policy, problems):
    if not options:
        problems.append(dict(code="missing_storeys"))
        return None
    ids = Counter(s["guid"] for s in options.values())
    if any(not guid or count != 1 for guid, count in ids.items()):
        problems.append(dict(code="ambiguous_storey_identity"))
    if len({s["basis"] for s in options.values()}) != 1 or any(
        s["z_m"] is None or not math.isfinite(s["z_m"]) for s in options.values()
    ):
        problems.append(dict(code="storey_elevation_review"))
    entries = [k for k, s in options.items() if s["entrance"] is True]
    if "entrance_guid" in policy:
        entries = [
            k
            for k, s in options.items()
            if s["guid"] == policy["entrance_guid"]
            and s["entrance"] is not False
            and (not entries or k in entries)
        ]
    if len(entries) != 1:
        problems.append(dict(code="entrance_review", count=len(entries)))
    return entries[0] if not problems else None


def area(guids, footprints, rooms, problems):
    polygons = []
    for guid in guids:
        r = rooms[guid]
        shape = footprints.get(guid)
        value = r["section_m2"]
        if not shape or not math.isfinite(value) or value <= 0:
            problems.append(dict(code="section_review", guid=guid))
            continue
        poly = sh.from_wkt(shape, on_invalid="ignore")
        if (
            poly is None
            or not poly.is_valid
            or poly.is_empty
            or not math.isclose(poly.area, value, abs_tol=1e-6, rel_tol=1e-9)
        ):
            problems.append(dict(code="section_review", guid=guid))
            continue
        polygons.append(poly)
    if len(polygons) != len(guids):
        return None
    total = math.fsum(p.area for p in polygons)
    if abs(total - sh.union_all(polygons).area) > 1e-6:
        problems.append(dict(code="overlapping_rooms", guids=guids))
        return None
    return round(total, 6)


def rank(data, policy, decisions):
    """Hold if any competing floor could win once its unknown rooms are resolved."""
    validate(policy)
    rooms = data["rooms"]
    levels = data.get("storey_evidence", {})
    issues = []
    entry = access(levels, policy, issues)
    result = dict(
        rule=RULE,
        entrance_floor=entry,
        authority="brief"
        if "entrance_guid" in policy
        else "Pset_BuildingStoreyCommon.EntranceLevel",
        floors={},
        chosen=None,
        issues=issues,
    )
    if not entry:
        return result
    footprints = {
        q["guid"]: q["wkt"] for q in data["elements"] if q["category"] == "area"
    }
    by_floor = defaultdict(list)
    for guid, r in sorted(rooms.items()):
        if r["floor"] not in levels:
            issues.append(dict(code="unknown_room_storey", guid=guid))
        by_floor[r["floor"]].append(guid)
    choices = []
    for floor, s in sorted(
        levels.items(), key=lambda pair: (pair[1]["z_m"], pair[1]["guid"])
    ):
        group = by_floor[floor]
        record = dict(s, rooms=len(group), selected=0, area_m2=None, status="Below")
        result["floors"][floor] = record
        if s["building_guid"] != data["building_guid"]:
            issues.append(dict(code="storey_parent", floor=floor))
        if s["z_m"] < levels[entry]["z_m"]:
            continue
        record.update(status="Compare", uses={k: decisions[k] for k in group})
        if not group:
            issues.append(dict(code="no_storey_rooms", floor=floor))
        selected = []
        for guid in group:
            item = decisions[guid]
            if item["status"] == "unresolved":
                issues.append(
                    dict(
                        code="storey_use", guid=guid, floor=floor, reason=item["reason"]
                    )
                )
            if item["status"] == "selected":
                selected.append(guid)
                if guid in data.get("area_review", {}):
                    issues.append(dict(code="storey_area", guid=guid, floor=floor))
        total = area(selected, footprints, rooms, issues)
        record.update(selected=len(selected), area_m2=total)
        if total:
            choices.append((-total, s["z_m"], s["guid"], floor))
        else:
            record["status"] = "Excluded"
    if not choices:
        issues.append(dict(code="no_occupied_area"))
    if not issues and choices and not data["pending"]:
        floor = min(choices)[-1]
        result["chosen"] = floor
        result["floors"][floor]["status"] = "Selected"
    return result


def lines(study):
    for floor, v in study["floors"].items():
        yield [
            floor,
            v["guid"],
            f"{v['z_m']:.3f}",
            str(v["rooms"]),
            str(v["selected"]) if v["area_m2"] is not None else "-",
            f"{v['area_m2']:.6f}" if v["area_m2"] is not None else "-",
            v["status"],
        ]


def note(study):
    return f"Entrance {study['entrance_floor']}    /    Evidence {study['authority']}    /    Selected {study['chosen']}"


def pages(study, page, row, txt):
    values = list(lines(study))
    for start in range(0, len(values), 12):
        page(
            TITLE,
            "Compare the measured section area of rooms selected by the project use map, from the entrance upwards.",
        )
        txt(36, 125, note(study))
        columns = [40, 125, 330, 418, 506, 584, 704]
        row(
            160,
            columns,
            [
                "Storey",
                "IFC GlobalId",
                "Level m",
                "Rooms",
                "In scope",
                "Area m2",
                "Decision",
            ],
            True,
        )
        for i, fields in enumerate(values[start : start + 12]):
            row(185 + 21 * i, columns, fields)
        txt(
            36,
            470,
            "Area totals use six decimal places for comparison. Ties favour the lower elevation, then the first IFC GlobalId.",
        )
        txt(
            36,
            494,
            "A dash marks a floor below the comparison boundary. Excluded floors have no rooms matching the task.",
        )
        txt(
            36,
            518,
            "See the saved scope for the use decisions, exclusions, entrance evidence and source of the elevation.",
        )


def verify(text, study):
    body = " ".join(text.split())
    length = math.ceil(len(study["floors"]) / 12)
    if (
        body.count(TITLE) != length
        or body.count(" ".join(note(study).split())) != length
        or any(body.count(" ".join(values)) != 1 for values in lines(study))
    ):
        raise ValueError("Storey selection missing or changed in report")
