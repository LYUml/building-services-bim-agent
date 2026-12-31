"""Project drain sizing envelopes on isolated, single-source sanitary runs."""

from collections import Counter
import math
import re

from . import drain_hydraulics, continuity, wenta
from ._drain_fields import DRAIN_SCHEDULE


def _name(text):
    return isinstance(text, str) and text and text.strip() == text


def _exact(data, keys, subject):
    if not isinstance(data, dict) or set(data) != set(keys.split()):
        raise ValueError("Check fields for " + subject)


def estimate(row, duties):
    """Track entering dry-air mass where the project author explicitly declares the coil."""
    mark = row["source"]
    basis = row["load"]
    if not isinstance(basis, dict):
        raise ValueError("Declare a load or an explicit evidence gap on " + mark)
    if "pending" in basis:
        _exact(basis, "pending", mark)
        if not _name(basis["pending"]):
            raise ValueError("Explain missing duty on " + mark)
        return None
    if "estimated_lph" in basis:
        _exact(basis, "estimated_lph", mark)
        return wenta.number(basis["estimated_lph"], mark + " load", positive=True)
    _exact(basis, "intake dry_air_kg_m3 removal_kg_kg liquid_kg_l factor", mark)
    name = basis["intake"]
    if not _name(name) or name not in duties:
        raise ValueError(mark + " / missing coil intake duty")
    inlet = duties[name]
    if inlet["service"] != "intake" or inlet["equipment"] != mark:
        raise ValueError(mark + " / coil must use its own intake")
    return moisture_lph(mark, inlet["flow_lps"] * 3.6, basis)


def moisture_lph(mark, flow_m3h, basis):
    """Dry-air mass times humidity-ratio drop at the declared airflow station."""
    for key in ("dry_air_kg_m3", "removal_kg_kg", "liquid_kg_l", "factor"):
        wenta.number(basis[key], mark + " " + key, positive=True)
    if basis["factor"] < 1:
        raise ValueError(mark + " / invalid condensate reserve")
    return wenta.number(
        wenta.number(flow_m3h, mark + " coil flow", positive=True)
        * basis["dry_air_kg_m3"]
        * basis["removal_kg_kg"]
        * basis["factor"]
        / basis["liquid_kg_l"],
        mark + " estimate",
        positive=True,
    )


def validate(cfg, duties):
    _exact(cfg, "basis branches", "gravity drainage")
    if (
        not _name(cfg["basis"])
        or not isinstance(cfg["branches"], list)
        or not cfg["branches"]
    ):
        raise ValueError("Declare project drain basis and branches")
    sources = {}
    receivers = set()
    for row in cfg["branches"]:
        _exact(
            row,
            "source receiver nominal_mm bore_mm manning_n minimum_grade test_lph load reference",
            "drain branch",
        )
        mark = row["source"]
        if (
            not all(_name(row[k]) for k in ("source", "receiver", "reference"))
            or mark in sources
            or row["receiver"] in receivers
        ):
            raise ValueError("Unique drain sources, receivers and evidence required")
        for k in ("nominal_mm", "bore_mm", "manning_n", "minimum_grade", "test_lph"):
            wenta.number(row[k], mark + " " + k, positive=True)
        if (
            row["bore_mm"] > row["nominal_mm"]
            or not 0.007 <= row["manning_n"] <= 0.03
            or not drain_hydraulics.MIN_GRADE <= row["minimum_grade"] < 1
        ):
            raise ValueError(mark + " / check pipe bore, grade and roughness")
        peak = estimate(row, duties)
        sources[mark] = dict(
            **row, estimate_lph=peak, sizing_lph=max(row["test_lph"], peak or 0)
        )
        receivers.add(row["receiver"])
    if set(sources) & receivers:
        raise ValueError("Coupled drainage branches require separate analysis")
    return sources


def _match(value, expected, tag):
    if (
        type(value) not in (float, int)
        or not value > 0
        or not math.isclose(value * 1000, expected, rel_tol=0, abs_tol=0.0005)
    ):
        raise ValueError(
            f"{tag} / {value} m3/h differs from sizing flow {expected} L/h"
        )


def _check_schedule(capture, targets):
    (table,) = capture["drain_tables"]
    if (
        "unavailable" in table
        or table.get("unit") != "L/h"
        or table["name"] != DRAIN_SCHEDULE
        or Counter(r["mark"] for r in table["rows"]) != Counter(targets.keys())
    ):
        raise ValueError("Missing or duplicate native drain schedule rows")
    for row in table["rows"]:
        tag = row["mark"]
        text = row["flow"].strip().replace(",", ".")
        if (
            not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", text)
            or not float(text) > 0
            or abs(float(text) - targets[tag]["sizing_lph"]) > 0.000501
        ):
            raise ValueError(tag + " / check displayed drain sizing flow")
    return table["id"]


