"""Read-only release gate between native authoring and simulation or plotting."""

from collections import defaultdict
import math

from bsa import revit_services
from bsa.module_contract import read_json
from bsa.source_refs import file_hash
from . import air_tables, continuity, joint_check


AIR_TYPES = {
    "S": "SupplyAir",
    "E": "ReturnAir",
    "X": "ExhaustAir",
    "OA": "SupplyAir",
    "EA": "ExhaustAir",
}
PIPE_TYPES = {"L": "SS Liquid", "G": "SS Gas", "C": "SS Condensate"}


def intended(nodes, ducts):
    """Walk the design in the direction of its equipment, independently of the RVT."""
    adjacency = defaultdict(list)
    for mark, d in ducts.items():
        for side, end in (("a", "b"), ("b", "a")):
            adjacency[d[side]].append((mark, d[end], side))
    result = {}
    for tag, node in nodes.items():
        if node["kind"] != "terminal":
            continue
        if len(adjacency[tag]) != 1:
            raise ValueError("Expected one design branch on " + tag)
        name, owner, side = adjacency[tag][0]
        edge = ducts[name]
        service = edge["system"]
        if (service, side) not in (("S", "b"), ("E", "a"), ("X", "a")):
            raise ValueError("Conflicting terminal service at " + tag)
        visited = {tag}
        route = [tag, name, owner]
        while nodes[owner]["kind"] != "AHU":
            if owner in visited or nodes[owner]["kind"] not in ("joint", "heater"):
                raise ValueError("Unknown or repeated design passage at " + owner)
            visited.add(owner)
            upstream = [
                (k, m)
                for k, m, s in adjacency[owner]
                if s == side
                and ducts[k]["system"] == service
                and ducts[k].get("circuit") == edge.get("circuit")
            ]
            if len(upstream) != 1:
                raise ValueError(
                    "Ambiguous design path upstream of " + tag + " at " + owner
                )
            k, owner = upstream[0]
            route.extend([k, owner])
        result[tag] = dict(
            owners=route, equipment=owner, branch=name, target_m3h=edge["q"]
        )
    return result


def duty(mark, actual, target):
    if (
        type(actual) not in (int, float)
        or not actual > 0
        or not target > 0
        or not abs(actual - target) <= continuity.DUTY_TOLERANCE
    ):
        raise ValueError(f"{mark} / model {actual} m3/h, design {target} m3/h")


def room_settings(plan, capture):
    """Read the whole native room field, including the programme and controls."""
    rooms = [r for level in plan.get("levels", []) for r in level.get("boundaries", [])]
    if not any(r.get("program") or r.get("control") for r in rooms):
        return {}
    expected = {
        r["key"]: " || ".join(
            r[k] for k in ("target", "program", "control") if r.get(k)
        )
        for r in rooms
    }
    actual = {}
    for row in capture.get("enclosures", []):
        if row.get("kind") != "Room":
            continue
        k = row["number"]
        if k in actual or "unavailable" in row:
            raise ValueError("Ambiguous native room " + k)
        actual[k] = row.get("remarks")
    if len(rooms) != len(expected) or expected.keys() != actual.keys():
        raise ValueError("Changed room setting inventory")
    for k, value in expected.items():
        if value != actual[k]:
            raise ValueError("Reopened room remarks differ at " + k)
    return dict(
        room_remarks=dict(
            rooms=len(rooms),
            programmes=sum(bool(r.get("program")) for r in rooms),
            controls=sum(bool(r.get("control")) for r in rooms),
        )
    )


