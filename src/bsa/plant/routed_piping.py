"""Compile project-authorised straight DX pairs and gravity drains for air handlers."""

import math
import re

from bsa.split_system import audit
from . import drain_hydraulics, drain_duties, gravity_branch
from .design_fields import fields, identity, vector
from .wenta import number


def section(line):
    fields(line, "mark tap_m nominal_mm bore_mm od_mm insulation_mm")
    identity(line["mark"])
    vector(line["tap_m"])
    for k in ("nominal_mm", "bore_mm", "od_mm", "insulation_mm"):
        number(line[k], k, positive=k != "insulation_mm")
    if not line["bore_mm"] < line["od_mm"]:
        raise ValueError("Check wall thickness at " + line["mark"])


def validate(tag, kind, group):
    pipe_names = ("C",) if kind == "drain" else ("L", "G")
    fields(
        group,
        "basis source target selection size runs_m access_m "
        + (
            "C boundary grade manning_n density_kg_m3 latent_j_kg cooling_kw_th"
            if kind == "drain"
            else "L G minimum_m maximum_m"
        ),
        "coil passage" if kind == "drain" else "passage",
    )
    if "passage" in group:
        ref = group["passage"]
        from . import service_passage

        service_passage.validate(ref)
    for k in ("source", "selection"):
        value = group[k]
        if not (
            isinstance(value, str)
            and value.strip()
            and value.isprintable()
            and (k != "selection" or len(value) <= 160)
        ):
            raise ValueError("Expected a service source and selection at " + tag)
    if group["basis"] not in ("assumption", "brief"):
        raise ValueError("Distinguish study assumptions from the brief")
    vector(group["size"], True)
    identity(group["target"])
    number(group["access_m"], "service access", positive=True)
    runs = group["runs_m"]
    if not isinstance(runs, list) or not runs:
        raise ValueError("Specify permitted runs for " + tag)
    for r in runs:
        number(r, "run", positive=True)
    if len(runs) != len(set(runs)):
        raise ValueError("Duplicate routing option at " + tag)
    for name in pipe_names:
        section(group[name])
    if kind == "drain":
        if group["boundary"] != "trapped_outlet_to_proposed_air_break":
            raise ValueError("Specify the drain boundary")
        for key in (
            "grade",
            "manning_n",
            "density_kg_m3",
            "latent_j_kg",
            "cooling_kw_th",
        ):
            number(group[key], key, positive=True)
        if not drain_hydraulics.MIN_GRADE <= group["grade"] < 1:
            raise ValueError("Check gravity design slope at " + tag)
        if not 0.007 <= group["manning_n"] <= 0.03:
            raise ValueError("Check drain roughness at " + tag)
        if "coil" in group:
            coil = group["coil"]
            fields(coil, "stream dry_air_kg_m3 entering_kg_kg leaving_kg_kg")
            if coil["stream"] != "all_supply":
                raise ValueError("Declare all supply traversing the coil at " + tag)
            for key in ("dry_air_kg_m3", "entering_kg_kg", "leaving_kg_kg"):
                number(coil[key], key, positive=key == "dry_air_kg_m3")
            if coil["entering_kg_kg"] <= coil["leaving_kg_kg"]:
                raise ValueError("Expected a dehumidifying design condition at " + tag)
    else:
        number(group["minimum_m"], "minimum length")
        number(group["maximum_m"], "maximum length", positive=True)
        if group["minimum_m"] > group["maximum_m"]:
            raise ValueError("Inverted refrigerant length limits")
    return pipe_names


def local(n, point):
    x, y, z = (p - v for p, v in zip(point, n["xyz"], strict=True))
    c, s = math.cos(n["angle"]), math.sin(n["angle"])
    return [x * c + y * s, y * c - x * s, z]


def port(n, p, line):
    a = local(n, p)
    reach = max(48, line["od_mm"] + 2 * line["insulation_mm"]) / 2000
    for axis in (0, 1):
        if abs(abs(a[axis]) - n["size"][axis] / 2) > 1e-6:
            continue
        if any(
            abs(a[j]) + reach > n["size"][j] / 2 + 1e-7 for j in range(3) if j != axis
        ):
            break
        face = [0.0, 0.0, 0.0]
        face[axis] = math.copysign(1.0, a[axis])
        return a, face, axis
    raise ValueError("Check the pipe collar at " + line["mark"])


def capacity(g, pipe):
    a, b = pipe["start"], pipe["end"]
    return gravity_branch.capacity(
        g["cooling_kw_th"],
        g["latent_j_kg"],
        g,
        math.dist(a[:2], b[:2]),
        a[2] - b[2],
        pipe["bore_mm"],
    )