def plan(capture, cfg, duties, *, observed, warnings=()):
    """A system name is a search hint. Match every endpoint, connector and segment."""
    targets = validate(cfg, duties)
    items = {e["id"]: e for e in capture["elements"]}
    marks = Counter(e["mark"] for e in items.values())
    graph = continuity.inspect(capture["elements"], warnings)["condensate"]
    routes = graph["routes"]
    if (
        capture["link_instances"]
        or graph["pending"]
        or graph["faults"]
        or graph["ambiguous_ports"]
        or graph["untraced_ports"]
        or Counter(r["source"]["mark"] for r in routes) != Counter(targets.keys())
        or len({r["system"] for r in routes}) != len(routes)
    ):
        raise ValueError(
            "Need full named gravity runs. Check the physical paths and local falls"
        )
    if observed and graph["warning_leads"]:
        raise ValueError("Revit still reports drainage warnings")
    records = []
    totals = {s["id"]: s for s in capture["pipe_systems"]}
    for r in sorted(routes, key=lambda item: item["source"]["mark"]):
        tag = r["source"]["mark"]
        row = targets[tag]
        equip = items[r["source"]["element"]]
        receiver = items[r["receiver"]["element"]]
        if (
            marks[tag] != 1
            or marks[row["receiver"]] != 1
            or receiver["role"] != "PlumbingFixtures"
            or receiver["mark"] != row["receiver"]
            or equip["pinned"]
            or equip["grouped"]
        ):
            raise ValueError(tag + " / ambiguous endpoints or inaccessible equipment")
        system = None
        ports = []
        pipes = []
        demand = row["sizing_lph"]
        for node in [r["source"], *r["segments"], r["receiver"]]:
            e = items[node["element"]]
            if e["role"] == "PipeCurves":
                if abs(e["diameter_mm"] - row["nominal_mm"]) > 0.01:
                    raise ValueError(tag + " / pipe nominal differs")
                if observed:
                    _match(e.get("flow_m3h"), demand, e["mark"] + " pipe")
                pipes.append(e["mark"])
            for pin in [node["port"]] + (
                [node["exit_port"]] if "exit_port" in node else []
            ):
                (p,) = [t for t in e["connectors"] if t["id"] == pin]
                if system is None:
                    system = p.get("system_id")
                if (
                    not system
                    or p["system_id"] != system
                    or p.get("classification") != "Sanitary"
                    or p["shape"] != "Round"
                    or abs((p.get("diameter_mm") or 0) - row["nominal_mm"]) > 0.01
                    or p.get("direction") not in ("In", "Out")
                ):
                    raise ValueError(
                        tag
                        + " / need a single sanitary gravity branch with matching round ports"
                    )
                if e is equip:
                    if p["flow_configuration"] not in ("Calculated", "Preset"):
                        raise ValueError(tag + " / preserve foreign controls")
                    if observed:
                        if p["flow_configuration"] != "Preset":
                            raise ValueError(
                                tag + " / sizing flow not applied at outlet"
                            )
                        _match(p.get("assigned_flow_m3h"), demand, tag + " assignment")
                elif e is receiver and p["flow_configuration"] != "Calculated":
                    raise ValueError(
                        tag + " / receiver must calculate the arriving flow"
                    )
                if observed:
                    _match(p.get("flow_m3h"), demand, e["mark"] + " connector")
                ports.append(
                    dict(uid=e["unique_id"], id=pin, flow_m3h=p.get("flow_m3h"))
                )
        grade = r["minimum_gradient"]
        if grade is None or grade + 1e-8 < row["minimum_grade"]:
            raise ValueError(tag + " / local fall does not meet the stated minimum")
        # Keep the requested grade for the capacity check even on steeper routes.
        capacity = drain_hydraulics.half_full_lph(
            row["bore_mm"] / 1000, row["minimum_grade"], row["manning_n"]
        )
        total = totals.get(system, {})
        available = total.get("m3h") is not None
        if observed and available:
            _match(total["m3h"], demand, r["system"])
        records.append(
            dict(
                **row,
                uid=equip["unique_id"],
                system=r["system"],
                system_id=system,
                system_result=total,
                system_available=available,
                minimum_actual=grade,
                drop_m=r["net_drop_m"],
                ports=ports,
                pipes=pipes,
                capacity_lph=capacity,
                capacity_ok=math.isfinite(capacity) and capacity >= demand,
            )
        )
    if sum(len(r["ports"]) for r in records) != graph["named_ports"]:
        raise ValueError("Partial drain inventory")
    return dict(
        basis=cfg["basis"],
        observed=observed,
        branches=records,
        schedule_id=_check_schedule(capture, targets) if observed else None,
        sufficient=all(r["capacity_ok"] for r in records),
        missing_loads=[r["source"] for r in records if r["estimate_lph"] is None],
        unavailable_totals=[r["system"] for r in records if not r["system_available"]],
        scope="Sizing flows include the project test duty. Check missing loads, intermittent discharge, traps, lift, fittings, vents, air gaps, icing and downstream drainage separately.",
    )


def verified_changes(before, after, planned, live, schedule_id):
    """Authorize just the independently checked pipe quantities for inventory comparison."""
    if (
        not live["observed"]
        or planned["observed"]
        or not live["sufficient"]
        or schedule_id != live["schedule_id"]
        or before["pipe_tables"] != after["pipe_tables"]
    ):
        raise ValueError(
            "Drain status, table identity or previous pipe schedule changed"
        )
    ports = set()
    sources = set()
    for old, new in zip(planned["branches"], live["branches"], strict=True):
        if any(
            old[k] != new[k]
            for k in (
                "source",
                "receiver",
                "uid",
                "system",
                "system_id",
                "sizing_lph",
                "pipes",
            )
        ):
            raise ValueError("Changed drainage route")
        keys = [(p["uid"], p["id"]) for p in new["ports"]]
        if keys != [(p["uid"], p["id"]) for p in old["ports"]]:
            raise ValueError("Changed drain joints")
        sources.add(keys[0])
        ports.update(keys)
    view = dict(id=schedule_id, name=DRAIN_SCHEDULE, kind="Schedule")
    if view not in after["views"] or (
        before.get("drain_tables") and view not in before["views"]
    ):
        raise ValueError("Drain sizing schedule identity changed")
    return dict(
        ports=ports,
        sources=sources,
        new_view=view if not before.get("drain_tables") else None,
    )
