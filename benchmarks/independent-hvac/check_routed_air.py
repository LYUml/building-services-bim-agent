"""Read-only development replay of a routed air issue and a fresh host capture.

Recalculate branch flow and loss from the instruction and physical run sections.
This covers the selected air circuits. No production imports or scoring credit.
"""

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path

import ezdxf

import ports
from parity import require, read, sha


def ceiling_check(
    source, native, numbers, register, fields, *, clearances=None, proof=None
):
    """Rebuild the cap from measured room outlines, solid faces and issued service positions."""
    import shapely as sh
    from shapely import affinity

    result = {}
    spec = source.get("ceiling_reserves", {})
    clearance = source["clearance"]["clearance_m"]
    objects = native.get("ceiling_reserves", [])
    require(len(objects) == len(register) == len(spec), "Ceiling inventory")
    for k, item in spec.items():
        room = numbers[k]
        (e,) = [
            r
            for r in native["enclosures"]
            if r["kind"] == "Room" and r["number"] == room
        ]
        (loop,) = e["loops"]
        area = sh.Polygon([p[:2] for line in loop for p in line[:-1]])
        low = e["level_m"]
        top = item["soffit_m"]
        base = top - item["depth_m"]
        row = register[room]
        tag = f"AT Floor {int(row[1])} CZ-{k}"
        (block,) = [v for v in objects if v["mark"] == v["name"] == tag]
        require(
            base - low >= source["clearance"]["free_m"] - 1e-6
            and item["depth_m"] > 0
            and abs(block["volume_m3"] - area.area * item["depth_m"]) < 1e-4,
            "Ceiling volume " + room,
        )
        for side, z in (("lower", base), ("upper", top)):
            pts = block[side]
            poly = sh.Polygon([p[:2] for p in pts])
            require(
                poly.is_valid
                and area.symmetric_difference(poly).area < 0.0001
                and all(abs(p[2] - z) < 1e-5 for p in pts),
                "Ceiling outline " + room,
            )
        heights = {}
        model_tops = {}
        certified = (proof or {}).get(k, {}).get("model")
        for el in native["elements"]:
            name = el["mark"]
            if name in source["nodes"]:
                n = source["nodes"][name]
                dx, dy, dz = [s / 2 for s in n["size"]]
                x, y, z = el["origin_m"]
                outline = affinity.rotate(
                    sh.box(x - dx, y - dy, x + dx, y + dy),
                    n.get("angle", 0),
                    origin=(x, y),
                    use_radians=True,
                )
                a, b = z - dz, z + dz
            elif el["native_class"] == "Duct":
                u, v = el["axis_m"]
                radius = el["diameter_mm"] / 2000
                if math.dist(u[:2], v[:2]) < 1e-6:
                    outline = sh.Point(u[:2]).buffer(radius, quad_segs=32)
                    a, b = sorted([u[2], v[2]])
                else:
                    outline = sh.LineString([u[:2], v[:2]]).buffer(
                        radius, cap_style="flat"
                    )
                    a, b = min(u[2], v[2]) - radius, max(u[2], v[2]) + radius
            else:
                continue
            if a < top and b > low and area.distance(outline) < clearance - 1e-7:
                heights[name] = b
                if name in source["nodes"] and certified is not None:
                    solid = el.get("service_body", {})
                    pts = solid.get("vertices_m", [])
                    require(
                        solid.get("solids")
                        and len(pts) >= 8
                        and all(
                            a - 1e-5 <= v[2] <= b + 1e-5
                            and outline.buffer(1e-5).covers(sh.Point(v[:2]))
                            for v in pts
                        ),
                        "Native family envelope " + name,
                    )
                    model_tops[name] = max(v[2] for v in pts)
                else:
                    model_tops[name] = b
        highest = max(heights.values())
        gap = base - highest
        if clearances is not None:
            clearances[k] = {mark: base - top_m for mark, top_m in heights.items()}
        require(
            gap >= clearance - 1e-6 and abs(heights[row[6]] - highest) < 1e-5,
            "Ceiling headroom " + room,
        )
        require(
            row[2] == item["basis"]
            and all(
                abs(float(row[i]) - v) < tol
                for i, v, tol in (
                    (3, top, 0.00051),
                    (4, item["depth_m"] * 1000, 0.051),
                    (5, base, 0.00051),
                    (7, highest, 0.00051),
                    (8, 1000 * gap, 0.051),
                    (9, 1000 * clearance, 0.051),
                )
            ),
            "Ceiling schedule " + room,
        )
        printed = [
            room,
            str(block["id"]),
            row[2],
            row[3],
            row[5],
            row[4],
            row[6],
            row[8],
        ]
        require(
            any(fields[i : i + 8] == printed for i in range(len(fields) - 7)),
            "Ceiling report " + room,
        )
        result[k] = dict(
            room=room,
            depth_m=item["depth_m"],
            clearance_m=gap,
            governing=row[6],
            members=len(heights),
        )
        if certified is not None:
            vertex_top = max(model_tops.values())
            observed_gap = block["lower"][0][2] - vertex_top
            require(
                certified["top_by_mark_m"].keys() == model_tops.keys()
                and all(
                    abs(certified["top_by_mark_m"][m] - h) < 1e-6
                    for m, h in model_tops.items()
                )
                and abs(certified["top_m"] - vertex_top) < 1e-6
                and abs(certified["gap_m"] - observed_gap) < 1e-6
                and observed_gap >= clearance - 1e-5,
                "Reopened solid clearance " + room,
            )
            cells = [
                room,
                str(len(model_tops)),
                f"{highest:+.3f}",
                f"{vertex_top:+.3f}",
                f"{gap * 1000:.1f}",
                f"{observed_gap * 1000:.1f}",
                f"{clearance * 1000:.1f}",
            ]
            require(
                sum(fields[i : i + 7] == cells for i in range(len(fields) - 6)) == 1,
                "Service heights report " + room,
            )
            result[k]["model_gap_m"] = observed_gap
    return result


