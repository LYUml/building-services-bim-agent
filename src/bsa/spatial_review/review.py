"""Join survey geometry, reopened component IDs and performance findings."""

import json
import re
from pathlib import Path
from collections import Counter
import shapely as sh
from shapely import affinity
from bsa import workspace
from bsa.field import spaces
from bsa.roomair import design, survey
from bsa.split_system import integration
from bsa.roomair.energy import sha
from . import bimcraft, pascal, ddc, exchange, text2bim


def find_enclosure(walls, tolerance=0.0):
    # Only use bounded faces. A convex hull would falsely include exterior recesses.
    region = sh.union_all(walls)
    if tolerance:
        region = region.buffer(tolerance, join_style="mitre")
    rings = [
        sh.Polygon(ring)
        for p in sh.get_parts(region)
        if isinstance(p, sh.Polygon)
        for ring in p.interiors
    ]
    if not rings:
        return None
    shell = sh.union_all(rings)
    return shell.buffer(tolerance, join_style="mitre") if tolerance else shell


def installed(a, items, floor):
    parts = []
    for key, node in a["nodes"].items():
        if node["floor"] != floor:
            continue
        obj = items[key]
        x, y, z = obj["xyz"]
        depth, width, height = node["size"]
        lower = z - height / 2
        if "diffuser" in node:
            panel = node["diffuser"]
            depth = max(depth, panel["module_mm"] / 1000)
            width = max(width, panel["module_mm"] / 1000)
            lower -= (panel["projection_mm"] + panel.get("extension_mm", 0)) / 1000
        footprint = sh.box(x - depth / 2, y - width / 2, x + depth / 2, y + width / 2)
        parts.append(
            bimcraft.Prism(
                key,
                "Unit" if key.startswith("U") else "Terminal",
                affinity.rotate(
                    footprint, obj["rotation"], origin=(x, y), use_radians=True
                ),
                lower,
                z + height / 2,
                True,
            )
        )
    for key, d in a["ducts"].items():
        if a["nodes"][d["a"]]["floor"] != floor:
            continue
        obj = items[key]
        p, q = (v["xyz"] for v in obj["ports"])
        radius = obj["mm"] / 2000
        if abs(p[2] - q[2]) > 0.0002:
            raise ValueError("Check nonhorizontal run " + key)
        footprint = sh.LineString([p[:2], q[:2]]).buffer(radius, cap_style="flat")
        parts.append(
            bimcraft.Prism(
                key, "Duct envelope", footprint, p[2] - radius, p[2] + radius, True
            )
        )
    return parts


