"""Reconcile visible design airflow independently of schedule or family names."""

from collections import Counter, defaultdict
import math
import re

from .continuity import AIR, DUTY_TOLERANCE

ROLES = {"DuctTerminal": 1, "DuctCurves": 2, "FlexDuctCurves": 2}
FACTORS = {
    "l/s": 3.6,
    "l/min": 0.06,
    "lps": 3.6,
    "m3/h": 1.0,
    "m3/s": 3600.0,
    "m3/min": 60.0,
    "cfm": 60 * 0.3048**3,
    "ft3/min": 60 * 0.3048**3,
}


class Unreadable(ValueError):
    """The original display format or number cannot be established."""


def positive(x):
    return type(x) in (float, int) and math.isfinite(x) and x > 0


def displayed(text, fmt=None):
    """Return m³/h and half the displayed increment. Never guess a unit."""
    if not isinstance(text, str):
        raise Unreadable("missing cell")
    cell = text.strip().lower().replace("³", "3")
    match = re.fullmatch(r"([0-9][0-9.,\s]*?)\s*([a-z][a-z0-9/]*)?", cell)
    if not match:
        raise Unreadable("unsupported airflow text")
    number, suffix = match.groups()
    if suffix and suffix not in FACTORS:
        raise Unreadable("unknown airflow units")
    if fmt is None:
        if not suffix or not re.fullmatch(r"[0-9]+(?:[.,][0-9]+)?", number):
            raise Unreadable("missing flow format")
        factor = FACTORS[suffix]
        number = number.replace(",", ".")
        step = 10.0 ** -len(number.partition(".")[2])
    else:
        factor, step = fmt.get("factor_m3h"), fmt.get("step")
        decimal = {"Comma": ",", "Dot": "."}.get(fmt.get("decimal"))
        if not decimal or not positive(factor) or not positive(step):
            raise Unreadable("invalid flow format")
        if suffix and not math.isclose(FACTORS[suffix], factor, rel_tol=1e-8):
            raise ValueError("cell unit differs from field format")
        whole, sep, fraction = number.partition(decimal)
        if not whole.isdecimal():
            if not fmt.get("grouped") or not re.fullmatch(
                r"[0-9]{1,3}([.,\s])[0-9]{3}(?:\1[0-9]{3})*", whole
            ):
                raise Unreadable("ambiguous grouping")
            whole = re.sub(r"[.,\s]", "", whole)
        if sep and not fraction.isdecimal():
            raise Unreadable("ambiguous decimal")
        number = whole + ("." + fraction if sep else "")
    value = float(number) * factor
    half = step * factor / 2
    if not positive(value) or not positive(half):
        raise ValueError("zero or invalid displayed airflow")
    ticks = value / half / 2
    if not math.isfinite(ticks) or abs(ticks - round(ticks)) > 1e-6:
        raise ValueError("displayed number off field increment")
    return value, half


def check_text(text, fmt, m3h):
    value, tol = displayed(text, fmt)
    if not positive(m3h) or abs(value - m3h) > tol + 1e-7:
        raise ValueError("display differs from model airflow")
    return value


def parameter(display, target):
    if (
        not isinstance(display, dict)
        or display.get("m3h") is None
        or not positive(target)
    ):
        raise Unreadable("missing flow parameter or duty")
    raw = display.get("m3h")
    if not positive(raw) or abs(raw - target) > DUTY_TOLERANCE:
        raise ValueError("flow parameter differs from duty")
    check_text(display.get("text"), display.get("format"), raw)
    return raw


def inspect(capture):
    """Cover each terminal and duct and every matching visible native flow row."""
    faults, holds, checked = [], [], []
    elements = [e for e in capture["elements"] if e["role"] in ROLES]
    owners = defaultdict(list)
    for e in elements:
        owners[e["role"], e.get("mark")].append(e)
    cells = defaultdict(list)
    for table in capture.get("air_tables", []):
        if table["role"] in ROLES and "flow" in table.get("columns", {}):
            for row in table["rows"]:
                cells[table["role"], row["mark"]].append(
                    dict(
                        schedule=table["id"], row=row.get("index"), text=row.get("flow")
                    )
                )
    raw = {}
    for (role, mark), items in owners.items():
        if not mark or len(items) != 1:
            holds.append(
                dict(
                    role=role,
                    mark=mark,
                    ids=[e["id"] for e in items],
                    reason="missing or ambiguous mark",
                )
            )
            continue
        e = items[0]
        flows = [c.get("flow_m3h") for c in e["connectors"] if c["domain"] == AIR]
        where = dict(
            id=e["id"],
            mark=mark,
            role=role,
            ports_m3h=flows,
            parameter=e.get("displayed_flow"),
            cells=cells.get((role, mark), []),
        )
        try:
            if len(flows) != ROLES[role] or None in flows:
                raise Unreadable("missing or ambiguous air duty")
            if (
                not all(map(positive, flows))
                or max(flows) - min(flows) > DUTY_TOLERANCE
            ):
                raise ValueError("zero or inconsistent port flow")
            value = parameter(e.get("displayed_flow"), flows[0])
            if any(abs(value - q) > DUTY_TOLERANCE for q in flows):
                raise ValueError("flow parameter differs from port")
            raw[role, mark] = value
        except ValueError as exc:
            (holds if isinstance(exc, Unreadable) else faults).append(
                dict(where, reason=str(exc))
            )
    for table in capture.get("air_tables", []):
        role = table["role"]
        if role not in ROLES:
            continue
        scope = dict(schedule=table["id"], role=role, name=table.get("name"))
        if "unavailable" in table:
            holds.append(dict(scope, reason=table["unavailable"]))
            continue
        if "flow" not in table.get("columns", {}):
            continue
        count = Counter(row["mark"] for row in table["rows"])
        for row in table["rows"]:
            key = role, row["mark"]
            if key not in raw:
                continue
            uid = owners[key][0]["id"]
            where = dict(
                scope,
                id=uid,
                mark=key[1],
                row=row.get("index"),
                text=row.get("flow"),
                m3h=raw[key],
            )
            if count[key[1]] != 1:
                holds.append(dict(where, reason="ambiguous rows in schedule"))
                continue
            try:
                value = check_text(row.get("flow"), table.get("flow_format"), raw[key])
                checked.append(dict(where, display_m3h=value))
            except ValueError as exc:
                (holds if isinstance(exc, Unreadable) else faults).append(
                    dict(where, reason=str(exc))
                )
    for role, mark in sorted(raw.keys() - cells.keys()):
        holds.append(
            dict(
                role=role,
                mark=mark,
                id=owners[role, mark][0]["id"],
                reason="missing visible flow row",
            )
        )
    return dict(
        elements=len(elements),
        parameters_checked=len(raw),
        verified_cells=checked,
        faults=faults,
        pending=holds,
        scope="Terminal and duct port flows, built-in parameters and matching itemized cells. Review zero duties against scope. Excludes equipment, free text, design intent and field results.",
    )
