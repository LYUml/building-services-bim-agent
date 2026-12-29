"""Reconcile Revit's calculated critical sections with the actual reviewed supply path."""
from collections import defaultdict
import math

from .air_checks import finite


def critical_sections(case, data):
    pending = dict(status="pending", critical_drop_pa=None, critical_terminals=[])
    evidence = data.get("pressure", {})
    air = evidence.get("air",{})
    if case["network_status"] != "pass" or any(not finite(air.get(k)) or air[k] <= 0 for k in ("density_kg_m3","viscosity_pa_s")):
        return dict(**pending, reason="infeasible_path_or_missing_native_pressure_basis")
    terminals = {e["id"] for e in data["elements"] if e["category"] == "OST_DuctTerminal"}
    paths = {row["components"][-1]:row["evidence"]["ports"] for row in case["findings"]
             if row["check"] == "physical_path" and row["status"] == "pass"}
    groups = defaultdict(dict)
    for mark, stations in case["stations"].items():
        discharge = stations["discharge"]
        groups[discharge["element"], discharge["port"]][stations["terminal"]["element"]] = mark
    reports = []
    for (owner, port), expected in groups.items():
        matched = []
        for system in evidence.get("systems",[]):
            sections = system.get("sections",[])
            ids = {eid for section in sections for eid in section["ids"]}
            if owner in ids and ids & terminals == set(expected):
                matched.append(system)
        if len(matched) != 1:
            return dict(**pending, reason="native_system_scope_does_not_match_reviewed_discharge", equipment=owner)
        system = matched[0]
        source = case["stations"][next(iter(expected.values()))]["supply"]
        observed_ids = next(set(n["element_ids"]) for n in case["scoped_networks"] if n["source"] == source)
        if not all(set(s["ids"]) <= observed_ids for s in system["sections"]):
            return dict(**pending, reason="native_pressure_system_crosses_declared_boundary", system=system["id"])
        numbers = system["critical_numbers"]
        sections = {s["number"]:s for s in system["sections"]}
        if (system.get("unavailable") or system["calculation"] != "All" or not system["well_connected"]
                or system["multiple_networks"] or not numbers or not set(numbers) <= sections.keys()
                or len(set(numbers)) != len(numbers)):
            return dict(**pending, reason="native_system_calculation_or_critical_sections_unavailable",system=system["id"])
        last = set(sections[numbers[-1]]["ids"]) & expected.keys()
        if len(last) != 1:
            return dict(**pending, reason="ambiguous_critical_terminal", system=system["id"])
        mark = expected[last.pop()]
        route = paths[mark]
        idx = next(i for i,p in enumerate(route) if (p["element"],p["port"]) == (owner,port))
        physical = route[idx:]
        critical = [sections[n] for n in numbers]
        supported_ids = {e for s in critical for e in s["ids"]}
        # Tapped ducts can span several sections. A section can include a takeoff
        # passed on the way to a different outlet; sum each numbered section once.
        if (len(physical)<2 or not {p["element"] for p in physical[:2]} <= set(critical[0]["ids"])
                or not {p["element"] for p in physical} <= supported_ids
                or abs(critical[0]["flow_l_s"]-physical[0]["flow_l_s"])>.01
                or abs(critical[-1]["flow_l_s"]-physical[-1]["flow_l_s"])>.01):
            return dict(**pending, reason="critical_sections_or_duties_do_not_match_reopened_ports", system=system["id"])
        if any(not finite(s["total_loss_pa"]) for s in critical) or not finite(system["critical_pa"]):
            return dict(**pending, reason="missing_section_pressure", system=system["id"])
        total = sum(s["total_loss_pa"] for s in critical)
        if total <= 0 or not math.isclose(total,system["critical_pa"],abs_tol=.001,rel_tol=1e-6):
            return dict(**pending, reason="section_sum_does_not_confirm_native_pressure", system=system["id"])
        reports.append(dict(system=system["id"], uid=system["uid"], terminal=mark, discharge=[owner,port],
                            critical_sections=critical, sum_pa=total, native_critical_pa=system["critical_pa"]))
    if not reports:
        return dict(**pending, reason="no_native_pressure_sections")
    maximum = max(r["sum_pa"] for r in reports)
    return dict(status="pass", critical_drop_pa=maximum,
                critical_terminals=[r["terminal"] for r in reports if r["sum_pa"] == maximum],
                method="Revit "+data["application"]+" native critical sections", datum="section total pressure loss",
                boundary_conditions="All system calculations; captured air density and dynamic viscosity",
                air=air, systems=reports,
                scope="Model-calculated downstream critical sections including terminal losses. Product performance and upstream plant pressure require separate evidence.")
