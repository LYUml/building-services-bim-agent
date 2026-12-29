"""Locate open and questioned interfaces without inferring a missing connection."""

from shapely.geometry import Point

from ..readback.topology import Index
from .schedule import AIR


def indicator(sheet, position, status, uid=None):
    x, y = position
    if status == "open":
        sheet.circle(position, 1.35, "M-OPEN", uid)
    elif status == "pending":
        sheet.path(((x - 1.4, y - 1.05), (x + 1.4, y - 1.05), (x, y + 1.45)), "M-OPEN", uid, closed=True)
    else:
        for sign in (-1, 1):
            sheet.line((x - 1.4, y + sign * 1.4), (x + 1.4, y - sign * 1.4), "M-REVIEW", uid)


def markers(model, review):
    index = Index(model)
    flagged = {}
    for key, port in index.ports.items():
        if port.service not in AIR:
            continue
        if key in index.invalid:
            flagged[key] = ("fail", [index.invalid[key]])
        elif key in index.unresolved:
            flagged[key] = ("pending", [index.unresolved[key]])
        elif port.connected is False:
            flagged[key] = ("open", ["open_port"])
    for branch in (review or {}).get("branches", []):
        for finding in branch["findings"]:
            if finding["check"] != "joint" or finding["status"] == "pass":
                continue
            detail = finding["evidence"]
            for key in detail["ports"]:
                flagged[tuple(key)] = (finding["status"], detail["failures"] + detail["pending"])
    return [
        dict(uid=key[0], port=key[1], status=status, reasons=reasons, origin_m=index.ports[key].origin_m)
        for key, (status, reasons) in sorted(flagged.items())
    ]


def draw_markers(sheet, rows, obstacles, issues):
    shown = set()
    for row in rows:
        if not row["origin_m"]:
            issues.append(dict(uid=row["uid"], port=row["port"], reason="missing_marker_location"))
            continue
        point = sheet.frame.paper(row["origin_m"])
        # Mating interfaces can share the same printed position. Retain both IDs.
        station = (row["status"], round(point[0], 3), round(point[1], 3))
        if station not in shown:
            indicator(sheet, point, row["status"], row["uid"])
            obstacles.append(Point(point).buffer(1.7))
            shown.add(station)