def hydraulic(diameter_mm, length, q, k, cfg):
    diameter = diameter_mm / 1000
    speed = q / (900 * math.pi * diameter**2)
    reynolds = speed * diameter / cfg["kinematic_viscosity"]
    require(reynolds >= 4000, "This independent replay needs turbulent flow")
    # Solve the Colebrook equation for inverse square root of the Darcy factor.
    ratio = cfg["roughness_mm"] / diameter_mm
    low, high = 0.01, 64.0
    for _ in range(64):
        mid = (low + high) / 2
        if mid + 2 * math.log10(ratio / 3.7 + 2.51 * mid / reynolds) > 0:
            high = mid
        else:
            low = mid
    dynamic = 0.5 * cfg["rho"] * speed**2
    slope = dynamic / (diameter * mid**2)
    require(
        speed <= cfg["max_velocity_ms"] + 1e-6 and slope <= cfg["max_pa_m"] + 1e-6,
        "Duct limits",
    )
    return speed, slope * length + k * dynamic


def loss_check(key, circuit, source, inventory, checks):
    need = defaultdict(float)
    routes = {}
    costs = {}
    links = circuit["ducts"]
    root = circuit["unit"]
    supply = circuit["system"] in ("S", "EA")
    for tag in {v[k] for v in links.values() for k in ["a", "b"]}:
        node = source["nodes"][tag]
        if node["kind"] not in ("terminal", "hood"):
            continue
        if "loss_curve" in node:
            curve = node["loss_curve"]["points"]
            q = node["duty_m3h"]
            require(
                all(a < c and 0 <= b <= d for (a, b), (c, d) in zip(curve, curve[1:])),
                "Terminal resistance curve " + tag,
            )
            require(
                any(
                    a <= q <= c
                    and abs((b * (c - q) + d * (q - a)) / (c - a) - node["loss_pa"])
                    <= 1e-6
                    for (a, b), (c, d) in zip(curve, curve[1:])
                ),
                "End pressure " + tag,
            )
        require(tag != root, "Loop")
        end = tag
        walked = [tag]
        while end != root:
            (branch,) = [
                k for k, v in links.items() if v["b" if supply else "a"] == end
            ]
            end = links[branch]["a" if supply else "b"]
            require(end not in walked, "Looped path")
            walked.extend([branch, end])
            need[branch] += node["duty_m3h"]
        routes[tag] = walked[1::2]
        if node["kind"] == "terminal":
            require(checks["paths"][tag] == walked, "Reopened terminal path " + tag)
            (conn,) = inventory[tag]["connectors"]
            require(
                abs(conn["assigned_flow_m3h"] - node["duty_m3h"]) < 0.01,
                "Preset " + tag,
            )
    require(need.keys() == links.keys(), "Unaccounted branches")
    rows = {}
    for tag, r in links.items():
        observed = inventory[tag]
        diameter = observed["connectors"][0]["diameter_mm"]
        length = observed["length_m"]
        require(
            any(
                abs(v - diameter) < 1e-5
                for v in r.get("sizes_mm", source["limits"]["sizes_mm"])
            ),
            "Section " + tag,
        )
        require(abs(need[tag] - observed["flow_m3h"]) < 0.01, "Duct flow " + tag)
        require(
            abs(need[tag] - observed["displayed_flow"]["m3h"]) < 0.01,
            "Displayed duty " + tag,
        )
        require(
            all(p["system"] == "AT-" + key for p in observed["connectors"]),
            "Circuit assignment " + tag,
        )
        u, v = observed["axis_m"]
        require(abs(math.dist(u, v) - length) < 1e-6, "Run length " + tag)
        speed, pa = hydraulic(diameter, length, need[tag], r["k"], source["limits"])
        costs[tag] = pa
        rows[tag] = [key, r["a"], r["b"], diameter, need[tag], length, speed, pa]
    sums = {
        tag: circuit["fixed_pa"]
        + source["nodes"][tag]["loss_pa"]
        + sum(costs[d] for d in path)
        for tag, path in routes.items()
    }
    loss = max(sums.values())
    require(
        loss + circuit.get("reserve_pa", 0) <= circuit["available_pa"] + 1e-6,
        "Pressure allowance " + key,
    )
    return rows, sums


