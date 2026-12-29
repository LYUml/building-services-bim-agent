"""Plan symbols for measured opening insertions. Leave room boundaries intact."""

from dataclasses import asdict

from shapely import LineString, box

from ..sheet_templates.a3 import LABEL_REGION


def register_floor(schedule, context, digest, result):
    if not digest or result["source_sha256"] != context.source_sha256:
        raise ValueError("A matching floor context and review are required")
    references = {item["uid"]: item["ref"] for item in schedule["terminals"]}
    schedule["floor"] = dict(
        context_sha256=digest,
        source_sha256=context.source_sha256,
        openings=[asdict(o) for o in context.openings],
        soffits=len(context.soffits),
        terminals=[dict(row, ref=references[row["uid"]]) for row in result["terminals"]],
        scope=result["scope"],
    )


def symbol(sheet, centre, axis, width, kind, uid=None):
    layer = "A-DOOR" if kind == "door" else "A-GLAZ"

    def vertex(distance, offset):
        dx, dy = axis[:2]
        return (centre[0] + dx * distance - dy * offset, centre[1] + dy * distance + dx * offset)

    half = width / 2
    # The printed stroke offsets distinguish types and have no building dimension.
    for offset in (0.0,) if kind == "door" else (-0.35, 0.35):
        sheet.line(vertex(-half, offset), vertex(half, offset), layer, uid)
    for end in (-half, half):
        sheet.line(vertex(end, -0.9), vertex(end, 0.9), layer, uid)


def draw_floor(sheet, schedule, obstacles, issues):
    floor = schedule["floor"]
    view = box(*LABEL_REGION)
    for item in floor["openings"]:
        uid = item["uid"]
        p = sheet.frame.paper(item["origin_m"])
        axis = item["axis"]
        width = item["width_m"] * 1000 / sheet.frame.scale
        line = LineString([(p[0] + d * axis[0], p[1] + d * axis[1]) for d in (-width / 2, width / 2)])
        obstacle = line.buffer(1.0)
        if not view.contains(obstacle) or width < 1:
            issues.append(dict(uid=uid, reason="opening_in_schedule_only"))
            item["drawn"] = False
            continue
        symbol(sheet, p, axis, width, item["kind"], uid)
        item["drawn"] = True
        obstacles.append(obstacle)
    for item in floor["terminals"]:
        if item["status"] != "aligned":
            issues.append(dict(uid=item["uid"], ref=item["ref"], reason=item["reason"]))


def level_note(floor):
    rows = floor["terminals"]
    if not rows:
        return "NO CEILING COMPARISON"
    refs = sorted(row["ref"] for row in rows if row["status"] != "aligned")
    if not refs:
        return f"{len(rows)} TERMINAL LEVELS ALIGNED WITH CEILING FACES"
    if len(refs) > 7:
        return f"CHECK CEILING LEVELS AT {len(refs)} TERMINALS. SEE SCHEDULE."
    return "CHECK CEILING AT  " + ", ".join(refs)