def service_holds(add, key, items, system, annual):
    """Create viewpoints on the affected pipes and coil using actual Revit identities."""
    num = key[1:]
    if study := annual.get("indoor_height"):
        from bsa.split_system import indoor_height

        record = study["circuits"][key]
        add(
            "indoor_height",
            ["U" + num],
            items["U" + num]["xyz"],
            indoor_height.reason(record),
            ["HVAC", "Architecture"],
            ["Unit", "Ceiling"],
            zone=key,
            circuit=record,
            source=study["source"],
            assumption=study["study"],
        )
    if winter := annual.get("winter_duty"):
        record = winter["circuits"][key]
        add(
            "winter_duty",
            ["U" + num, "O" + num],
            items["U" + num]["xyz"],
            record.get(
                "reason",
                "Check coincident wet bulb, piping corrections, airflow and defrost at design conditions.",
            ),
            ["HVAC", "Performance"],
            ["Unit", "Coil"],
            zone=key,
            basis=winter["basis"],
            outdoor_db_c=winter["outdoor_db_c"],
            outdoor_wb_c=winter["outdoor_wb_c"],
            circuit=record,
            weather=annual.get("winter_weather", {}).get("circuits", {}).get(key),
        )
    sleeve = annual["services"]["rooms"][key].get("sleeve", {})
    if partition := annual["services"]["rooms"][key].get("partition"):
        add(
            "internal_opening",
            [kind + num for kind in ("C", "L", "G")],
            partition["centre_m"],
            f"Proposed opening via {partition['via']}. Confirm access, structure and fire stopping.",
            ["HVAC", "Structure"],
            ["Pipe", "Opening"],
            zone=key,
            partition=partition,
        )
    if head := sleeve.get("window_heads"):
        near = system["service_routes"][key]["slot"]["anchor"]
        add(
            "window_head",
            [kind + num for kind in ("C", "L", "G")],
            [*near, sum(sleeve["band_m"]) / 2],
            f"Window head gap {head['minimum_m'] * 1000:.1f} mm. Review structure and fire stopping before the proposed wall cut.",
            ["HVAC", "Structure"],
            ["Pipe", "Opening"],
            zone=key,
            band_m=sleeve["band_m"],
            host_ids=sleeve["host_ids"],
            **head,
        )
    parent = annual["services"]["rooms"][key].get("zone_key", key)
    point = annual.get("cooling_basis", {}).get("rooms", {}).get(parent, {})
    state = point.get("coil_state")
    if not state:
        return
    warnings = {}
    for mode in ("base", "near_rating", "reference", "alternative", "initial"):
        for line in (annual.get(mode) or {}).get("warnings", []):
            if (
                re.search(
                    r"\b" + re.escape(parent) + r" PTHP (?:HEATING|COOLING) COIL\b",
                    line,
                    re.I,
                )
                and "flow rate per watt" in line.lower()
            ):
                warnings.setdefault(mode, []).append(line)
    if warnings or state["corrected"]:
        reasons = []
        if warnings:
            reasons.append("Airflow per unit capacity is outside the simulation range.")
        if state["corrected"]:
            reasons.append("Check the bypass sensitivity against gross coil data.")
        add(
            "coil_rating",
            ["U" + num, "O" + num],
            items["U" + num]["xyz"],
            " ".join(reasons),
            ["HVAC", "Performance"],
            ["Unit", "Coil"],
            zone=key,
            indoor=point["indoor"],
            outdoor=point["outdoor"],
            book=point["book"],
            chart=point["chart"],
            page=point["page"],
            warnings=warnings,
            coil_state=state,
            verified_rating=False,
        )