def terminal_table(texts, source, rows, elements):
    """Recover each terminal schedule column from the reopened AutoCAD header."""
    header = ["Room", "Terminal", "Branch", "Dia", "m3/h", "Run mm", "CL m"]
    result = {}
    for y, records in texts.items():
        labels = sorted(records)
        if not any(t == "Run mm" for _, t in labels):
            continue
        for end, (_, label) in enumerate(labels):
            if label != "Run mm":
                continue
            i = end - header.index(label)
            strip = labels[i : i + len(header)]
            require([t for _, t in strip] == header, "Run table header")
            xs = [x for x, _ in strip]
            for yy, data in sorted(texts.items(), reverse=True):
                if yy >= y:
                    continue
                cells = [
                    (x, t)
                    for x, t in sorted(data)
                    if xs[0] - 0.001 <= x <= xs[-1] + 0.001
                ]
                if not cells:
                    # The plan may be alongside the table, with duties
                    # at intermediate elevations outside its columns.
                    continue
                if [x for x, _ in cells] != xs:
                    break
                room, terminal, branch, dia, flow, length, z = [t for _, t in cells]
                require(
                    terminal not in result
                    and branch in rows
                    and terminal in rows[branch][1:3]
                    and source["nodes"][terminal]["kind"] == "terminal",
                    "Terminal table branch " + terminal,
                )
                row = rows[branch]
                require(
                    abs(float(dia) - row[3]) < 1e-5
                    and abs(float(flow) - row[4]) <= 0.051
                    and abs(float(length) - row[5] * 1000) <= 0.051
                    and abs(float(z) - elements[terminal]["origin_m"][2]) <= 0.00051,
                    "Terminal table measurements " + terminal,
                )
                result[terminal] = dict(
                    room=room, branch=branch, length_mm=float(length)
                )
    return result


def report_path(folder):
    if (folder / "transmittal.json").is_file():
        require(
            not (folder / "Air performance.pdf").exists(),
            "Ambiguous performance report",
        )
        return folder / "Performance.pdf"
    return folder / "Air performance.pdf"


