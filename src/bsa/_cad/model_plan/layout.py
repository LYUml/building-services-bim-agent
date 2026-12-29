"""Sheet identification, keyed equipment and terminal schedules and scale reference."""

from .geometry import symbol
from .interfaces import indicator
from .page import printable, text_width

_STATE = {"pass": "OK", "fail": "FAIL", "pending": "HOLD", "unscoped": "-"}


def _format(value):
    if value is None:
        return "-"
    result = f"{value:.2f}".rstrip("0").rstrip(".")
    if result == "-0":
        result = "0"
    if len(result) > 8 or (result == "0" and value != 0):
        raise ValueError("Quantity cannot be displayed to suitable precision on this sheet")
    return result


def _mark(row, width, issues):
    value = row.get("mark")
    if value is None:
        return "-"
    if not printable(value) or text_width(value, 2.1) > width:
        issues.append(dict(uid=row["uid"], reason="full_mark_in_schedule_only"))
        return "(see index)"
    return value


def _tables(sheet, schedule, issues):
    t = sheet.text
    t(301, 252, "Terminal schedule", 3.7, bold=True)
    t(407, 252, str(len(schedule["terminals"])) + " total", 2.25, "BSA-NOTE", align="right")
    sheet.line((301, 248), (407, 248), "BSA-INK")
    for x, label in (
        (301, "Ref"),
        (313, "Mark"),
        (355, "Z (m)"),
        (373, "L/s"),
        (391, "Target"),
        (407, "Duty"),
    ):
        t(x, 242, label, 2.1, "BSA-NOTE", bold=True, align="right" if x >= 355 else "left")
    y = 235
    for i, row in enumerate(schedule["terminals"]):
        if i >= 15:
            issues.append(dict(uid=row["uid"], reason="terminal_in_index_only"))
            continue
        sheet.line((301, y + 5), (407, y + 5))
        src = row["uid"]
        style = "BSA-ALERT" if row["status"] == "fail" else "M-NODE"
        t(301, y, row["ref"], 2.2, style, src, bold=True)
        t(313, y, _mark(row, 25, issues), 2.1, "BSA-INK", src)
        z = row["origin_m"][2] if row["origin_m"] else None
        for x, value in ((355, z), (373, row["flow_l_s"]), (391, row["target_l_s"])):
            t(x, y, _format(value), 2.1, "BSA-INK", src, align="right", target=x == 391 and value is not None)
        state = _STATE[row["status"]]
        t(407, y, state, 2.1, style, src, bold=True, align="right")
        y -= 7.3
    if len(schedule["terminals"]) > 15:
        t(301, y, "Additional terminals in schedule.json", 2.15, "BSA-ALERT", bold=True)
        y -= 7
    y = min(y - 5, 193)
    t(301, y, "Equipment key", 3.1, bold=True)
    if len(schedule["equipment"]) > 6:
        t(407, y, "More in schedule.json", 2.1, "BSA-ALERT", align="right")
    sheet.line((301, y - 3), (407, y - 3), "BSA-INK")
    y -= 10
    for i, row in enumerate(schedule["equipment"]):
        if i >= 6:
            issues.append(dict(uid=row["uid"], reason="equipment_in_index_only"))
            continue
        x = 301 + 54 * (i % 2)
        yy = y - 7 * (i // 2)
        t(x, yy, row["ref"], 2.2, "M-NODE", row["uid"], bold=True)
        t(x + 12, yy, _mark(row, 38, issues), 2.1, "BSA-INK", row["uid"])
    if not schedule["equipment"]:
        t(301, y, "No air equipment identified", 2.15, "BSA-NOTE")
    return y - 7 * max(0, (min(6, len(schedule["equipment"])) - 1) // 2)


def _balance(sheet, top, review, issues):
    if not review:
        return
    if top - 7.1 * len(review["branches"]) < 110:
        issues.append(dict(reason="branch_table_in_inspection_only", file="inspection/quality.json"))
        return
    t = sheet.text
    y = top - 10
    t(301, y, "Branch balance", 3.1, bold=True)
    sheet.line((301, y - 3), (407, y - 3), "BSA-INK")
    y -= 9
    for x, label in ((301, "Supply"), (350, "Target"), (369, "Outlet"), (389, "Sum"), (407, "Check")):
        t(x, y, label, 2.1, "BSA-NOTE", bold=True, align="right" if x > 301 else "left")
    for i, branch in enumerate(review["branches"]):
        y -= 7.1
        sheet.line((301, y + 5), (407, y + 5))
        values = {f["check"]: f["evidence"] for f in branch["findings"]}
        discharge = values.get("supply_discharge", {})
        total = values.get("terminal_sum", {})
        mark = branch["supply"]["mark"]
        if not printable(mark) or text_width(mark, 2.1) > 30:
            issues.append(
                dict(reason="branch_mark_in_inspection_only", branch=i + 1, supply=branch["supply"])
            )
            mark = f"Branch {i + 1}"
        t(301, y, mark, 2.1)
        for x, v in (
            (350, discharge.get("design_l_s")),
            (369, discharge.get("observed_l_s")),
            (389, total.get("observed_l_s")),
        ):
            t(x, y, _format(v), 2.1, align="right", target=x == 350 and v is not None)
        state = _STATE[branch["status"]]
        t(407, y, state, 2.1, "M-NODE" if state == "OK" else "BSA-ALERT", bold=True, align="right")


def decorate(sheet, schedule, geometry, review, model, counts, adapter):
    t = sheet.text
    scale = sheet.frame.scale
    issues = geometry["issues"]
    t(13, 277, "BSA", 5.85, "M-NODE", bold=True)
    sheet.line((33, 274), (33, 285), "BSA-GRID")
    t(39, 277, "Air distribution", 6.35, bold=True)
    t(13, 268, "Model coordination    /    Single-storey plan", 2.65, "BSA-NOTE")
    t(301, 279, "MECHANICAL SERVICES", 2.55, "M-NODE", bold=True)
    t(301, 269, "A3    /    1:" + str(scale) + "    /    mm", 2.65, "BSA-NOTE")
    t(407, 274, "M-01", 6, bold=True, align="right")
    sheet.line((13, 263), (407, 263), "BSA-INK")
    sheet.line((294, 47), (294, 263))
    sheet.line((13, 47), (407, 47), "BSA-INK")
    _balance(sheet, _tables(sheet, schedule, issues), review, issues)
    status = review["status"].upper() if review else "NO BRIEF"
    t(301, 84, "Branch review", 3.1, bold=True)
    t(407, 84, status, 2.7, "M-NODE" if status == "PASS" else "BSA-ALERT", bold=True, align="right")
    sheet.line((301, 80), (407, 80))
    checked = sum(1 for row in schedule["terminals"] if row["status"] != "unscoped")
    notes = [
        f"{checked} of {len(schedule['terminals'])} terminals checked against a duty.",
        f"{counts['reciprocal_pairs']} linked pairs. {len(counts['open_ports'])} open ports in the model.",
        "Duties in L/s. A dash indicates no recorded value.",
        "Z is the insertion elevation in project coordinates.",
        f"{len(issues)} ducts shown by centreline only."
        if issues and all(i["reason"] == "centreline_only" for i in issues)
        else f"{len(issues)} plan notes in schedule.json."
        if issues
        else "All planned labels placed.",
    ]
    if review:
        for x, label, key in (
            (301, "Duties", "duties"),
            (333, "Links", "connectivity"),
            (363, "Geometry", "geometry"),
        ):
            state = _STATE[review["checks"][key]]
            t(x, 74.5, label + "   " + state, 2.15, "M-NODE" if state == "OK" else "BSA-ALERT", bold=True)
    for i, note in enumerate(notes):
        t(301, 69.5 - 4.65 * i, note, 2.15, "BSA-ALERT" if i == 4 and issues else "BSA-NOTE")
    # A printed calibration line is checked again in PDF coordinates.
    length = next(v for v in (50000, 20000, 10000, 5000, 2000, 1000, 500, 200, 100) if v / scale <= 54)
    a, b = (15.0, 17.0), (15.0 + length / scale, 17.0)
    for f in (0, 0.5, 1):
        x = a[0] + length * f / scale
        sheet.line((x, 15.5), (x, 19.5), "BSA-INK")
        t(x, 22, _format(length * f / 1000), 2.1, "BSA-NOTE", align="center")
    sheet.line(a, b, "BSA-INK")
    t(13, 34, "Scale  1:" + str(scale) + "    /    m", 2.6, bold=True)
    t(86, 34, "Plan key", 2.6, bold=True)
    symbol(sheet, (88.5, 25.5), True)
    symbol(sheet, (88.5, 16.5), False)
    t(95, 24.5, "Terminal", 2.25)
    t(95, 15.5, "Equipment", 2.25)
    for yy, layer, name in ((25.5, "M-SUPPLY", "Supply"), (16.5, "M-FLEX", "Flexible run")):
        sheet.line((132, yy), (142, yy), layer)
        t(146, yy - 1, name, 2.25)
    for yy, layer, name in (
        (25.5, "M-RETURN", "Return or exhaust"),
        (16.5, "M-SEGMENT", "Interface or other run"),
    ):
        if yy == 16.5:
            sheet.circle((198, yy), 0.85, layer)
        else:
            sheet.line((193, yy), (203, yy), layer)
        t(207, yy - 1, name, 2.25)
    for y, name, state in (
        (34, "Open port", "open"),
        (25, "Unresolved", "pending"),
        (16, "Joint fault", "fail"),
    ):
        indicator(sheet, (252, y + 0.9), state)
        t(257, y, name, 2.25)
    t(301, 34, "Model review only", 2.6, bold=True)
    rooms = "1 space" if len(model.spaces) == 1 else f"{len(model.spaces)} spaces"
    t(
        301,
        25,
        f"{adapter.upper()}    /    {rooms}    /    {len(geometry['runs'])} duct runs",
        2.2,
        "BSA-NOTE",
    )
    t(301, 18, "Symbols are schematic. Extents include model points.", 2.05, "BSA-NOTE")
    t(301, 12, "Source record    " + sheet.identity[:16], 2.05, "BSA-NOTE")
    return length, (a, b)