def evaluate(m, levels, a, receipt, rows, annual):
    items = integration.lookup(receipt)
    floors = spaces.parse(m)
    summary = []
    findings = []

    def add(rule, ids, at, message, pair, systems, **evidence):
        uids = [items[key]["uid"] for key in ids if key in items]
        findings.append(
            dict(
                level=lv["id"],
                rule=rule,
                ids=ids,
                uids=uids,
                at=at,
                message=message,
                disciplines=pair,
                systems=systems,
                evidence=evidence,
            )
        )

    by = {t["key"]: t for t in rows}
    for i, lv in enumerate(levels):
        source = floors[lv["id"]]
        zones = {e["id"]: e["p"] for e in source if e["category"] == "area"}
        background = [
            e
            for e in source
            if e["kind"] in {"WALL", "COLUMN", "WINDOW", "DOOR", "ENTRANCE_DOOR"}
        ]
        walls = [e["p"] for e in background]
        stairs = [e["p"] for e in source if e["kind"] == "STAIRS"]
        shell = find_enclosure(walls)
        supplied = sh.union_all(
            [
                e["p"]
                for e in source
                if e["category"] == "area" and e["kind"] not in spaces.OUTDOOR
            ]
        ).difference(sh.union_all(walls))

        def completeness(boundary):
            if boundary is None or not supplied.area:
                return None
            return min(1.0, supplied.intersection(boundary).area / supplied.area)

        raw = covered = completeness(shell)
        tolerance = 0
        if raw is None or raw < 0.995:
            trial = find_enclosure(walls, 0.0001)
            fraction = completeness(trial)
            if fraction and fraction > (raw or 0):
                tolerance = 0.1
                covered, shell = fraction, trial
        partition = pascal.coverage(zones, walls, shell, stairs)
        if covered is None:
            partition["coverage_status"] = "unknown"
        elif covered < 0.995:
            partition["coverage_status"] = "partial"
        elif tolerance:
            partition["coverage_status"] = "tolerance_required"
        for q in partition["checks"]:
            message = (
                "Room footprints overlap on clear floor."
                if q["rule"] == "zones_overlap"
                else "Enclosed clear floor has no area claim."
            )
            add(
                q["rule"],
                q["ids"],
                [*q["xy"], lv["z"] + 0.1],
                message,
                ["Architecture"] * 2,
                ["Room", "Room" if q["rule"] == "zones_overlap" else "Enclosure"],
                area_m2=q["area_m2"],
                equivalent_width_m=q["equivalent_width_m"],
            )
        shapes = installed(a, items, i)
        if annual.get("services"):
            for key, node in a["services"]["equipment"].items():
                if node["floor"] != i:
                    continue
                x, y, z = items[key]["xyz"]
                w, d, h = node["size"]
                outer = affinity.rotate(
                    sh.box(x - w / 2, y - d / 2, x + w / 2, y + d / 2),
                    items[key]["angle"],
                    origin=(x, y),
                    use_radians=True,
                )
                shapes.append(
                    bimcraft.Prism(key, "Unit", outer, z - h / 2, z + h / 2, True)
                )
            surveyed = annual["services"]["noise"]
            noise = surveyed.get(lv["id"]) or surveyed["combined"]
            if noise["status"] != "pass":
                sources = ["O" + r["key"][1:] for r in lv["rooms"]]
                add(
                    "outdoor_noise",
                    sources,
                    items[sources[0]]["xyz"],
                    "Review combined cooling noise at the critical receiver.",
                    ["HVAC", "Performance"],
                    ["Outdoor", "Noise"],
                    receiver=noise.get("critical"),
                    dba=noise.get("worst_dba"),
                )
        parts = len(shapes)
        if "balanced_ventilation" in a:
            from bsa.split_system import outdoor_air

            cuts = a["levels"][i]["air_openings"]
            outdoor_air.verify_cuts(cuts, receipt["survey"]["air_openings"])
            background = list(outdoor_air.wall_parts(background, cuts))
            for cut in cuts:
                probe = cut.get("probe", cut["duct"])
                note = "Proposed outdoor air opening. Check structure, fire stopping and weather protection."
                if probe.startswith("TG"):
                    note = "Proposed transfer grille. Confirm free area, airflow direction, structure, fire and acoustic separation."
                elif probe.startswith("IP"):
                    note = "Independent exhaust through a proposed partition cut. Check structure, compartmentation and fire stopping."
                add(
                    "ventilation_opening",
                    [cut["duct"]],
                    cut["centre_m"],
                    note,
                    ["HVAC", "Architecture"],
                    ["Duct", "Wall"],
                    wall=cut["guid"],
                    opening_m=cut["opening_m"],
                    **({"probe": probe} if "probe" in cut else {}),
                )
        shapes.extend(
            bimcraft.Prism(e["id"], e["kind"], e["p"], e["z"], e["z"] + e["h"], False)
            for e in background
        )
        data = bimcraft.inspect(shapes)
        for hit in data["hits"]:
            add(
                "envelope_intersection",
                hit["ids"],
                hit["at"],
                "Review equipment or duct reservation against surveyed opening, column or wall.",
                ["HVAC", "Architecture"],
                hit["systems"],
                largest_intersection_m3=hit["volume_m3"],
                height_m=hit["overlap_height_m"],
            )
        summary.append(
            dict(
                level=lv["id"],
                rooms=len(zones),
                objects=parts,
                obstacles=len(background),
                raw_enclosure_coverage=raw,
                enclosure_coverage=covered,
                edge_tolerance_mm=tolerance,
                coverage_status=partition["coverage_status"],
                candidate_pairs=data["candidates"],
                intersections=len(data["hits"]),
            )
        )
        for r in lv["rooms"]:
            key = r["key"]
            num = key[1:]
            t = by[key]
            q = annual["base"]["zones"][r.get("zone_key", key)]

            def issue(tag, description, **details):
                add(
                    tag,
                    ["S" + num, "U" + num, "R" + num],
                    items["S" + num]["xyz"],
                    description,
                    ["HVAC", "Performance"],
                    ["Supply", tag],
                    zone=key,
                    source_area=r["id"],
                    **details,
                )

            if annual.get("services"):
                s = annual["services"]["rooms"][key]
                service_holds(add, key, items, a, annual)
                states = annual.get("distribution", {}).get(key, {})
                if "filter" in states.get("review", []):
                    issue(
                        "filter_reach",
                        "High fan coverage below the project target under filter loading.",
                        distribution=states,
                        loaded_lps=s["air"]["dirty_lps"],
                        field_verified=False,
                    )
                if s["condensate"]["status"] != "pass":
                    add(
                        "drain_capacity",
                        ["C" + num, "T" + num],
                        items["C" + num]["end"],
                        "Gravity branch capacity below design discharge.",
                        ["HVAC", "Drainage"],
                        ["Condensate", "Air break"],
                        zone=key,
                    )
                if s["air"]["status"] != "pass":
                    issue(
                        "operating_point",
                        "Review filter allowance, sound or delivered flow.",
                        air=s["air"],
                    )
                low = s["air"].get("low_fan")
                if low:
                    from bsa.split_system.low_speed import status

                    state = status(low)
                    if state == "Model":
                        state = t.get("low_duty", {}).get("status", state)
                    if state == "Model" and {"clean", "loaded"}.intersection(
                        states.get("review", [])
                    ):
                        state = "Check"
                    if state != "Model":
                        issue(
                            "low_fan_reach",
                            "Review L fan coverage with both clean and loaded filters."
                            if state == "Check"
                            else "Confirm the L fan duty outside the supported pressure curves.",
                            state=state,
                            clean=low["clean"],
                            loaded=low["loaded"],
                            setout=t.get("low_duty") or states or None,
                            field_verified=False,
                        )
            if not t["geometry_screen"]:
                issue(
                    "reach",
                    "Confirm the supply location and uncovered perimeter.",
                    coverage=t["coverage"],
                    ratio=t["throw_ratio"],
                )
            speeds = [
                row["q_lps"] for row in t["speed_checks"] if row["status"] != "pass"
            ]
            if speeds:
                issue(
                    "speed_range",
                    "Check reduced or alternate speed operation.",
                    flow_lps=speeds,
                )
            if "ground_review" in annual:
                ground = annual["ground_review"]
                zone = r.get("zone_key", key)
                check = ground["rooms"].get(zone)
                if (
                    ground.get("reason")
                    or check
                    and check["coupled"]["status"] != "pass"
                ):
                    issue(
                        "ground_contact",
                        ground.get(
                            "reason",
                            "Comfort or unmet time under ground coupling requires review. Confirm the slab and soil.",
                        ),
                        ground=check,
                    )
            if "partition_review" in annual:
                walls = annual["partition_review"]
                zone = r.get("zone_key", key)
                check = walls.get("rooms", {}).get(zone)
                fallback = {
                    tag: f["reason"]
                    for tag, f in walls["faces"].items()
                    if f["zone"] == zone and "reason" in f
                }
                if fallback or (check and check["study"]["status"] != "pass"):
                    issue(
                        "partition_mass",
                        "Check interior wall coverage and thermal properties against occupied comfort.",
                        comparison=check,
                        unresolved_faces=fallback,
                        field_verified=False,
                    )
            extra = annual["base"].get("comfort_hours", {}).get(r.get("zone_key", key))
            note = ""
            if extra:
                from bsa.roomair.comfort_hours import detail

                test = "comfort" if q["comfort"]["status"] != "pass" else "sensitivity"
                note = " " + detail(extra[test])
            if q["comfort"]["status"] != "pass" or not q["unmet_pass"]:
                issue(
                    "comfort",
                    "Review proposed controls, loads and exposure." + note,
                    occupied=q["comfort"],
                    unmet_h=q["unmet_heating_h"] + q["unmet_cooling_h"],
                )
            elif q["sensitivity"]["status"] != "pass":
                issue(
                    "air_speed_sensitivity",
                    "Confirm occupied-zone air speed. The sensitivity case misses the comfort target or has incomplete evidence."
                    + note,
                    sensitivity=q["sensitivity"],
                )
    counts = Counter()
    for f in sorted(findings, key=lambda q: (q["rule"], q["level"], q["ids"], q["at"])):
        key = " / ".join([f["rule"], str(f["level"]), *f["ids"]])
        counts[key] += 1
        f["key"] = key + (" / " + str(counts[key]) if counts[key] > 1 else "")
    return dict(
        levels=summary,
        issues=findings,
        grouped=ddc.summarize(findings),
        occurrence=dict(Counter(v["rule"] for v in findings)),
        envelope_review="review"
        if any(q["coverage_status"] != "measured" for q in summary)
        else "measured",
        scope="Partial check of bounded room faces, vertical extrusions and reopened mechanical reservations. Unbounded floor, curved ducts, service sweep, linked models, local air movement and construction approval require independent evidence.",
        construction_approved=False,
    )