def candidate(tag, n, kind, g, keys, run):
    drain = kind == "drain"
    if not drain and not g["minimum_m"] <= run <= g["maximum_m"]:
        raise ValueError("Outside the project refrigerant length limits")
    if run < 0.003:
        raise ValueError("Run below host modelling tolerance")
    c, s = math.cos(n["angle"]), math.sin(n["angle"])
    ports, pipes = [], {}
    unit = dict(
        kind="airbreak" if drain else "outdoor",
        size=g["size"],
        angle=n["angle"],
        floor=n["floor"],
        selection=g["selection"],
        pipe_ports=[],
        access_m=g["access_m"],
    )
    normal = None
    for key in keys:
        line = g[key]
        start = line["tap_m"]
        pos, face, axis = port(n, start, line)
        if normal is not None and face != normal:
            raise ValueError("Use a common connection face for the refrigerant pair")
        normal = face
        x, y, _ = normal
        dx, dy = x * c - y * s, y * c + x * s
        grade = g.get("grade", 0)
        end = [start[0] + run * dx, start[1] + run * dy, start[2] - run * grade]
        ports.append([key, pos, [x, y, -grade], line["nominal_mm"]])
        pipes[line["mark"]] = dict(
            a=tag,
            b=g["target"],
            floor=n["floor"],
            start=start,
            end=end,
            service=key,
            **{k: line[k] for k in ("nominal_mm", "bore_mm", "od_mm", "insulation_mm")},
        )
    mid = [sum(r["end"][i] for r in pipes.values()) / len(keys) for i in range(3)]
    depth = unit["size"][axis] / 2
    unit["xyz"] = [mid[0] + dx * depth, mid[1] + dy * depth, mid[2]]
    for key in keys:
        line = g[key]
        target = pipes[line["mark"]]["end"]
        pos, _, _ = port(unit, target, line)
        unit["pipe_ports"].append([key, pos, [-x, -y, grade], line["nominal_mm"]])
    if drain:
        capacity(g, pipes[g["C"]["mark"]])
    return unit, ports, pipes


class NoRoute(ValueError):
    """All permitted lengths failed. Budget exhaustion is a separate condition."""


def route(plan, spec, check, *, retained=None):
    if not isinstance(spec, dict) or not spec:
        raise ValueError("Expected service attachments keyed by air handler")
    marks = {identity(k) for k in (*plan["nodes"], *plan["ducts"])}
    sections = {}
    groups = []
    for tag, entries in sorted(spec.items()):
        fields(entries, "", "dx drain")
        if not entries or plan["nodes"].get(tag, {}).get("kind") != "AHU":
            raise ValueError("Unknown air handler or missing services at " + tag)
        for kind, g in sorted(entries.items()):
            keys = validate(tag, kind, g)
            for mark in (g["target"], *(g[k]["mark"] for k in keys)):
                if identity(mark) in marks:
                    raise ValueError("Repeated service mark " + mark)
                marks.add(identity(mark))
            for key in keys:
                line = g[key]
                size = (kind, line["nominal_mm"])
                dims = line["bore_mm"], line["od_mm"]
                if sections.setdefault(size, dims) != dims:
                    raise ValueError("Conflicting nominal pipe sections")
            groups.append((tag, kind, g, keys))

    if retained and set(retained) - {g["target"] for _, _, g, _ in groups}:
        raise ValueError("Protected service target removed")
    selected = {}
    attempts = []

    def select(i, equipment, pipes):
        if i == len(groups):
            return dict(equipment=equipment, pipes=pipes)
        tag, kind, g, keys = groups[i]
        target = g["target"]
        permitted = sorted(g["runs_m"])
        if retained and target in retained:
            if retained[target] not in permitted:
                raise ValueError("Protected service outside permitted runs " + target)
            permitted = [retained[target]]
        for run in permitted:
            if len(attempts) >= 4096:
                raise ValueError(
                    "Routing search budget exhausted. Review project options."
                )
            entry = dict(unit=tag, target=target, run_m=run)
            attempts.append(entry)
            try:
                unit, ports, lines = candidate(
                    tag, plan["nodes"][tag], kind, g, keys, run
                )
                devices = {**equipment, target: unit}
                runs = {**pipes, **lines}
                check(devices, runs)
            except ValueError as e:
                entry["reason"] = str(e)
                continue
            result = select(i + 1, devices, runs)
            if result:
                entry["chosen"] = True
                selected[target] = dict(unit=tag, kind=kind, run_m=run)
                plan["nodes"][tag].setdefault("pipe_ports", []).extend(ports)
                return result
            entry["reason"] = "Incompatible with the remaining service routes"
        return None

    found = select(0, {}, {})
    if not found:
        reasons = list(
            dict.fromkeys(
                v["target"] + " / " + v["reason"] for v in attempts if "reason" in v
            )
        )
        raise NoRoute("No feasible direct pipe layout. " + " | ".join(reasons[:10]))
    plan["services"] = found
    plan["service_design"] = dict(groups=spec, selected=selected, attempts=attempts)
    plan["source_pending"].append(
        dict(
            reason="Study routes only. Confirm rated equipment match, port locations, supports, refrigerant selection, oil return, charge, outdoor airflow, noise, trap, air break, downstream drainage and access.",
            targets=sorted(selected),
        )
    )
    return evaluate(plan, found["pipes"])