def verify(plan, capture, graph, *, legacy_remarks=False):
    """Require bijective face coverage, with no unrequested branches or owners."""
    expected = intended(plan["nodes"], plan["ducts"])
    services = plan.get("services", {})
    pipes = services.get("pipes", {})
    owners, ports = joint_check.index(capture)
    tags = {e["mark"]: e for e in owners.values()}
    identifiers = [
        *plan["nodes"],
        *plan["ducts"],
        *pipes,
        *services.get("equipment", {}),
    ]
    if (
        capture["link_instances"]
        or capture["frame"] != "shared"
        or len(tags) != len(owners)
        or len(identifiers) != len(tags)
        or set(identifiers) != set(tags)
        or any(
            e["pinned"] or e["grouped"] or not e["connectors"] for e in owners.values()
        )
    ):
        raise ValueError("Native inventory differs from the standalone service graph")
    for fan in plan.get("fans", {}).values():
        unit = fan["unit"]
        if tags[unit].get("comment") != plan["nodes"][unit]["selection"]:
            raise ValueError(
                "Changed native fan selection or control setting at " + unit
            )
    seen = set()
    for table, air in ((plan["ducts"], True), (pipes, False)):
        for mark, r in table.items():
            owner = tags[mark]
            section = r["mm"] if air else r["nominal_mm"]
            cls = AIR_TYPES[r["system"]] if air else "OtherPipe"
            if (
                owner["role"] != ("DuctCurves" if air else "PipeCurves")
                or len(owner["connectors"]) != 2
                or not abs(owner["length_m"] - math.dist(r["start"], r["end"])) <= 1e-5
            ):
                raise ValueError("Wrong run class, length or port count at " + mark)
            if air:
                duty(mark, owner.get("flow_m3h"), r["q"])
            for side, end, sense in (("a", "start", "In"), ("b", "end", "Out")):
                where = mark + " / " + side + " to " + r[side]
                candidates = [
                    p
                    for p in owner["connectors"]
                    if math.dist(r[end], p["origin_m"]) < 0.0001
                ]
                if len(candidates) != 1:
                    raise ValueError("Missing or ambiguous design position at " + where)
                p = candidates[0]
                key = owner["unique_id"], p["id"]
                if (
                    p["shape"] != "Round"
                    or not abs(p["diameter_mm"] - section) <= 0.01
                    or not p["system_id"]
                    or not p["system_type_id"]
                    or p["domain"] != ("DomainHvac" if air else "DomainPiping")
                    or not air
                    and p["system_type"] != PIPE_TYPES[r["service"]]
                ):
                    raise ValueError("Wrong duct or pipe service or size at " + where)
                try:
                    other = joint_check.face(
                        key,
                        ports,
                        dict(
                            ports=[p],
                            classification=cls,
                            type_id=p["system_type_id"],
                            system_type=p["system_type"],
                        ),
                    )
                except ValueError as error:
                    raise ValueError(f"{where} / {error}") from error
                q = ports[other]
                if (
                    key in seen
                    or other in seen
                    or owners[other[0]]["mark"] != r[side]
                    or q["system_id"] != p["system_id"]
                ):
                    raise ValueError("Wrong, repeated or split joint at " + where)
                seen.update([key, other])
                if air:
                    duty(where, p["flow_m3h"], r["q"])
                    duty(where, q["flow_m3h"], r["q"])
                    if p["direction"] != sense or q["direction"] != (
                        "Out" if sense == "In" else "In"
                    ):
                        raise ValueError("Air direction disagrees at " + where)
                    if r[side] in expected:
                        if (
                            owners[other[0]]["role"] != "DuctTerminal"
                            or q["flow_configuration"] != "Preset"
                        ):
                            raise ValueError("Missing terminal control on " + where)
                        duty(where, q["assigned_flow_m3h"], r["q"])
    if seen != ports.keys() or graph["reciprocal_pairs"] * 2 != len(ports):
        raise ValueError("Unaccounted or extra native service ports")
    if graph["faults"] or graph["pending"]:
        raise ValueError("Unresolved physical circuit. See physical-paths.json")
    reached = {}
    for row in graph["paths"]:
        tag = row["terminal"]["mark"]
        route = [x["mark"] for x in row["steps"][::2]] + [row["equipment"]["mark"]]
        if tag in reached or tag not in expected or route != expected[tag]["owners"]:
            raise ValueError("Directed trace differs from design at " + tag)
        reached[tag] = route
    if reached.keys() != expected.keys():
        raise ValueError(
            "Missing equipment paths on "
            + str(sorted(expected.keys() - reached.keys()))
        )
    drains = graph["condensate"]
    if (
        drains["faults"]
        or drains["pending"]
        or drains["untraced_ports"]
        or drains["warning_leads"]
        or drains["ambiguous_ports"]
    ):
        raise ValueError(
            "Incomplete condensate path, warning or grade. See physical-paths.json"
        )
    schedule = air_tables.verify_issue(
        plan, dict(items=tags, air_tables=capture["air_tables"])
    )
    if "service_design" in plan:
        from . import routed_piping

        routed_piping.schedule(plan, tags, capture["pipe_tables"])
    spatial = {} if legacy_remarks else room_settings(plan, capture)
    if "room_areas_m2" in plan:
        from bsa.roomair import frame
        from . import ceiling_reserve

        spatial["enclosures"] = frame.enclosures(
            plan["levels"], capture.get("enclosures", [])
        )
        if plan.get("ceiling_reserves") or capture.get("ceiling_reserves"):
            spatial["ceiling_reserves"] = ceiling_reserve.verify(
                plan, capture.get("ceiling_reserves", []), items=tags
            )
        if "room_layout" in plan:
            from . import room_layout

            spatial["access_zones"] = room_layout.verify_bays(
                plan, capture.get("access_zones", [])
            )
        if plan.get("soffit_edges") or capture.get("soffit_edges"):
            from . import soffit_edge

            spatial["soffit_edges"] = soffit_edge.verify(plan, capture, tags)
    return dict(
        **spatial,
        checked_ports=len(seen),
        terminal_routes=len(reached),
        terminals=expected,
        flow_cells=schedule,
        condensate_routes=len(drains["routes"]),
        scope="Reopened model duties and paths. Field delivery, performance and installation remain separate checks.",
    )


