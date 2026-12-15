"""Editable schedule notes for a checked supply route and its remaining uncertainties."""

import math
from .air_floor_duties import summary


def quantity(n, noun):
    return f"{n} {noun}" + ("" if n == 1 else "s")


def section(work, order, record):
    if record["status"] != "pass":
        raise ValueError("Do not annotate a failed duty change")
    sheet = work["groups"][0]["sheet"]
    evidence = summary(record, None)
    term = next(r for r in record["duties"] if r["member"] == record["path"][0])
    lines = {}

    def note(key, text, heading=False):
        if not text or len(text) > 90 or len(text.splitlines()) != 1:
            raise ValueError("Supply duty line exceeds schedule note area")
        lines[key] = dict(text=text, heading=heading)

    def duty(label, a, b):
        return (
            f"{label}    {b:.2f} L/s"
            if abs(b - a) <= order["flow_tolerance_l_s"]
            else f"{label}    {a:.2f} to {b:.2f} L/s"
        )

    note("title", "Supply air check", True)
    note(
        "terminal",
        duty(
            f"Outlet {term['mark']}   /   T {term['member']}",
            term["before_l_s"],
            term["observed_l_s"],
        ),
    )
    if evidence["upstream"]:
        r = evidence["upstream"]
        note(
            "source",
            duty(
                f"Equipment {r['equipment']}   /   Port {r['outlet']}",
                r["before_l_s"],
                r["after_l_s"],
            ),
        )
        note(
            "scope",
            "Path to unit    "
            + "    /    ".join(
                quantity(r[k + "s"], k) for k in ("duct", "connection", "junction")
            ),
        )
        system = record["upstream"].get("system")
        if (
            system
            and system.get("well_connected")
            and not system["multiple_networks"]
            and system.get("critical_pa", 0) > 0
        ):
            note(
                "pressure",
                f"Revit system critical path    {system['critical_pa']:.2f} Pa    /    Check fan duty separately",
            )
        else:
            note(
                "pressure",
                "System critical pressure remains unverified. Check fan duty separately.",
            )
    else:
        note(
            "scope",
            "Floor check    "
            + quantity(evidence["checked_ducts"], "duct")
            + "    /    "
            + quantity(evidence["junctions_checked"], "junction"),
        )
        note("boundary", "Trace to the equipment outlet remains unverified.")
    note("limits", "Items for review", True)
    if evidence["upstream"] and evidence["upstream"].get("inclined_joints"):
        note(
            "fit",
            f"Check {r['inclined_joints']} inclined round joints    /    "
            f"Rim offset bound {math.ceil(1000 * r['max_rim_mm']) / 1000:.3f} mm    /    Limit {r['rim_limit_mm']:g} mm",
        )
    if evidence["existing_unverified"]:
        note(
            "zeros",
            "Existing zero flow    "
            + quantity(evidence["existing_zero_ducts"], "duct")
            + "    /    "
            + quantity(evidence["existing_zero_terminals"], "terminal"),
        )
        missing = (
            evidence["existing_unverified"]
            - evidence["existing_zero_ducts"]
            - evidence["existing_zero_terminals"]
        )
        if missing:
            note(
                "unknown",
                "Missing flow values    " + quantity(missing, "scheduled member"),
            )
        note("check", "Confirm which branches should operate before balancing.")
    note(
        "field", "Values are model duties. Verify installed flow and pressure on site."
    )
    return dict(sheet=sheet, lines=lines, order=list(lines))


def capture(sheets, work, prior):
    block = work["duty_block"]
    [page] = [s for s in sheets if s["number"] == block["sheet"]]
    entries = {}
    for key, line in block["lines"].items():
        [seen] = [
            row for row in page["duty_notes"] if row["text"].strip() == line["text"]
        ]
        if key in prior and seen["uid"] != prior[key]["uid"]:
            raise ValueError("Replaced original supply duty note " + key)
        entries[key] = seen
    if len(entries) != len(page["duty_notes"]) or not prior.keys() <= entries.keys():
        raise ValueError("Unexpected or missing air duty note")
    return entries