def verify(
    model,
    design,
    folder,
    capture,
    *,
    clearances=None,
    weather=None,
    published_sha256=None,
):
    source = read(design)
    issue = read(folder / "routed-issue.json")
    if source.get("schema") == "bsa.routed-layout/1":
        require(sha(design) == issue["layout_sha256"], "Changed layout input")
        design = folder / "design.json"
        source = read(design)
    require(
        sha(model) == source["ifc_sha256"] == issue["ifc_sha256"]
        and sha(design) == issue["design_sha256"]
        and read(folder / "design.json") == source,
        "Input bindings",
    )
    files = sorted(folder.glob("M-*/Drawing.dwg"))
    require(
        {f.parent.name for f in files} == issue["drawings"].keys(), "Drawing inventory"
    )
    check = ports.verify(
        capture, folder / "Air.rvt", files, published_sha256=published_sha256
    )
    from check_routed_condensate import service_scope

    layout_basis = {}
    if "layout_sha256" in issue:
        require(
            sha(folder / "layout.json") == issue["layout_sha256"],
            "Changed layout for service scope",
        )
        layout_basis = read(folder / "layout.json")
    scope = service_scope(layout_basis, source, check)
    require(
        check["model_sha256"] == issue["native_review"]["sha256"],
        "Reopened service graph",
    )
    native = read(capture / "services.json")
    elements = {r["mark"]: r for r in native["elements"]}
    require(len(elements) == len(native["elements"]), "Duplicate mark")
    for k, n in source["nodes"].items():
        require(
            math.dist(n["xyz"], elements[k]["origin_m"]) < 1e-5, "Device position " + k
        )
    losses = {}
    rows = {}
    for key, circuit in source["circuits"].items():
        detail, losses[key] = loss_check(key, circuit, source, elements, check)
        require(not rows.keys() & detail.keys(), "Duplicate run")
        rows.update(detail)
    pipes = {}
    notes = Counter()
    schedule = {}
    heads = {}
    fans = {}
    controls = {}
    ceilings = {}
    runs = {}
    diagrams, graphed, index_paths = {}, set(), {}
    sections = {}
    outlet_rows = {}
    maps = {}
    for i, path in enumerate(files, 1):
        name = path.parent.name
        entry = issue["drawings"][name]
        require(
            entry["dwg_sha256"] == sha(path)
            and entry["pdf_sha256"] == sha(path.with_suffix(".pdf")),
            "Drawing hash " + name,
        )
        drawing = ezdxf.readfile(capture / f"sheet-{i:02}/source-export.dxf")
        if "coverage_edges" in entry or "H-ZONE" in drawing.layers:
            require(
                name.startswith("M-8") and entry.get("coverage_edges", 0) > 0,
                "Missing coverage drawing evidence",
            )
            maps[name] = drawing
            continue
        if name.startswith("M-3"):
            sections[name] = drawing
            continue
        if name.startswith("M-2"):
            from check_routed_schematic import sheet

            diagrams[name] = sheet(
                drawing,
                source,
                read(folder / "plan.json")["room_numbers"],
                rows,
                losses,
                graphed,
                index_paths,
            )
            continue
        texts = defaultdict(list)
        for t in drawing.modelspace().query('TEXT[layer=="H-NOTE"]'):
            texts[round(t.dxf.insert.y, 3)].append(
                (t.dxf.insert.x, " ".join(t.dxf.text.split()))
            )
        if name.startswith("M-1"):
            table = terminal_table(texts, source, rows, elements)
            require(not runs.keys() & table.keys(), "Duplicate terminal rows")
            runs.update(table)
            for line in texts.values():
                notes.update(v for _, v in line)
            continue
        if name.startswith("M-5"):
            notes_by_line = [
                " ".join(v for _, v in sorted(line)) for line in texts.values()
            ]
            for line in texts.values():
                values = [v for _, v in sorted(line)]
                if len(values) != 12 or values[1] not in (
                    "Gas",
                    "Liquid",
                    "Condensate",
                ):
                    continue
                mark = values[0]
                require(mark not in pipes, "Duplicate pipe row")
                matching = [s for s in notes_by_line if s.startswith(values[2] + " / ")]
                require(len(matching) == 1, "Missing plant note")
                pipes[mark] = (values, matching[0])
            continue
        for line in texts.values():
            values = [v for _, v in sorted(line)]
            if name.startswith("M-7") and len(values) == 12 and values[0] != "Outlet":
                pair = values[0], values[3]
                require(pair not in outlet_rows, "Duplicate outlet schedule row")
                outlet_rows[pair] = values
                continue
            if name.startswith("M-9"):
                if len(values) in (8, 10, 12) and values[:2] != ["Room", "Unit"]:
                    require(values[0] not in controls, "Duplicate control row")
                    controls[values[0]] = values
                continue
            if name.startswith("M-8"):
                if len(values) == 10 and values[:2] != ["Room", "Level"]:
                    require(values[0] not in ceilings, "Duplicate ceiling row")
                    ceilings[values[0]] = values
                continue
            if len(values) == 10 and values[4] in ("clean", "loaded"):
                key = (values[0], values[4])
                require(key not in fans, "Duplicate fan row")
                fans[key] = values
                continue
            if len(values) == 12 and values[0] in rows:
                require(values[0] not in schedule, "Duplicate schedule row")
                schedule[values[0]] = values
            if len(values) in (9, 10) and values[0] in losses:
                require(values[0] not in heads, "Duplicate pressure row")
                heads[values[0]] = values
    service_marks = set()
    if diagrams or "air_schematics" in issue:
        require(
            sorted(diagrams) == issue["air_schematics"]
            and graphed == rows.keys()
            and index_paths.keys() == losses.keys(),
            "Schematic sheets, duct or index coverage",
        )
    drains = {}
    if "services" in source:
        import check_routed_lines

        service_marks, drains = check_routed_lines.verify(
            source, elements, native, check, pipes
        )
        if layout_basis:
            from check_routed_capacity import local_dx, match

            for key, group in layout_basis.get("plant", {}).items():
                if "reselection" not in group:
                    continue
                dx_record = local_dx(source, key)
                name = dx_record["selection"]
                selected = match(group, name)
                fragment = f" / {name} / Net cooling {selected['cooling_w']:g} W / Heating {selected['heating_w']:g} W / "
                require(
                    all(fragment in pipes[dx_record[k]["mark"]][1] for k in ("L", "G"))
                    and elements[dx_record["target"]]["comment"] == name,
                    "Reopened capacity note " + key,
                )
    require(
        elements.keys() == rows.keys() | source["nodes"].keys() | service_marks,
        "Service graph inventory",
    )
    require(
        schedule.keys() == rows.keys() and heads.keys() == losses.keys(),
        "Displayed row inventory",
    )
    require(any(s["linear"] for s in check["sheets"]), "No aligned dimensions")
    expected = Counter()
    for tag, row in rows.items():
        line = schedule[tag]
        require(line[1:4] == row[:3], "Duct name or direction " + tag)
        for text, value, tolerance in zip(
            line[5:10], row[3:], [1e-5, 0.051, 0.00051, 0.0051, 0.0051], strict=True
        ):
            require(abs(float(text) - value) <= tolerance, "Duct schedule " + tag)
        for owner in row[1:3]:
            node = source["nodes"][owner]
            if node["kind"] == "terminal":
                expected[f"D{row[3]:g} {row[4]:.1f}"] += 1
                prefix = {"S": "SA", "E": "RA", "X": "EX"}[
                    source["circuits"][row[0]]["system"]
                ]
                expected[prefix + " " + owner] += 1
                expected[f"{round(elements[owner]['origin_m'][2], 9):+.3f}"] += 1
    require(not (expected - notes), "Plan captions and levels " + str(expected - notes))
    for key, values in losses.items():
        entry = heads[key]
        circuit = source["circuits"][key]
        reserve = circuit.get("reserve_pa", 0)
        if any("reserve_pa" in c for c in source["circuits"].values()):
            require(
                len(entry) == 10 and abs(float(entry[7]) - reserve) <= 0.0051,
                "Protected pressure reserve " + key,
            )
        require(
            abs(max(values.values()) - float(entry[5])) <= 0.0051
            and abs(float(entry[6]) - circuit["available_pa"]) <= 0.0051
            and abs(
                float(entry[-2])
                - (circuit["available_pa"] - max(values.values()) - reserve)
            )
            <= 0.0051
            and abs(max(values.values()) - values[entry[2]]) < 1e-5,
            "Pressure schedule " + key,
        )
    report = {}
    if notes["Run mm"]:
        plan_path = folder / "plan.json"
        require(sha(plan_path) == issue["plan_sha256"], "Terminal schedule plan hash")
        layout = read(plan_path)
        groups = Counter(
            n["floor"] for n in source["nodes"].values() if n["kind"] == "terminal"
        )
        matches = {
            k: layout["room_numbers"][n["room"]]
            for k, n in source["nodes"].items()
            if n["kind"] == "terminal" and groups[n["floor"]] <= 24
        }
        require(
            {k: r["room"] for k, r in runs.items()} == matches,
            "Terminal schedule inventory",
        )
        report["terminal_table"] = runs
    if "report" in issue:
        from pypdf import PdfReader

        doc = report_path(folder)
        require(sha(doc) == issue["report"]["sha256"], "Unbound review report")
        pages = PdfReader(doc).pages
        require(
            len(pages) == issue["report"]["pages"]
            and issue["report"]["annual_simulation"] == ("annual" in issue)
            and not issue["report"]["field_measurements"],
            "Report scope",
        )
        fields = [
            " ".join(v.split()) for p in pages for v in p.extract_text().splitlines()
        ]
        require(
            "Model SHA-256 " + check["model_sha256"] in fields, "Report native model"
        )
        for key, row in heads.items():
            expected = [
                key,
                row[2],
                row[3],
                None,
                row[5],
                row[6],
                row[7] if len(row) == 10 else "0.00",
                row[-2],
            ]
            require(
                any(
                    all(
                        cell is None or cell == actual
                        for cell, actual in zip(
                            expected, fields[i : i + 8], strict=True
                        )
                    )
                    for i in range(len(fields) - 7)
                    if fields[i] == key
                ),
                "Report pressure row " + key,
            )
        for mark, values in drains.items():
            indices = [
                i
                for i, v in enumerate(fields[:-7])
                if v == mark and fields[i + 1] in ("assumption", "brief")
            ]
            require(len(indices) == 1, "Report drain line " + mark)
            row = fields[indices[0] : indices[0] + 8]
            for index, field in [
                (2, "supply_m3h"),
                (3, "coil_lph"),
                (5, "design_lph"),
                (7, "available_lph"),
            ]:
                if field in values:
                    require(
                        abs(float(row[index]) - values[field]) <= 0.0051,
                        "Drain report " + mark,
                    )
        for key, e in issue["native_review"]["enclosures"].items():
            matches = [
                v
                for v in native["enclosures"]
                if v.get("number") == key and v.get("kind") == "Room"
            ]
            require(
                len(matches) == 1
                and e["id"] == matches[0]["id"]
                and abs(e["area_m2"] - matches[0]["area_m2"]) < 1e-5,
                "Room inventory " + key,
            )
        report.update(
            report_pages=len(pages), rooms=len(issue["native_review"]["enclosures"])
        )
    # Reconstruct from the IFC and physical routes even when every
    # crossing and its corresponding sheet was omitted from the issue.
    if "report" in issue or (folder / "plan.json").is_file():
        import check_air_openings

        require(
            "report" in issue and sha(folder / "plan.json") == issue["plan_sha256"],
            "Opening evidence binding",
        )
        cuts = check_air_openings.verify(
            model, source, native, read(folder / "plan.json"), files, capture, fields
        )
        if cuts:
            report["duct_openings"] = cuts
        if sections or "drain_sections" in issue:
            import check_routed_sections

            require(sorted(sections) == issue["drain_sections"], "Drain section list")
            report["drain_sections"] = check_routed_sections.verify(
                sections,
                source,
                native,
                cuts,
                read(folder / "plan.json")["room_numbers"],
            )
    if (
        (weather is not None and "annual" not in issue)
        or "exterior" in source
        or "exterior" in issue.get("checks", {})
    ):
        import check_routed_exterior

        require("report" in issue and "exterior" in source, "Missing exterior review")
        report["exterior"] = check_routed_exterior.verify(
            model, source, folder, issue, elements, fields, weather
        )
    if "measurement_plan" in issue or (folder / "air-test.json").exists():
        import check_routed_measurements

        require(
            "report" in issue and "measurement_plan" in issue,
            "Station schedule missing",
        )
        report["measurement_plan"] = check_routed_measurements.verify(
            folder, issue, source, native, fields
        )
    if "layout_sha256" in issue or (folder / "layout.json").exists():
        import check_room_layout

        require("report" in issue, "Missing layout report")
        require(
            source.get("exterior") == read(folder / "layout.json").get("exterior"),
            "Layout exterior basis",
        )
        report["layout"] = check_room_layout.verify(
            folder,
            capture,
            issue,
            source,
            native,
            losses,
            fields,
            model=model,
            outlet_rows=outlet_rows,
            maps=maps,
        )
    require(not maps, "Unmatched coverage sheets")
    require(not outlet_rows, "Unmatched outlet schedule entries")
    automatic = {}
    if any("cell" in r for r in source["rooms"].values()):
        import check_ceiling_surfaces

        plan = folder / "plan.json"
        require(sha(plan) == issue["plan_sha256"], "Survey plan digest")
        automatic = check_ceiling_surfaces.recover(model, source, native, read(plan))
        if automatic:
            report["ceiling_surfaces"] = automatic
        data = read(plan)
        if (
            data.get("soffit_edges")
            or native.get("soffit_edges")
            or any("soffit" in r for r in source["rooms"].values())
        ):
            import check_soffit_edge

            require("report" in issue, "Soffit edge report")
            report["soffit_edges"] = check_soffit_edge.verify(
                model, source, native, data, capture, issue, fields
            )
        if data.get("reserved_openings") or any(
            item.get("reserved_voids") for item in data["room_cells"].values()
        ):
            import check_wall_leaves

            require("report" in issue, "Missing wall opening report")
            report["wall_openings"] = check_wall_leaves.verify(
                model, source, native, data, capture, fields
            )
    if (
        automatic
        or ceilings
        or "ceiling_reserves" in source
        or native.get("ceiling_reserves")
    ):
        plan = folder / "plan.json"
        require(
            "report" in issue and sha(plan) == issue["plan_sha256"],
            "Ceiling report and plan",
        )
        report["ceiling_reserves"] = ceiling_check(
            dict(
                source, ceiling_reserves=automatic | source.get("ceiling_reserves", {})
            ),
            native,
            read(plan)["room_numbers"],
            ceilings,
            fields,
            clearances=clearances,
            proof=issue["native_review"].get("ceiling_reserves"),
        )
    if "fans" in source:
        import check_routed_fans

        require("report" in issue, "Missing fan performance report")
        report["fans"] = check_routed_fans.verify(
            source,
            elements,
            losses,
            issue["fan_selections"],
            fans,
            fields,
            humidity=read(folder / "layout.json")["simulation"].get("humidity")
            if "annual" in issue
            else None,
        )
        plan = folder / "plan.json"
        require(sha(plan) == issue["plan_sha256"], "Plan receipt")
        response = read(plan).get("filter_response")
        if response is not None or "filter_response" in issue:
            report["filter_response"] = check_routed_fans.response(
                source,
                elements,
                losses,
                report["fans"],
                response,
                issue["filter_response"],
                fields,
                hydraulic,
            )
    else:
        require(not fans, "Unexpected fan settings")
    if (
        "annual" in issue
        or controls
        or "controls" in source
        or (folder / "annual.json").exists()
    ):
        import check_routed_annual

        require(
            "report" in issue and "layout" in report and "annual" in issue and controls,
            "Missing seasonal evidence",
        )
        report["annual"] = check_routed_annual.verify(
            folder,
            issue,
            source,
            controls,
            report["fans"],
            elements,
            fields,
            weather,
            drains,
        )
    return dict(
        **report,
        **scope,
        ports=check["ports"],
        pairs=check["connections"],
        routes=len(check["paths"]),
        flows=check["flow_m3h"],
        duct_m=check["duct_m"],
        losses_pa={k: max(v.values()) for k, v in losses.items()},
        duct_rows=len(rows),
        **(
            dict(
                air_schematics=dict(
                    panels=diagrams, ducts=len(graphed), indices=index_paths
                )
            )
            if diagrams
            else {}
        ),
        **(dict(pipe_rows=len(pipes), gravity=drains) if pipes else {}),
        dimensions=[d for s in check["sheets"] for d in s["linear"]],
        field_verified=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["model", "design", "folder", "capture"]:
        parser.add_argument(name, type=Path)
    parser.add_argument("--weather", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(**vars(args)), indent=2, allow_nan=False))