def run(plan, model, folder, revit, runner, *, source=None):
    folder.mkdir()
    evidence = revit_services.observe(model, folder, revit, runner)
    result = dict(
        native=evidence,
        status="review",
        design_accepted=False,
        source_sha256=source,
        author_sha256=file_hash(folder.parent / "reopened.json"),
    )
    try:
        capture = folder / "services.json"
        paths = folder / evidence["paths_file"]
        if (
            evidence["sha256"] != file_hash(model)
            or evidence["revit_exit_code"] != 0
            or file_hash(capture) != evidence["capture_sha256"]
            or file_hash(paths) != evidence["paths_sha256"]
            or file_hash(folder / evidence["interference_file"])
            != evidence["interference_sha256"]
        ):
            raise ValueError("Reopened issue changed or host did not exit cleanly")
        graph = read_json(paths)
        if graph["capture_sha256"] != evidence["capture_sha256"]:
            raise ValueError("Paths do not refer to the current native inventory")
        if evidence["straight_overlaps"] or evidence["skipped_runs"]:
            raise ValueError(
                "Unresolved native runs. Review service-intersections.json"
            )
        result.update(verify(plan, read_json(capture), graph), status="verified")
    except ValueError as error:
        result["reason"] = str(error)
        raise
    finally:
        revit_services.write(folder / "check.json", result)
    return result


def certificate(folder, *, files=None, staged=False):
    """Bind the saved issue to the readonly evidence again at delivery time."""
    review = folder / "NativeReview"
    path = review / "check.json"
    root = folder.resolve()
    if not path.resolve().is_relative_to(root) or not path.is_file():
        raise ValueError("Missing or external native review record")
    receipt_hash = file_hash(path)
    proof = read_json(path)
    meta = proof["native"]
    evidence = [
        (path, receipt_hash),
        (folder / ("host/Unissued.rvt" if staged else "Air.rvt"), meta["sha256"]),
        (folder / "plan.json", proof["source_sha256"]),
        (folder / "reopened.json", proof["author_sha256"]),
        (review / "services.json", meta["capture_sha256"]),
        (review / "physical-paths.json", meta["paths_sha256"]),
        (review / "service-intersections.json", meta["interference_sha256"]),
    ]
    if "warning_sha256" in meta:
        evidence.append((review / "warnings.json", meta["warning_sha256"]))
    if "airflow_cells_sha256" in meta:
        evidence.append((review / "airflow-cells.json", meta["airflow_cells_sha256"]))
    if proof["status"] != "verified" or proof["design_accepted"] is not False:
        raise ValueError("An unverified model cannot be issued")
    for p, expected in evidence:
        if (
            not p.resolve().is_relative_to(root)
            or not p.is_file()
            or file_hash(p) != expected
        ):
            raise ValueError("Missing or changed issue evidence at " + p.name)
    details = read_json(folder / "reopened.json")["placement"]["feedback"]
    if (
        details["status"] not in ("unchanged", "corrected")
        or details["checked_joints"] != meta["physical_pairs"]
        or proof["checked_ports"] != 2 * meta["physical_pairs"]
        or details["attempts"] != int(bool(details["changes"]))
        or (details["status"] == "corrected") != bool(details["changes"])
    ):
        raise ValueError("Unverified host corrections")
    if files is not None:
        for p, expected in evidence:
            if files.setdefault(p, expected) != expected:
                raise ValueError("Conflicting native issue identity at " + p.name)
    return dict(
        review_sha256=receipt_hash,
        **(dict(access_zones=proof["access_zones"]) if "access_zones" in proof else {}),
        **(dict(soffit_edges=proof["soffit_edges"]) if "soffit_edges" in proof else {}),
        **(dict(room_remarks=proof["room_remarks"]) if "room_remarks" in proof else {}),
        **(
            dict(ceiling_reserves=proof["ceiling_reserves"])
            if "ceiling_reserves" in proof
            else {}
        ),
        **(dict(enclosures=proof["enclosures"]) if "enclosures" in proof else {}),
        sha256=meta["sha256"],
        checked_ports=proof["checked_ports"],
        terminal_routes=proof["terminal_routes"],
        flow_cells=proof["flow_cells"],
        condensate_routes=proof["condensate_routes"],
        corrections=len(details["changes"]),
        attempts=details["attempts"],
    )


def bind_previous(folder, issue, *, files=None):
    """Legacy issues predate native review. Do not let a newer issue lose its record."""
    if "native_review" in issue or (folder / "NativeReview").exists():
        if certificate(folder, files=files) != issue.get("native_review"):
            raise ValueError("Previous issue does not match its native review")
