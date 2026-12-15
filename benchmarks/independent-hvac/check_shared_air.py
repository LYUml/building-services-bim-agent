"""Read-only verification of two shared outdoor-air issues from the known KIT IFC."""

from collections import Counter
import json
import math
from pathlib import Path
import sys

import ezdxf
import ifcopenshell
import ifcopenshell.geom as geo
import ifcopenshell.util.element as element
import ifcopenshell.util.shape as shape
import networkx as nx
from pypdf import PdfReader

from check_program import read, require, sha
from check_pressure import physical, reference

SOURCE = "cfb2124497b25d9a72101075e84be0feb44ff669cb1bd3251be11efebeea945c"


def office_level(model, cfg, report_text=None):
    """Check this development export separately using its declared gross quantities."""
    policy = cfg["storey"]
    levels = model.by_type("IfcBuildingStorey")
    if isinstance(policy, str):
        return next(o for o in levels if o.Name == policy)
    require(
        cfg["match"] == "first_word"
        and cfg["uses"] == {"Buero": "OFFICE"}
        and policy["rule"] == "largest_selected_area",
        "office area study",
    )
    entrance = model.by_guid(policy["entrance_guid"])
    require(entrance in levels, "office entrance")
    choices = []
    for level in levels:
        rooms = [o for o in element.get_decomposition(level) if o.is_a("IfcSpace")]
        compared = level.Elevation >= entrance.Elevation
        gross = []
        if compared:
            for room in rooms:
                word = room.LongName.split()[0]
                if word in cfg["uses"]:
                    gross.append(
                        element.get_psets(room, qtos_only=True)["BaseQuantities"][
                            "GrossFloorArea"
                        ]
                    )
                else:
                    require(
                        word in cfg["exclude"],
                        "unresolved source room " + room.GlobalId,
                    )
        total = round(math.fsum(gross), 6)
        if gross:
            choices.append((-total, level.Elevation, level.GlobalId))
        if report_text is not None:
            label = (
                f"F{level.id()} {level.GlobalId} {level.Elevation:.3f} {len(rooms)} "
            )
            label += f"{len(gross)} {total:.6f}" if compared else "- -"
            require(report_text.count(label) == 1, "area table " + level.GlobalId)
    selected = model.by_guid(min(choices)[2])
    if report_text is not None:
        require(
            f"Entrance F{entrance.id()} / Evidence brief / Selected F{selected.id()}"
            in report_text,
            "winning office level",
        )
    return selected


def occupants(path, b, report_text=None):
    require(sha(path) == SOURCE, "development IFC")
    model = ifcopenshell.open(path)
    settings = geo.settings()
    settings.set(settings.USE_WORLD_COORDS, True)

    def box(o):
        form = geo.create_shape(settings, o)
        lo, hi = shape.get_bbox(shape.get_vertices(form.geometry))
        return [
            (round(float(a), 6), round(float(c), 6))
            for a, c in zip(lo, hi, strict=True)
        ]

    level = office_level(model, b["ifc"]["scope"], report_text)
    result = {}
    for space in element.get_decomposition(level):
        if not space.is_a("IfcSpace") or not space.LongName.startswith("Buero"):
            continue
        bounds = box(space)
        dx, dy, h = [c - a for a, c in bounds]
        require(abs(h - 2.7) < 1e-6 and abs(dy - 4.4) < 1e-6, "unrecognised geometry")
        shell = glazing = 0
        for rel in space.BoundedBy:
            if (
                rel.InternalOrExternalBoundary != "EXTERNAL"
                or rel.PhysicalOrVirtualBoundary != "PHYSICAL"
            ):
                continue
            obj = rel.RelatedBuildingElement
            (x, X), (y, Y), (z, Z) = box(obj)
            if obj.is_a("IfcWall"):
                shell += h * (dx if X - x > Y - y else dy)
            elif obj.is_a("IfcWindow"):
                glazing += max(X - x, Y - y) * (Z - z)
        key = "a" + str(space.id())
        area = dx * dy
        people = (
            b["room_program"]["rooms"].get(key, {}).get("people", math.ceil(area / 12))
        )
        outdoor = people * 5 + area * 0.3
        leak = area * h * 0.7 / 3600 * 1.2
        conductance = 0.55 * (shell - glazing) + glazing * 1.6 + 1006 * leak
        result[space.Name] = dict(
            id=key,
            bounds=bounds,
            people=people,
            outdoor_lps=outdoor,
            sensible_w=9 * conductance + 11 * area + 86 * glazing + people * 70,
            latent_w=leak * 1e4 + 45 * people,
            heating_w=30 * conductance,
        )
    require(len(result) == 17, "missing original spaces")
    return result