def moisture(plan, tag, g, air):
    """An explicit wet-coil operating point. Never equate this to capacity."""
    coil = g["coil"]
    q = plan["unit_m3h"][tag].get("S", 0)
    if air is not None:
        measured = sum(
            air[k]["q"]
            for k, line in plan["ducts"].items()
            if line["a"] == tag and line["system"] == "S"
        )
        if not abs(q - measured) < 0.01:
            raise ValueError("Reopened coil airflow differs at " + tag)
        q = measured
    duty = drain_duties.moisture_lph(
        tag,
        q,
        dict(
            dry_air_kg_m3=coil["dry_air_kg_m3"],
            removal_kg_kg=coil["entering_kg_kg"] - coil["leaving_kg_kg"],
            factor=1,
            liquid_kg_l=g["density_kg_m3"] / 1000,
        ),
    )
    latent_kw = duty * g["density_kg_m3"] * g["latent_j_kg"] / 3_600_000_000
    if not latent_kw <= g["cooling_kw_th"] + 1e-6:
        raise ValueError("Latent load alone exceeds the cooling duty at " + tag)
    return dict(supply_m3h=q, coil_lph=duty, latent_kw_th=latent_kw)


def evaluate(plan, observed, air=None):
    result = {}
    study = plan["service_design"]
    for target, entry in study["selected"].items():
        kind = entry["kind"]
        g = study["groups"][entry["unit"]][kind]
        if kind == "drain":
            mark = g["C"]["mark"]
            result[target] = dict(mark=mark, **capacity(g, observed[mark]))
            if "coil" in g:
                result[target].update(moisture(plan, entry["unit"], g, air))
            continue
        lengths = {}
        for key in ("L", "G"):
            mark = g[key]["mark"]
            pipe = observed[mark]
            length = math.dist(pipe["start"], pipe["end"])
            if not (
                g["minimum_m"] - 1e-6 <= length <= g["maximum_m"] + 1e-6
                and abs(length - entry["run_m"]) <= 1e-5
                and abs(pipe["start"][2] - pipe["end"][2]) <= 1e-5
            ):
                raise ValueError("Recheck refrigerant limits at " + mark)
            lengths[mark] = length
        result[target] = dict(lines_m=lengths, total_m=sum(lengths.values()))
    return result


def label(plan, line):
    text = f"SS {line['service']} / OD {line['od_mm']:g} mm"
    if line["service"] == "C":
        p = plan["pipe_checks"][line["b"]]
        if "coil_lph" in p:
            text += f" / Coil {p['coil_lph']:.2f} L/h"
        text += f" / Full latent {p['duty_lph']:.2f} L/h"
    return text


def schedule(plan, tags, tables):
    """Require actual posted millimetres in the saved schedule, including copper fractions."""
    from .service_topology import PIPE_TYPES

    def displayed(text):
        match = re.fullmatch(r"\s*([0-9]+(?:[.,][0-9]{1,2})?)\s*(?:mm)?\s*", text or "")
        if not match:
            raise ValueError("Unexpected pipe schedule units or format")
        return float(match[1].replace(",", "."))

    pipes = plan["services"]["pipes"]
    matches = [
        t
        for t in tables
        if t["name"]
        == (
            "Split systems - Pipe schedule"
            if any(p["service"] != "C" for p in pipes.values())
            else "Air handlers - Condensate schedule"
        )
    ]
    if (
        len(matches) != 1
        or "unavailable" in matches[0]
        or not all(matches[0].get(v + "_mm") for v in ("length", "diameter"))
    ):
        raise ValueError("Check visible pipe schedule in mm")
    rows = matches[0]["rows"]
    if len(rows) != len(pipes) or {r["mark"] for r in rows} != pipes.keys():
        raise ValueError("Missing or duplicate pipe schedule row")
    for row in rows:
        mark = row["mark"]
        line = pipes[mark]
        obj = tags[mark]
        if (
            row.get("service") != PIPE_TYPES[line["service"]]
            or row.get("comment") != label(plan, line)
            or row["comment"] != obj["comment"]
            or not abs(displayed(row.get("diameter")) - line["nominal_mm"]) <= 0.00501
            or not abs(displayed(row.get("length")) - obj["length_m"] * 1000) <= 0.00501
            or any(
                not abs(obj.get(key, -1) - line[key]) <= 0.001
                for key in ("bore_mm", "od_mm")
            )
        ):
            raise ValueError("Native pipe section or schedule changed on " + mark)


def verify(plan, receipt):
    items = audit.trace(plan, receipt)
    return dict(
        routes=evaluate(plan, items, receipt["items"]),
        pipes=len(plan["services"]["pipes"]),
        equipment=len(plan["services"]["equipment"]),
        scope="Reopened direct lines and gravity capacity. Site and manufacturer evidence outstanding.",
    )
