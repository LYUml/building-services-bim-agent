"""MVAC terminal, duct and branch tables. Full values stay in the machine-readable index."""

from ..sheet_templates import printable
from ..sheet_templates.canvas import text_width
from ..sheet_templates.grid import Grid

STATE = {"pass": "OK", "fail": "FAIL", "pending": "HOLD", "unscoped": "-"}


def quantity(value):
    if value is None:
        return "-"
    result = f"{value:.2f}".rstrip("0").rstrip(".")
    if result == "-0":
        result = "0"
    if len(result) > 8 or (result == "0" and value != 0):
        raise ValueError("Quantity cannot be displayed to suitable precision on this sheet")
    return result


def _short(value, width, issues, uid, reason="full_mark_in_schedule_only"):
    if value is None:
        return "-"
    if not printable(value) or text_width(value, 2.05) > width:
        issues.append(dict(uid=uid, reason=reason))
        return "INDEX"
    return value


def _terminal(sheet, x, rows, issues, suffix, overflow):
    grid = Grid(sheet, x, 75, (12, 29, 16, 19, 19, 15), 8)
    top = grid.draw("AIR TERMINAL SCHEDULE" + suffix, ("REF.", "MARK", "Z (m)", "L/s", "REQ. L/s", "CHECK"))
    for i, r in enumerate(rows):
        uid = r["uid"]
        values = (
            r["ref"],
            _short(r["mark"], 26, issues, uid),
            quantity(r["origin_m"][2] if r["origin_m"] else None),
            quantity(r["flow_l_s"]),
            quantity(r["target_l_s"]),
            STATE[r["status"]],
        )
        for col, value in enumerate(values):
            grid.cell(
                top,
                i,
                col,
                value,
                source=uid,
                align="left" if col == 1 else "center",
                bold=col in (0, 5),
                target=col == 4 and r["target_l_s"] is not None,
            )
    if overflow:
        grid.cell(top, 7, 1, "SEE INDEX", bold=True)


def _duct(sheet, schedule):
    runs, issues = schedule["runs"], schedule["issues"]
    order = {r["uid"]: i for i, r in enumerate(schedule.get("inlets", ()))}
    widths = (12, 30, 14, 34, 20) if order else (31, 17, 38, 24)
    headings = ("MARK", "SYS.", "SIZE (mm)", "LENGTH (m)")
    if order:
        runs = sorted(runs, key=lambda r: order.get(r["uid"], len(order)))
        headings = ("REF.", *headings)
    grid = Grid(sheet, 117, 75, widths, 8)
    top = grid.draw("DUCT SCHEDULE" + ("   /   FIRST 8" if len(runs) > 8 else ""), headings)
    for i, r in enumerate(runs[:8]):
        values = (
            _short(r["mark"], 28, issues, r["uid"]),
            r.get("service") or "-",
            _short(r["section_mm"], 35, issues, r["uid"], "size_in_index_only"),
            quantity(r["length_m"]),
        )
        if order:
            values = (r.get("ref") or "-", *values)
        for col, (heading, value) in enumerate(zip(headings, values, strict=True)):
            align = "left" if heading == "MARK" else "center"
            grid.cell(top, i, col, value, source=r["uid"], align=align, bold=heading == "REF.")
    issues.extend(dict(uid=r["uid"], reason="duct_in_index_only") for r in runs[8:])


def _branches(sheet, review, issues, grid):
    branches = review["branches"] if review else []
    suffix = f"   /   FIRST {grid.rows}" if len(branches) > grid.rows else ""
    top = grid.draw(
        "BRANCH AIR BALANCE   (L/s)" + suffix, ("SUPPLY", "TARGET", "OUTLET", "SUM", "CHECK"), height=8
    )
    if not review:
        grid.cell(top, 0, 0, "NO BRIEF")
    for i, branch in enumerate(branches[: grid.rows]):
        evidence = {f["check"]: f["evidence"] for f in branch["findings"]}
        supply = evidence.get("supply_discharge", {})
        target = supply.get("design_l_s")
        mark = branch["supply"]["mark"]
        if not printable(mark) or text_width(mark, 2.05) > 29:
            issues.append(
                dict(reason="branch_mark_in_inspection_only", branch=i + 1, supply=branch["supply"])
            )
            mark = f"BRANCH {i + 1}"
        values = (
            mark,
            quantity(target),
            quantity(supply.get("observed_l_s")),
            quantity(evidence.get("terminal_sum", {}).get("observed_l_s")),
            STATE[branch["status"]],
        )
        for col, value in enumerate(values):
            grid.cell(top, i, col, value, target=col == 1 and target is not None, bold=col == 4)
    if len(branches) > grid.rows:
        issues.append(
            dict(
                reason="branch_table_in_inspection_only",
                file="inspection/quality.json",
                omitted=len(branches) - grid.rows,
            )
        )


def _equipment(sheet, rows, issues, grid):
    top = grid.draw("EQUIPMENT KEY" + ("   /   FIRST 8" if len(rows) > 8 else ""), height=8)
    for i, r in enumerate(rows[:8]):
        col = 2 * (i % 2)
        grid.cell(top, i // 2, col, r["ref"], source=r["uid"], bold=True)
        grid.cell(
            top, i // 2, col + 1, _short(r["mark"], 39, issues, r["uid"]), source=r["uid"], align="left"
        )
    issues.extend(dict(uid=r["uid"], reason="equipment_in_index_only") for r in rows[8:])


def tables(sheet, schedule, review):
    issues = schedule["issues"]
    rows = schedule["terminals"]
    for x in (117, 227):
        sheet.line((x, 7), (x, 75), "BSA-RULE")
    if len(rows) > 8:
        entries = rows[:15] if len(rows) > 16 else rows
        half = (len(entries) + 1) // 2
        _terminal(sheet, 7, entries[:half], issues, "   (1 OF 2)", False)
        _terminal(sheet, 117, entries[half:], issues, "   (2 OF 2)", len(rows) > 16)
        issues.extend(dict(uid=r["uid"], reason="terminal_in_index_only") for r in rows[len(entries) :])
    else:
        _terminal(sheet, 7, rows, issues, "", False)
        _duct(sheet, schedule)
    # Share the available 44.5 mm of data rows between the two tables.
    n = min(6, max(3, len(review["branches"]) if review else 0))
    k = 4 if n == 3 else min(4, max(1, (len(schedule["equipment"]) + 1) // 2))
    step = 6.5 if n == 3 else 44.5 / (n + k)
    _branches(sheet, review, issues, Grid(sheet, 227, 75, (32, 20, 20, 20, 18), n, step=step))
    key = Grid(sheet, 227, 59.5 - n * step, (13, 42, 13, 42), k, step=6.25 if n == 3 else step)
    _equipment(sheet, schedule["equipment"], issues, key)