def load(path):
    return json.loads(Path(path).read_bytes().decode("utf-8-sig"))


def verify_coil_logs(folder, annual):
    """Match the source diagnostics even when the warning count is unchanged."""
    from bsa.roomair.annual import reviewed_warnings

    for mode in ("base", "near_rating", "reference", "alternative", "initial"):
        if not annual.get(mode):
            continue
        error = folder / mode / "eplusout.err"
        proof = error.with_name("completion.json")
        if not all(
            workspace.allowed(path)
            and path.is_file()
            and path.resolve().is_relative_to(folder.resolve())
            for path in (error, proof)
        ):
            raise ValueError("Missing EnergyPlus coil diagnostics " + mode)
        done = load(proof)
        expected = done["artifacts"][error.name]
        if (
            done["completion_verified"] is not True
            or done["status"] != annual[mode]["completion"]
            or sha(error) != expected
            or reviewed_warnings(error) != annual[mode]["warnings"]
            or sha(error) != expected
        ):
            raise ValueError("EnergyPlus diagnostics changed " + mode)


def publish(d, identity, analysis, items):
    lookup = {v["uid"]: k for k, v in items.items()}
    d.mkdir(exist_ok=False, parents=True)
    bcf = d / "Coordination.bcf"
    readback = exchange.export(bcf, identity, analysis["issues"], lookup)
    analysis.update(bcf_sha256=sha(bcf), topics_reopened=readback["count"])
    path = d / "review.json"
    with path.open("x", encoding="utf8") as fp:
        json.dump(analysis, fp, indent=2, allow_nan=False)
    return dict(
        review=str(path),
        bcf=str(bcf),
        topics=readback["count"],
        occurrence=analysis["occurrence"],
        coverage=analysis["envelope_review"],
        construction_approved=False,
    )