def check_project(folder, zones, b, *, model_path=None):
    d = folder / "issued"
    rec = read(d / "reopened.json")
    issue = read(d / "issue.json")
    drawings = issue["sha256"]
    require(issue["revit_exit"] == 0 and not issue["host_warnings"], "host result")
    require(
        not issue["construction_approved"] and not issue["measured_airflow"], "scope"
    )
    require(sha(d / "Performance.pdf") == issue["report_sha256"], "report")
    pdf = PdfReader(d / "Performance.pdf")
    text = " ".join(p.extract_text() for p in pdf.pages)
    require(
        read(folder / "design.json") == read(d / "plan.json"),
        "default issue changed design",
    )
    for name, file in dict(
        Model=folder.parent / "institute.ifc" if model_path is None else model_path,
        Brief=folder / "brief.json",
        Proposal=d / "plan.json",
        Readback=d / "reopened.json",
        Revit=d / "Air.rvt",
        Duties=d / "performance.json",
    ).items():
        require(drawings[name] == sha(file) and drawings[name] in text, name)
    return check_services(d, zones, b, rec, issue, text)


def check_services(
    d, zones, b, rec, issue, text, *, exports=None, separate=frozenset()
):
    """Independent KIT hydraulics, coil duty and sheet checks on the issued files."""
    require(
        bool(separate) == ("separate_exhaust" in b["shared_air"]),
        "separate ventilation evidence",
    )
    raw = {k: v for k, v in rec["items"].items() if k not in separate}
    drawings = issue["sha256"]
    report = read(d / "performance.json")
    ducts = {k: r for k, r in raw.items() if r["category"] == "Ducts"}
    terms = {k: r for k, r in raw.items() if r["category"] == "Air Terminals"}
    connections = nx.Graph(
        (k, p["owners"][0]) for k, r in raw.items() for p in r["ports"]
    )
    require(
        set(connections) == set(raw)
        and nx.number_connected_components(connections) == 4,
        "four physically distinct systems",
    )
    routes = nx.DiGraph()
    for cc in nx.connected_components(connections):
        routes = nx.compose(routes, physical({k: raw[k] for k in cc}))
    config = dict(b["shared_air"], rho=1.2)
    loss = {}
    for k, r in ducts.items():
        a, c = r["ports"]
        require(abs(math.dist(a["xyz"], c["xyz"]) - r["m"]) < 0.001, "spool " + k)
        speed, grad, local = reference["loss"](config, r["q"], r["mm"])
        require(
            grad < 1.651 and speed <= {"M": 5.5, "B": 4, "U": 4, "D": 7}[k[0]] + 0.001,
            "speed or gradient " + k,
        )
        loss[k] = grad * r["m"] + local
    borrowed = Counter()
    register = {}
    branch = {}
    segments = {}
    margins = []
    loaded_margins = []
    if "filter_loading" in config:
        require(
            config["filter_loading"]["control"] == "constant_volume"
            and config["filter_loading"]["added_pa"] == {"S": 5, "E": 5}
            and config["fan_reserve_pa"] == 30
            and "Filter loading at constant volume" in text,
            "KIT filter study conditions",
        )
    for bank in report["banks"]:
        tag = bank["tag"]
        ah = "AH" + tag
        require(raw[ah]["selection"] == bank["unit"], "unit mark")
        points = next(q for q in config["units"] if q["id"] == bank["unit"])
        for key, row in bank["rooms"].items():
            number = next(k for k, v in zones.items() if v["id"] == row["id"])
            orig = zones[number]
            require(
                number not in register
                and rec["survey"]["program"][key][1].startswith(
                    "People %s /" % orig["people"]
                ),
                "programme " + key,
            )
            for cause in ["sensible_w", "latent_w", "heating_w"]:
                require(
                    abs(row["duty"][cause] - orig[cause]) < 0.01, "load " + key + cause
                )
            require(
                abs(row["duty"]["program"]["outdoor_lps"] - orig["outdoor_lps"])
                < 0.001,
                "vent " + key,
            )
            q = 0.0
            marks = []
            for i in range(row["count"]):
                mark = key[1:] + chr(65 + i)
                marks.append(mark)
                supply = terms["S" + mark]
                exhaust = terms["E" + mark]
                for t in (supply, exhaust):
                    require(
                        t["writable_flow"]
                        and all(
                            a < x < c
                            for x, (a, c) in zip(t["xyz"], orig["bounds"], strict=True)
                        ),
                        "outside or locked " + mark,
                    )
                require(
                    abs(supply["airflow"] - exhaust["airflow"]) < 0.01,
                    "imbalance " + mark,
                )
                q += supply["airflow"] / 3.6
                branch[mark] = (number, tag, supply["selection"])
            rhoq = q * 0.001 * 1.2
            require(
                abs(q - row["flow_lps"]) < 0.01
                and q >= orig["outdoor_lps"]
                and rhoq * 1006 * (24 - bank["supply_c"]) + 0.01
                >= 1.1 * orig["sensible_w"]
                and rhoq * 1006 * (bank["heat_supply_c"] - 23) + 0.01
                >= 1.1 * orig["heating_w"]
                and rhoq * 2500000 * 0.0023 + 0.01 >= 1.1 * orig["latent_w"],
                "thermal sizing " + key,
            )
            for point, factor in [("design", 1.1), ("peak", 1)]:
                for name, sign, target, field in [
                    ("cooling", 1, 24, "sensible_w"),
                    ("heating", -1, 23, "heating_w"),
                ]:
                    reset = bank["controls"][point][name]
                    watts = reset.get("branch_w", {}).get(key, 0)
                    if watts:
                        heater_ids = ["HT" + m for m in marks]
                        require(
                            name == "heating"
                            and all(
                                raw.get(h, {}).get("category") == "Duct Accessories"
                                for h in heater_ids
                            )
                            and 0
                            < watts
                            <= len(marks) * config["electric_trim"]["each_w"] + 1e-6,
                            "branch heat " + key,
                        )
                    temp = reset["supply_c"] + (watts + sign * factor * orig[field]) / (
                        rhoq * 1006
                    )
                    require(
                        abs(temp - target) <= 1.000001
                        and abs(temp - reset["room_c"][key]) < 0.001,
                        "reset " + key,
                    )
            register[number] = dict(
                flow_lps=round(q, 3), people=orig["people"], marks=marks, bank=tag
            )
        change_loss = {}
        if "filter_loading" in config:
            for change in bank["revision"]["changes"]:
                k = change["duct"]
                r = ducts[k]
                mm = change["before_mm"]
                require(
                    k not in change_loss
                    and mm < change["after_mm"]
                    and abs(r["mm"] - change["after_mm"]) < 0.001,
                    "duct change " + k,
                )
                _, gradient, local = reference["loss"](config, r["q"], mm)
                change_loss[k] = r["m"] * gradient + local - loss[k]
                require(change_loss[k] > 0, "no relief at " + k)
        for i, side in enumerate("SE"):
            pa = {}
            before = {}
            for mark, (_, group, _) in branch.items():
                if group != tag:
                    continue
                k = side + mark
                way = ("OA" + tag, k) if side == "S" else (k, "EA" + tag)
                chain = nx.shortest_path(routes, *way)
                edges = [t for t in chain if t in ducts]
                require(ah in chain and "B" + k in edges, "broken path " + k)
                for edge in edges:
                    borrowed[edge] += terms[k]["airflow"]
                face = 6
                if i == 0:
                    # Independent interpolation of the utilised Titus OMNI rows at the measured branch duty.
                    data = (
                        [
                            (140, 0.018),
                            (175, 0.028),
                            (209, 0.040),
                            (244, 0.055),
                            (279, 0.072),
                        ]
                        if terms[k]["selection"] == "OMNI8"
                        else [
                            (218, 0.027),
                            (273, 0.042),
                            (327, 0.060),
                            (382, 0.082),
                            (436, 0.107),
                        ]
                    )
                    flow = terms[k]["airflow"] / 1.69901079552
                    face = next(
                        (u + (v - u) * (flow - a) / (c - a)) * 249.08891
                        for (a, u), (c, v) in zip(data, data[1:])
                        if a <= flow <= c
                    )
                extras = [n for n in chain if n.startswith("HT")]
                if extras:
                    require(
                        i == 0
                        and extras == ["HT" + mark]
                        and "electric_trim" in config,
                        "heater path",
                    )
                    require(
                        chain[-5:]
                        == ["JS" + mark, "US" + mark, "HT" + mark, "BS" + mark, k],
                        "trim order",
                    )
                    face += config["electric_trim"]["loss_pa"]
                pa[k] = [285, 180][i] + sum(loss[e] for e in edges) + face
                before[k] = pa[k] + sum(change_loss.get(e, 0) for e in edges)
            perf = bank["performance"]
            cap = points["fan_curves"][side]
            q = sum(terms[k]["airflow"] for k in pa)
            allowed = (
                min(525, cap[0][1] + q / 3600 / cap[-1][0] * (cap[-1][1] - cap[0][1]))
                - 30
            )
            margins.append(allowed - max(pa.values()))
            if "filter_loading" in config:
                from check_shared_balance import filter_duty

                loaded_margins.append(
                    filter_duty(bank, side, terms, pa, before, allowed, text)
                )
            require(
                margins[-1] >= 0 and q <= points["limits_m3h"] + 0.001,
                "available pressure",
            )
            require(
                abs(
                    q * max(pa.values()) / 3600000 / 0.62
                    - perf["plant"]["fan_electric_kw"][i]
                )
                < 0.0001,
                "power",
            )
            for k, v in pa.items():
                trim = max(pa.values()) - v
                require(
                    abs(perf["sides"][side]["path_pa"][k] - v) < 0.001
                    and abs(perf["sides"][side]["balance_pa"][k] - trim) < 0.001,
                    "route pressure " + k,
                )
                segments[k] = trim
    require(
        set(register) == set(zones)
        and set(borrowed) == set(ducts)
        and set(segments) == set(terms),
        "missing circuit",
    )
    weather = {}
    fresh = {}
    for bank in report["banks"]:
        tag = bank["tag"]
        q = borrowed["DOA" + tag]
        group = {num: v["flow_lps"] for num, v in register.items() if v["bank"] == tag}
        share = (
            max([0.15] + [zones[k]["outdoor_lps"] / v for k, v in group.items()])
            if "return_air" in config
            else 1.0
        )
        flow = math.ceil(q * share - 0.00001)
        for side in ("OA", "EA"):
            weather["D" + side + tag] = flow
        fresh[tag] = flow / q
        for num, demand in group.items():
            actual = fresh[tag] * demand
            require(
                actual + 0.0001 >= zones[num]["outdoor_lps"], "room outdoor air " + num
            )
            if "return_air" in config:
                key = "Z" + register[num]["marks"][0][:-1]
                require(
                    ("OA design %.3f L/s" % actual) in rec["survey"]["program"][key][1],
                    "OA tag " + num,
                )
    require(
        all(abs(r["q"] - weather.get(k, borrowed[k])) < 0.05 for k, r in ducts.items()),
        "trunk duties",
    )
    labels = set(" ".join(s.split()) for s in rec["labels"])
    for k, t in terms.items():
        require(
            f"{k} D{ducts['B' + k]['mm']:g} {t['airflow']:g} m3/h" in labels,
            "native tag " + k,
        )
    total_coil = power = 0
    for bank in report["banks"]:
        sp = next(u for u in config["units"] if u["id"] == bank["unit"])
        tag = bank["tag"]
        t = bank["performance"]["plant"]
        mass = borrowed["DOA" + tag] * 1.2 / 3600
        cap = mass * 1006
        ratio = fresh[tag]
        eps = sp["ua_w_k"] / (sp["ua_w_k"] + cap * ratio)
        mix = 33 - 9 * eps
        dew = t["coil_exit_c"]
        # Independent saturation approximation and enthalpy balance.
        vapour = 611.21 * math.exp((18.678 - dew / 234.5) * dew / (257.14 + dew))
        require(
            abs(0.621945 * vapour / (101325 - vapour) - 0.0075) < 0.00001,
            "leaving humidity",
        )
        coil = (
            ratio
            * mass
            * (
                1.006 * (mix - dew)
                + 0.0138 * (2501 + 1.86 * mix)
                - 0.0075 * (2501 + 1.86 * dew)
            )
        )
        coil += (
            (1 - ratio)
            * mass
            * (
                1.006 * (24 - dew)
                + 0.0098 * (2501 + 1.86 * 24)
                - 0.0075 * (2501 + 1.86 * dew)
            )
        )
        heat = (7 * ratio - 23 * (1 - ratio) + bank["heat_supply_c"]) * cap / 1000 - t[
            "fan_electric_kw"
        ][0]
        require(
            coil <= sp["cooling_kw"]
            and abs(coil - t["cooling_coil_kw"]) < 0.002
            and heat <= sp["heat_kw"]
            and abs(heat - t["frost_bypass_heat_kw"]) < 0.002,
            "coil and bypass",
        )
        total_coil += coil
        power += sum(t["fan_electric_kw"])
    require(
        "%.2f kW thermal" % total_coil in text and "%.3f kW electric" % power in text,
        "PDF totals",
    )
    plans = {}
    for sheet in issue["sheets"]:
        code = sheet["sheet"]
        plot = sheet["plot"]
        base = d / code
        require(
            drawings[code] == sha(base / "Drawing.dwg")
            and drawings[code] in text
            and sha(base / "Drawing.pdf") == plot["pdf_sha256"]
            and abs(plot["reference_measured_mm"] - 50) < 0.1,
            "sheet " + code,
        )
        plans[code] = [
            (
                round(t.dxf.insert.x / plot["scale_denominator"], 3),
                round(t.dxf.insert.y / plot["scale_denominator"], 3),
                " ".join(t.dxf.text.split()),
            )
            for t in ezdxf.readfile(
                base / "reopened/source-export.dxf"
                if exports is None
                else exports[drawings[code]]
            )
            .modelspace()
            .query("TEXT")
            if t.dxf.layer == "H-NOTE"
        ]

    if "return_air" in config:
        for k, flow in weather.items():
            x, y, _ = raw[k[1:]]["xyz"]
            direction = 1 if k.startswith("DEA") else -1
            for offset, want in (
                (8 if direction > 0 else -11, str(flow)),
                (13 if direction > 0 else -16, "D%.0f" % ducts[k]["mm"]),
            ):
                got = [
                    s
                    for u, v, s in plans["M-101"]
                    if abs(u - x * 1000 / 75 + 4) < 0.005
                    and abs(v - y * 1000 / 75 - offset) < 0.005
                ]
                require(got == [want], "weather label " + k)

    def cellrow(code, key, idx, offsets, expected):
        match = [
            (x, y)
            for x, y, name in plans[code]
            if name == key and (code != "M-601" or abs(x - 14 - offsets[idx]) < 0.01)
        ]
        require(len(match) == 1, "DWG key " + key)
        x, y = match[0]
        for col, want in zip(offsets, expected, strict=True):
            got = [
                s
                for px, py, s in plans[code]
                if abs(px - x + offsets[idx] - col) < 0.01 and abs(py - y) < 0.01
            ]
            require(got == [want], "DWG " + key + " / " + want)

    for mark, (num, tag, kind) in branch.items():
        k = "S" + mark
        cellrow(
            "M-101",
            mark,
            1,
            [0, 45, 86, 126, 183, 236, 277, 340],
            [
                num,
                mark,
                tag,
                kind,
                "%.0f" % terms[k]["airflow"],
                "%g" % ducts["B" + k]["mm"],
                "%.0f / %.0f" % (ducts["MS" + mark]["mm"], ducts["ME" + mark]["mm"]),
                "%.1f / %.1f" % (segments[k], segments["E" + mark]),
            ],
        )
    cuts = {k: v for k, v in rec["survey"]["air_openings"].items() if k not in separate}
    require(
        set(rec["survey"]["air_openings"]) & separate
        == {k for k in separate if k.startswith("B")},
        "independent cut inventory",
    )
    require(len(cuts) == 34, "wall cut register")
    for code, (width, height, blocked, depth) in cuts.items():
        dia = ducts[code]["mm"]
        require(
            abs(width - height) < 0.0001
            and abs(width * 1000 - dia - 70) < 0.1
            and blocked < 0.0001
            and depth > 0.19,
            "wall clearance",
        )
        pts = [p["xyz"] for p in ducts[code]["ports"]]
        z = pts[0][2]
        head = min(v["bounds"][2][1] for v in zones.values())
        require(z + width / 2 <= head - 0.05 + 1e-6, "wall head")
        entries = [(x, y) for x, y, t in plans["M-501"] if t == code]
        require(len(entries) == 1, "opening tag")
        x, y = entries[0]

        def cell(offset):
            return next(
                float(t)
                for a, c, t in plans["M-501"]
                if abs(a - x - offset) < 0.01 and abs(c - y) < 0.01
            )

        require(
            abs(cell(122) - dia) < 0.1
            and abs(cell(163) - 1000 * width) < 0.1
            and min(p[0] for p in pts) < cell(214) / 1000 < max(p[0] for p in pts)
            and abs(cell(269) - 1000 * pts[0][1]) < 0.1
            and abs(cell(316) - 1000 * z) < 0.1
            and abs(cell(365) - 1000 * depth) < 0.1,
            "opening dimensions " + code,
        )
    extra = {}
    if loaded_margins:
        extra["loaded_margin_pa"] = round(min(loaded_margins), 4)
    if "simulation" in b:
        from check_shared_annual import audit

        extra["annual"] = audit(d, issue, report, plans, register, raw, cellrow, text)
    return dict(
        **extra,
        sha256=drawings,
        report=issue["report_sha256"],
        people=sum(v["people"] for v in zones.values()),
        rooms=register,
        terms=len(terms),
        ducts=len(ducts),
        physical_objects=len(raw),
        openings=len(cuts),
        **(
            dict(outdoor_m3h=sum(weather.values()) / 2)
            if "return_air" in config
            else {}
        ),
        fan_kw=round(power, 6),
        coil_kw=round(total_coil, 6),
        reserve_pa=round(min(margins) + 30, 4),
        minimum_outdoor_lps=round(sum(v["outdoor_lps"] for v in zones.values()), 4),
        supply_m3h=round(
            sum(t["airflow"] for k, t in terms.items() if k.startswith("S")), 3
        ),
    )


