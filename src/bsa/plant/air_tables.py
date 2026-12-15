"""Cross-check native schedule cells against source quantities and element parameters."""

from collections import Counter, defaultdict
import re

from . import air_readback
from .continuity import DUTY_TOLERANCE

FLOW = re.compile(r"(?<![\w.,+\-/])([0-9]+(?:\.[0-9]+)?)\s*(L/s|m[3³]/h)\b", re.I)
PROTECTED = re.compile(
    r"\b(?:measured|rated|commissioned|field|maximum|minimum|nominal|limit|test|actual|min|max)\b|实测|现场|额定|极限",
    re.I,
)


def verify_flow(mark, display, text, target, fmt=None):
    try:
        raw = air_readback.parameter(display, target)
        air_readback.check_text(text, fmt, raw)
        if fmt is None and display["text"] != text:
            raise ValueError("unverified schedule override")
    except ValueError as error:
        raise ValueError(
            f"{mark} / schedule cell {text!r}, parameter {display}, target {target:g} m3/h / {error}"
        ) from error


def terminal_branches(plan):
    """Resolve each air terminal to its sole incident duct, independent of marks."""
    incident = defaultdict(list)
    for key, d in plan["ducts"].items():
        for side in ("a", "b"):
            incident[d[side]].append(key)
    branches = {}
    for mark, node in plan["nodes"].items():
        if node["kind"] == "terminal":
            if len(incident[mark]) != 1:
                raise ValueError("Missing or ambiguous design branch at " + mark)
            branches[mark] = incident[mark][0]
    return branches


def verify_issue(plan, receipt):
    """BSA authors one complete itemized schedule for terminals and one for ducts."""
    terminals = {k: plan["ducts"][d]["q"] for k, d in terminal_branches(plan).items()}
    expected = {
        "DuctCurves": {k: d["q"] for k, d in plan["ducts"].items()},
        "DuctTerminal": terminals,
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
                mark,
                receipt["items"][mark].get("displayed_flow"),
                rows[mark][0],
                q,
                tables[0].get("flow_format"),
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


PRESSURE = re.compile(r"\bloaded (supply|extract) ([0-9]+(?:\.[0-9]+)?) Pa\b", re.I)


def pressure_text(text, unit):
    """Only the two explicitly designated loaded design pressure fields."""

    def update(match):
        name = "S" if match[1].lower() == "supply" else "E"
        decimals = len(match[2].partition(".")[2])
        value = unit["sides"][name]["loaded_pa"]
        return f"loaded {match[1]} {value:.{decimals}f} Pa"

    if sorted(m[1].lower() for m in PRESSURE.finditer(text)) != [
        "extract",
        "supply",
    ] or PROTECTED.search(text):
        raise ValueError("Expected a unique pair of loaded design pressures")
    return PRESSURE.sub(update, text)


def comment_changes(capture, plan, bindings, *, pressure=None):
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
        checked = pressure and mark in pressure["equipment"] and PRESSURE.search(text)
        if checked:
            replacement = pressure_text(replacement, pressure["equipment"][mark])
        if (changed or checked) and replacement != text:
            edits.append(dict(mark=mark, uid=uid, before=text, after=replacement))
            remaining = PRESSURE.sub("", text) if checked else text
            if re.search(r"\b(?:Pa|kPa|W|kW|dB[A-Z]?)\b", remaining, re.I):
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
                verify_flow(
                    mark,
                    e.get("displayed_flow"),
                    row["flow"],
                    duty,
                    table.get("flow_format"),
                )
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