def run(model, brief, issued, out):
    if Path(model).suffix.lower() == ".ifc":
        from bsa.split_system.ifc_survey import dispatch

        return dispatch(
            "review",
            model,
            brief,
            out,
            lambda prepared: run(prepared, brief, issued, out),
        )
    d = Path(issued).resolve()
    result = Path(out).resolve()
    paths = [
        Path(model),
        Path(brief),
        d / "plan.json",
        d / "Air.rvt",
        d / "reopened.json",
        d / "energy/annual.json",
    ]
    if not workspace.intake_output(result) or not all(
        workspace.allowed(v) for v in [*paths, d / "issue.json"]
    ):
        raise ValueError("Project inputs and fresh review directory required")
    info = load(d / "issue.json")
    keys = ["Model", "Brief", "Proposal", "Revit", "Readback", "Annual"]
    before = [sha(v) for v in paths]
    if before != [info["sha256"][k] for k in keys]:
        raise ValueError("Changed issue inputs")
    m, b, p, receipt, annual = [load(paths[i]) for i in [0, 1, 2, 4, 5]]
    revised = "revision" in p
    if revised != ("revision" in info) or revised != ("Revision" in info["sha256"]):
        raise ValueError("Missing or unexpected split revision")
    design.check_scope(m, b, before)
    siting = p.get("control_study", {}).get("siting")
    cfg = b.get("split") or {}
    opening_study = cfg.get("window_head_study") or cfg.get("adjacent_service")
    content = ""
    if (
        "ifc_scope" in m
        or "outlet_review" in p
        or siting is not None
        or "near_rating" in annual
        or opening_study
        or "distribution" in info
        or "operating_hours" in b.get("simulation", {})
        or "electricity_basis" in b.get("simulation", {})
        or cfg
        or revised
    ):
        from pypdf import PdfReader

        pdf = d / "Performance.pdf"
        if not workspace.allowed(pdf) or sha(pdf) != info["report_sha256"]:
            raise ValueError("Changed performance report")
        content = " ".join(t.extract_text() for t in PdfReader(pdf).pages)
        paths.append(pdf)
        before.append(info["report_sha256"])
        keys.append("Report")
    if revised:
        from bsa.split_system import revision

        change = revision.load(d, "revision.json")
        if sha(change) != info["sha256"]["Revision"]:
            raise ValueError("Changed split revision")
        paths.append(change)
        before.append(info["sha256"]["Revision"])
        keys.append("Revision")
        revision.verify_current(load(change), info, p, annual, b, receipt, content)
    if "ifc_scope" in m:
        from bsa.split_system import room_scope

        if info["sha256"].get("IFC") != m["ifc_sha256"]:
            raise ValueError("Changed IFC")
        room_scope.verify_report(content, m["ifc_scope"])
    design.validate(b)
    from bsa.split_system import winter_weather

    weather_selection = winter_weather.requested(b)
    if weather_selection:
        from bsa.split_system.revision import load as bound_file

        b = winter_weather.prepare(b, bound_file(d, "energy/base/climate.epw"))
    if "electricity_basis" in b.get("simulation", {}):
        from bsa.roomair import electricity

        electricity.verify_report(content, annual)
    levels = survey.prepare(m, b)
    rooms = survey.flatten(levels)
    if "control_study" in b:
        from bsa.roomair import controls

        b, reconstructed = controls.study(d / "Control", m, b, p, rooms)
        if p != json.loads(json.dumps(reconstructed, allow_nan=False)):
            raise ValueError("Changed control proposal")
        controls.verify_final(p, receipt, annual, b)
        if "sheets" in info:
            from bsa.roomair import control_report

            control_report.verify_report(content, p["control_study"])
    elif "control_study" in p:
        raise ValueError("Missing control authority")
    rows, a = integration.compile_submission(m, b, p, levels, rooms)
    measured, service = integration.replay(m, b, levels, rooms, a, rows, receipt)
    from bsa.split_system import parallel

    thermal_rooms = rooms
    equipment, settings = parallel.thermal(rooms, measured, b)
    levels, rooms = parallel.mechanical(levels, a)
    if service:
        from bsa.split_system import indoor_height

        if (
            "indoor_height" in info
            or "indoor_height" in p
            or "ceiling_study" in b.get("ifc", {})
            or indoor_height.TITLE in content
        ):
            check = indoor_height.validate(p, m, b, rooms, measured, a, receipt)
            if info.get("indoor_height") != check or not set(
                indoor_height.failed(dict(indoor_height=check))
            ).issubset(info["checks_failed"]):
                raise ValueError("Reopened indoor installation differs from issue")
            indoor_height.verify_report(content, check)
            annual["indoor_height"] = check
    if "circuit_map" in a:
        if (
            info.get("circuits") != len(measured)
            or info["rooms"] != len(equipment)
            or info.get("service_zones") != p["service_zones"]
        ):
            raise ValueError("Changed issued circuit or room count")
        parallel.verify_report(content, measured)
    if "outlet_review" in p:
        from bsa.split_system import reach

        reach.verify(content, integration.verify_reach(p, rooms, measured, b))
    if "room_program" in b:
        from bsa.roomair import program

        program.verify_native(receipt, rows)
        if "operating_hours" in b.get("simulation", {}):
            from bsa.roomair import operation

            program.verify_report(content, annual["base"]["zones"])
            operation.verify_report(content, annual["base"])
            if "comfort_hours" in annual["base"]:
                from bsa.roomair import comfort_hours

                comfort_hours.verify_report(content, annual)
            operation.check_receipt(info, annual["base"], measured)
    if service:
        from bsa.roomair.annual import replay_base
        from bsa.split_system import wind

        replay_base(d / "energy", thermal_rooms, equipment, settings, annual)
        from bsa.roomair import slab, partition, partition_report

        partitions = partition.prepare(m, b, thermal_rooms)
        if partition.active(partitions):
            replay_base(
                d / "energy",
                thermal_rooms,
                equipment,
                settings,
                annual,
                mode="partition",
                partitions=partitions,
            )
        evidence = partition.summary(partitions, annual)
        if info.get("partition_review") != evidence or (
            evidence is None and partition_report.TITLE in content
        ):
            raise ValueError("Partition review differs from source and simulation")
        if evidence is not None:
            annual["partition_review"] = evidence
            partition_report.verify(content, evidence)

        ground = slab.prepare(m, b, thermal_rooms)
        if slab.active(ground):
            replay_base(
                d / "energy",
                thermal_rooms,
                equipment,
                settings,
                annual,
                mode="ground",
                ground=ground,
            )
        evidence = slab.summary(ground, annual)
        if info.get("ground_review") != evidence or (
            evidence is None and slab.TITLE in content
        ):
            raise ValueError("Ground review differs from source and simulation")
        if evidence is not None:
            annual["ground_review"] = evidence
            slab.verify(content, evidence)
        if "sheets" in info or "reference" in annual:
            from bsa.roomair.annual import replay_comparisons

            replay_comparisons(d / "energy", thermal_rooms, equipment, settings, annual)
        if annual.get("cooling_basis", {}).get("rooms") and not annual.get(
            "near_rating"
        ):
            raise ValueError("Missing annual cooling sensitivity")
        if "control_study" in b or "near_rating" in annual:
            from bsa.split_system import rating, coil_state

            expected = rating.estimate(equipment, settings)
            points = expected["rooms"]
            replay_base(
                d / "energy",
                thermal_rooms,
                equipment,
                settings,
                annual,
                mode="near_rating",
                cooling=points,
            )
            rating.finish(d / "energy", dict(annual, cooling_basis=expected))
            actual = annual["cooling_basis"]
            # Earlier issues predate the air-state record. Replay their unchanged
            # sensitivity only when it needs no correction.
            if "facade_context" not in m and not any(
                "coil_state" in r for r in actual["rooms"].values()
            ):
                for r in points.values():
                    if not r["coil_state"]["corrected"]:
                        r.pop("coil_state")
            else:
                verify_coil_logs(d / "energy", annual)
            if actual != expected:
                raise ValueError("Cooling sensitivity differs from reopened duties")
            rating.verify_review(content, expected)
            coil_state.verify(content, expected)
        if opening_study:
            from bsa.split_system import facade

            facade.verify_report(content, service["rooms"])
        service["wind"] = wind.evaluate(m, b, service, receipt, annual, d / "energy")
        if siting is not None:
            from bsa.split_system import wind_design

            wind_design.verify(p, service, b, annual, d / "energy")
            wind_design.verify_report(content, siting)
            if info.get("outdoor_siting") != wind_design.receipt(siting):
                raise ValueError("Changed outdoor siting receipt")
        if (
            not workspace.allowed(d / "services.json")
            or sha(d / "services.json") != info["sha256"]["Services"]
            or service != load(d / "services.json")
        ):
            raise ValueError("Stale service review")
        annual["services"] = service
        if cfg:
            from bsa.split_system import winter

            annual["winter_duty"] = winter.study(measured, service, b)
            if info.get("winter_duty") != annual["winter_duty"]:
                raise ValueError(
                    "Winter catalogue decision differs from reopened circuits"
                )
            winter.verify_report(content, annual["winter_duty"])
            if (
                weather_selection
                or "winter_weather" in info
                or winter_weather.TITLE in content
            ):
                annual["winter_weather"] = winter_weather.screen(
                    b,
                    annual["winter_duty"],
                    d / "energy/base/climate.epw",
                    selected=weather_selection,
                )
                if info.get("winter_weather") != annual["winter_weather"]:
                    raise ValueError(
                        "Winter weather evidence differs from the project climate"
                    )
                winter_weather.verify_report(content, annual["winter_weather"])
        if revised:
            from bsa.split_system import outdoor_change

            outdoor_change.verify_current(load(change), service, annual, receipt)
        if "balanced_ventilation" in service:
            from bsa.split_system import outdoor_air, outdoor_sheets

            vent = service["balanced_ventilation"]
            air_summary = outdoor_air.annual(vent, annual)
            if info.get("balanced_ventilation") != air_summary or info[
                "traced"
            ] != 2 * len(measured) + len(vent["circuits"]):
                raise ValueError("Changed ventilation duty or terminal inventory")
            outdoor_sheets.verify_report(content, vent, air_summary)
        elif "balanced_ventilation" in info:
            raise ValueError("Unexpected dedicated ventilation")
        from bsa.split_system import distribution

        if cfg or "distribution" in info:
            checks = distribution.assess(rooms, measured, b)
            annual["distribution"] = checks
        if (
            "Report" in keys
            and distribution.TITLE in content
            and "distribution" not in info
        ):
            raise ValueError("Missing installed distribution results")
        if "distribution" in info:
            if checks != info["distribution"]:
                raise ValueError("Distribution differs from the installed system")
            distribution.verify(content, checks)
            from bsa.split_system import revision, sheet_sets

            for i, level in enumerate(sheet_sets.paginate(levels), 1):
                tag = f"M-{i:03d}"
                record = load(revision.load(d, tag + ".json"))
                from bsa.roomair import sheet

                export = revision.load(d, tag + "/reopened/source-export.dxf")
                sheet.verify_duty(
                    export, record["sheet"], level, measured, receipt["items"], annual
                )
                if "ifc_rooms" in m:
                    sheet.verify_ifc_text(export, record["sheet"], m, level, False)
                if "room_program" in b:
                    program.verify_sheet(export, record["sheet"], level, annual)
                if "control_study" in b:
                    from bsa.roomair import control_report, zoned_control

                    control_report.verify_sheet(
                        export, record["sheet"], level, annual, legacy=True
                    )
                    zoned_control.verify_sheet(export, record["sheet"], level, annual)
                distribution.verify_sheet(
                    export,
                    record["sheet"],
                    level,
                    checks,
                )
        if "sheets" in info:
            from bsa.split_system import detail

            detail.replay(d, info, levels, integration.lookup(receipt))
            from bsa.split_system import outdoor_sheets, schematic, sheet_sets

            outdoor_sheets.replay(
                d, info, m, levels[0], service.get("balanced_ventilation")
            )
            schematic.replay(
                d,
                info,
                m,
                sheet_sets.paginate(levels),
                service,
                receipt,
                annual,
                content,
            )
    analysis = evaluate(m, levels, a, receipt, measured, annual)
    if before != [sha(v) for v in paths]:
        raise ValueError("Source changed during review")
    analysis["input_sha256"] = dict(zip(keys, before))
    return publish(result, str(m["building"]), analysis, integration.lookup(receipt))