def with_return(task):
    changed = json.loads(json.dumps(task))
    changed["scope"] = (
        "Supply and return general office air. Balanced outdoor and relief air with an internal mixing box. No transfer between banks."
    )
    cfg = changed["shared_air"]
    cfg["return_air"] = dict(
        source="Development permission for recirculation inside each general office group only.",
        basis="assumption",
        eligible_uses=["OFFICE"],
        minimum_fraction=0.15,
    )
    for u in cfg["units"]:
        u["mixing_box"] = True
    return changed


def with_simulation(task):
    b = with_return(task)
    config = read(Path(__file__).with_name("annual-settings.json"))
    b["scope"] = config.pop("scope")
    b["simulation"] = config.pop("simulation")
    b["shared_air"].update(config)
    return b


def main(root, mixed=False, simulate=False):
    a, z = ("return-base", "return") if mixed else ("base", "changed")
    if simulate:
        a, z = "annual-base", "annual-change"
    b = read(root / a / "brief.json")
    c = read(root / z / "brief.json")
    original = read(Path(__file__).with_name("shared-air.json"))
    require(
        b
        == (
            with_simulation(original)
            if simulate
            else with_return(original)
            if mixed
            else original
        ),
        "original task",
    )
    allowed = json.loads(json.dumps(b))
    allowed["room_program"]["rooms"] = {
        "a180167": {"source": "Revised brief", "people": 9}
    }
    require(c == allowed, "only room 304 changes")
    results = {}
    for tag, brief in ((a, b), (z, c)):
        zones = occupants(root / "institute.ifc", brief)
        results[tag] = check_project(root / tag, zones, brief)
    first, last = [v["rooms"] for v in results.values()]
    require(first["304"]["people"] == 3 and last["304"]["people"] == 9, "occupancy")
    require(
        (len(first["304"]["marks"]), len(last["304"]["marks"])) == (1, 2),
        "terminal count",
    )
    before, after = [
        read(root / tag / "issued/reopened.json")["items"] for tag in results
    ]

    def north(items):
        network = nx.Graph(
            (k, p["owners"][0]) for k, r in items.items() for p in r["ports"]
        )
        selected = set().union(
            *(nx.node_connected_component(network, k) for k in ("AH02W", "AH03E"))
        )
        return {
            k: [
                items[k].get(prop)
                for prop in [
                    "mark",
                    "selection",
                    "xyz",
                    "q",
                    "mm",
                    "m",
                    "airflow",
                    "system",
                ]
            ]
            for k in selected
        }

    original = north(before)
    new = north(after)
    require(set(original) == set(new), "unaffected marks")
    for key, row in original.items():
        for a, v in zip(row, new[key], strict=True):
            if isinstance(a, float):
                require(abs(a - v) < 0.001, "north duty")
            elif isinstance(a, list):
                require(math.dist(a, v) < 0.0001, "north position")
            else:
                require(a == v, "unaffected equipment")
    results["retained_north_objects"] = len(original)
    results["affected_rooms"] = sorted(k for k in first if first[k] != last[k])
    return results


if __name__ == "__main__":
    print(
        json.dumps(
            main(
                Path(sys.argv[1]),
                "--return-air" in sys.argv[2:],
                "--annual" in sys.argv[2:],
            ),
            indent=2,
            sort_keys=True,
        )
    )
