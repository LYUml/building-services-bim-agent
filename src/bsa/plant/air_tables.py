"""Cross-check native schedule cells against source quantities and element parameters."""

from collections import Counter, defaultdict
import math
import re

from .continuity import DUTY_TOLERANCE

FLOW = re.compile(r"(?<![\w.,+\-/])([0-9]+(?:\.[0-9]+)?)\s*(L/s|m[3³]/h)\b", re.I)
PROTECTED = re.compile(
    r"\b(?:measured|rated|commissioned|field|maximum|minimum|nominal|limit|test|actual|min|max)\b|实测|现场|额定|极限",
    re.I,
)


def verify_flow(mark, display, text, target):
    value = (
        re.match(r"^\s*([0-9]+(?:[.,][0-9]+)?)", text)
        if isinstance(text, str)
        else None
    )
    if (
        not display
        or not value
        or not float(value[1].replace(",", ".")) > 0
        or display.get("text") != text
        or type(display.get("m3h")) not in (float, int)
        or not display["m3h"] > 0
        or not math.isclose(display["m3h"], target, abs_tol=DUTY_TOLERANCE, rel_tol=0)
    ):
        raise ValueError(
            f"{mark} / schedule cell {text!r}, parameter {display}, target {target:g} m3/h"
        )


def verify_issue(plan, receipt):
    """BSA authors one complete itemized schedule for terminals and one for ducts."""
    expected = {
        "DuctCurves": {k: d["q"] for k, d in plan["ducts"].items()},
        "DuctTerminal": {
            k: plan["ducts"]["B" + k]["q"]
            for k, n in plan["nodes"].items()
            if n["kind"] == "terminal"
        },
    }
    checked = {}
    for role, targets in expected.items():
        tables = [t for t in receipt["air_tables"] if t and t["role"] == role]
        if len(tables) != 1 or "unavailable" in tables[0] or not targets:
            raise ValueError(f"Need a complete {role} schedule")
        rows = defaultdict(list)
        for row in tables[0]["rows"]:
            rows[row["mark"]].append(row.get("flow"))
        for mark, q in targets.items():
            if len(rows[mark]) != 1:
                raise ValueError(f"{mark} / missing or duplicate schedule row")
            verify_flow(
                mark, receipt["items"][mark].get("displayed_flow"), rows[mark][0], q
            )
        checked[role] = len(targets)
    return checked


def _design_text(text, old, new):
    """Allow one design quantity, in its original unit and precision."""
    matches = list(FLOW.finditer(text))
    if len(matches) != 1 or PROTECTED.search(text):
        raise ValueError("Ambiguous, protected or unsupported airflow text")
    (match,) = matches
    factor = 1 if match[2].lower() == "l/s" else 3.6
    n = len(match[1].partition(".")[2])
    tolerance = 0.5 * 10 ** (-n) + factor * DUTY_TOLERANCE / 3.6
    if abs(float(match[1]) - old * factor) > tolerance:
        raise ValueError("Airflow text disagrees with the existing model")
    value = f"{new * factor:.{n}f}"
    if float(value) <= 0:
        raise ValueError("Comment precision hides the new duty")
    return text[: match.start(1)] + value + text[match.end(1) :]


def comment_changes(capture, plan, bindings):
    """Follow an explicit list of project design fields, never a free-text command."""
    marks = Counter(e["mark"] for e in capture["elements"])
    targets = defaultdict(list)
    for key, q in plan["targets"].items():
        p = plan["ports"][key]
        targets[key[0]].append((p.get("flow_m3h"), q))
    bound = set(bindings)
    edits, pending = [], []
    for e in capture["elements"]:
        mark = e["mark"]
        uid = e["unique_id"]
        if uid not in targets:
            continue
        pairs = targets[uid]
        text = e.get("comment") or ""
        live = [(v / 3.6, q) for v, q in pairs if v is not None and v > 0]
        changed = any(abs(v - q) * 3.6 > DUTY_TOLERANCE for v, q in live)
        if mark not in bound:
            if changed and FLOW.search(text):
                pending.append(dict(mark=mark, reason="Check unbound flow text"))
            continue
        bound.remove(mark)
        if (
            marks[mark] != 1
            or e["grouped"]
            or e["pinned"]
            or len(live) != len(pairs)
            or any(max(seq) - min(seq) > DUTY_TOLERANCE / 3.6 for seq in zip(*live))
        ):
            raise ValueError(f"{mark} / cannot establish one editable design duty")
        try:
            replacement = _design_text(text, *live[0])
        except ValueError as error:
            raise ValueError(f"{mark} / {error}") from error
        if changed and replacement != text:
            edits.append(dict(mark=mark, uid=uid, before=text, after=replacement))
            if re.search(r"\b(?:Pa|kPa|W|kW|dB[A-Z]?)\b", text, re.I):
                pending.append(
                    dict(
                        mark=mark,
                        reason="Recalculate related performance quantities before delivery",
                    )
                )
    if bound:
        raise ValueError("Missing air member for design comments " + str(sorted(bound)))
    return edits, pending


def compare_tables(before, after, targets, edits):
    """Reconcile every supported native value and retain missing coverage explicitly."""
    changed = {r["uid"]: r["after"] for r in edits}
    captured = {e["unique_id"]: e for e in after["elements"]}
    roles = defaultdict(dict)
    for uid, port in targets:
        e = captured[uid]
        existing = roles[e["role"]].get(e["mark"])
        if existing and existing["unique_id"] != uid and e.get("mark"):
            raise ValueError("Ambiguous schedule mark " + e["mark"])
        roles[e["role"]][e["mark"]] = e
    for uid, text in changed.items():
        if captured[uid]["comment"] != text:
            raise ValueError("Reopened comment differs from the proposed design text")
    expected = {t["id"]: t for t in before.get("air_tables", [])}
    counted, comments, pending = set(), set(), []
    for table in after.get("air_tables", []):
        previous = expected.pop(table["id"], None)
        if previous is None or previous.get("columns") != table.get("columns"):
            raise ValueError("Schedule identity or field layout changed")
        if "unavailable" in table:
            if "unavailable" not in previous:
                raise ValueError("Schedule no longer readable " + table["name"])
            pending.append(dict(schedule=table["name"], reason=table["unavailable"]))
            continue
        scope = roles[table["role"]]
        visible = Counter(r["mark"] for r in table["rows"] if r["mark"] in scope)
        old = {r["mark"] for r in previous["rows"] if r["mark"] in scope}
        if old - visible.keys() or any(n != 1 for n in visible.values()):
            raise ValueError(table["name"] + " / missing or repeated schedule rows")
        for row in table["rows"]:
            mark = row["mark"]
            if mark not in scope:
                continue
            e = scope[mark]
            uid = e["unique_id"]
            if "flow" in row and e["role"] in (
                "DuctTerminal",
                "DuctCurves",
                "FlexDuctCurves",
            ):
                duty = targets[uid, e["connectors"][0]["id"]] * 3.6
                verify_flow(mark, e.get("displayed_flow"), row["flow"], duty)
                counted.add(uid)
            if uid in changed and "comment" in row:
                if row["comment"] != changed[uid]:
                    raise ValueError(mark + " / stale displayed comment")
                comments.add(uid)
    if expected:
        raise ValueError("Missing native schedules")
    return dict(
        flow_cells=len(counted),
        comment_cells=len(comments),
        unverified_comments=sorted(
            captured[k]["mark"] for k in changed.keys() - comments
        ),
        unverified_terminal_rows=sorted(
            m for m, e in roles["DuctTerminal"].items() if e["unique_id"] not in counted
        ),
        pending=pending,
    )