def read_bcf(archive, out, *, receipt=None, ifc=None):
    dest = Path(out).resolve()
    if not workspace.intake_output(dest) or not all(
        workspace.allowed(p) for p in (archive, receipt, ifc) if p
    ):
        raise ValueError("Project paths required")
    lookup = {}
    sources = {
        k: Path(p)
        for k, p in (("receipt", receipt), ("ifc", ifc), ("archive", archive))
        if p
    }
    hashes = {k: sha(p) for k, p in sources.items()}
    if receipt:
        for k, v in integration.lookup(load(receipt)).items():
            if not v["uid"] or v["uid"] in lookup:
                raise ValueError("Ambiguous Revit identity")
            lookup[v["uid"]] = k
    if ifc:
        import ifcopenshell

        model = ifcopenshell.open(str(ifc))
        for v in model.by_type("IfcRoot"):
            if not v.GlobalId or v.GlobalId in lookup:
                raise ValueError("Ambiguous IFC identity")
            lookup[v.GlobalId] = f"#{v.id()} {v.is_a()} {v.Name or ''}"
    data = text2bim.inspect_bcf(archive, lookup)
    if hashes != {k: sha(p) for k, p in sources.items()}:
        raise ValueError("Changed issue inputs")
    dest.parent.mkdir(exist_ok=True, parents=True)
    with dest.open("x", encoding="utf8") as fp:
        json.dump(
            dict(
                data,
                archive_sha256=hashes["archive"],
                input_sha256=hashes,
                construction_approved=False,
            ),
            fp,
            indent=2,
        )
    return dict(
        out=str(dest),
        topics=data["count"],
        unresolved=len(data["unresolved"]),
        construction_approved=False,
    )
