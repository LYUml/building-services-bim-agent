"""Check supplied flow labels against independently sourced directed duct sections."""
from itertools import combinations
import json
import math
from pathlib import Path
import re

import ezdxf
from ezdxf.math import Vec3

from . import air_tree_flow, cad_intake
from .source_refs import file_hash as digest
from .workspace import allowed

VOLUME_RATE_UNIT = r"(?:L\s*/\s*s|m(?:³|\^?3)\s*/\s*[sh])"
FLOW = re.compile(
    r"(?:[0-9]+(?:\.[0-9]+)?\s*[x×]\s*[0-9]+(?:\.[0-9]+)?\s*mm\s*/\s*)?"
    rf"([0-9]+(?:\.[0-9]+)?)\s*({VOLUME_RATE_UNIT})(?:\s+(TOTAL))?", re.IGNORECASE,
)
FLOW_UNIT = re.compile(rf"(?<![a-z]){VOLUME_RATE_UNIT}\b", re.IGNORECASE)


def point(value):
    if len(value) != 3 or any(type(v) not in (int, float) or not math.isfinite(v) for v in value):
        raise ValueError("Expected three finite source coordinates in metres")
    return Vec3(value)


def line_points(model, handle, scale):
    entity = model.get(handle)
    if entity is None or entity.dxftype() != "LINE":
        return None
    start, end = entity.dxf.start * scale, entity.dxf.end * scale
    if not all(math.isfinite(v) for v in (*start, *end)) or start == end:
        return None
    return start, end


def point_segment_distance(anchor, points):
    start, end = points
    delta = end - start
    fraction = max(0.0, min(1.0, (anchor - start).dot(delta) / delta.magnitude_square))
    return (anchor - (start + fraction * delta)).magnitude


def matches_line(actual, expected, tolerance):
    return any(
        all((a - b).magnitude <= tolerance for a, b in zip(actual, ends))
        for ends in (expected, expected[::-1])
    )


def label_anchor(entity, scale):
    if Vec3(entity.dxf.extrusion) != Vec3(0, 0, 1):
        return None
    if entity.dxftype() == "TEXT":
        alignment, anchor, _ = entity.get_placement()
        if alignment.name in ("FIT", "ALIGNED"):
            return None
    else:
        anchor = entity.dxf.insert
    return anchor * scale if all(math.isfinite(v) for v in anchor) else None


def leader_target(model, handle, label, anchor, scale, tolerance):
    entity = model.get(handle)
    if entity is not None and entity.dxftype() == "LEADER":
        if (entity.dxf.has_arrowhead != 1 or entity.dxf.path_type != 0
                or (entity.dxf.annotation_handle or "").upper() != label.dxf.handle.upper()
                or len(entity.vertices) < 2
                or not all(math.isfinite(v) for vertex in entity.vertices for v in vertex)
                or entity.vertices[0] == entity.vertices[-1]):
            return None
        return Vec3(entity.vertices[0]) * scale
    leader = line_points(model, handle, scale)
    if leader is None:
        return None
    targets = [other for end, other in (leader, leader[::-1])
               if (anchor - end).magnitude <= tolerance]
    return targets[0] if len(targets) == 1 else None


def inspect_label(model, entry, lines, root, scale, endpoint_tolerance, label_tolerance, source_ids):
    label = model.get(entry["text_handle"])
    if label is None or label.dxftype() not in ("TEXT", "MTEXT"):
        return {"status": "pending", "reason": "label_missing_or_unsupported"}
    raw = label.dxf.text if label.dxftype() == "TEXT" else label.plain_text()
    text = raw.strip()
    value = FLOW.fullmatch(text)
    prefix = None
    if value is None:
        parts = text.split(maxsplit=1)
        if len(parts) == 2 and parts[0] in source_ids:
            prefix, body = parts
            value = FLOW.fullmatch(body)
    anchor = label_anchor(label, scale)
    if not value or anchor is None:
        return {"status": "pending", "reason": "unsupported_label_text_or_position", "text": raw}
    if entry.get("leader_handle"):
        anchor = leader_target(model, entry["leader_handle"], label, anchor, scale, endpoint_tolerance)
        if anchor is None:
            return {"status": "pending", "reason": "leader_not_uniquely_attached_to_label", "text": raw}
    unit = re.sub(r"\s+", "", value[2]).casefold().replace("³", "3").replace("^", "")
    factor = {"l/s": 1.0, "m3/s": 1000.0, "m3/h": 1000.0 / 3600.0}[unit]
    displayed = float(value[1]) * factor
    decimals = len(value[1].partition(".")[2])
    if not math.isfinite(displayed):
        return {"status": "pending", "reason": "invalid_numeric_label", "text": raw}
    candidates = sorted(section for section, ends in lines.items()
                        if point_segment_distance(anchor, ends) <= label_tolerance)
    return {"text": raw, **({"source_id_prefix": prefix} if prefix else {}),
            "anchor_m": list(anchor), "candidates": candidates,
            "shown_L_s": displayed, "is_total": bool(value[3]), "display_unit": value[2],
            "near_supply_root": (anchor - root).magnitude <= label_tolerance, "decimals": decimals,
            "rounding_L_s": 0.5 * 10 ** -decimals * factor}


def layer_names(values):
    if not isinstance(values, list) or not values or any(
        not isinstance(layer, str) or not layer.strip() for layer in values
    ):
        raise ValueError("Expected a nonempty list of drawing layer names")
    return {layer.casefold() for layer in values}


def section_candidates(model, layers, topology, nodes, scale, tolerance):
    lines = {}
    for handle, entity in model.items():
        if entity.dxftype() == "LINE" and entity.dxf.layer.casefold() in layers:
            ends = line_points(model, handle, scale)
            if ends is not None:
                lines[handle] = ends
    return {
        name: [handle for handle, ends in lines.items()
               if matches_line(ends, (nodes[edge["from"]], nodes[edge["to"]]), tolerance)]
        for name, edge in topology.items()
    }


def run(drawing, source, binding):
    drawing, source = (Path(p).resolve() for p in (drawing, source))
    inline = isinstance(binding, dict)
    paths = (drawing, source)
    if not inline:
        binding = Path(binding).resolve()
        paths += (binding,)
    if drawing.suffix.lower() != ".dxf" or not all(allowed(p) for p in paths):
        raise ValueError("Expected a saved DXF and source files in an allowed workspace")
    methods = tuple(Path(p).resolve() for p in (__file__, air_tree_flow.__file__, cad_intake.__file__))
    paths += methods
    hashes = {str(p): digest(p) for p in paths}
    basis = json.loads(source.read_text(encoding="utf-8-sig"))
    if inline:
        if set(binding) != {"centreline_layers", "label_layers", "endpoint_tolerance_m", "label_tolerance_m"}:
            raise ValueError("Inline discovery requires centreline and label layers and both metre tolerances")
        spec = dict(binding, labels="text_or_linked_leader", drawing_sha256=hashes[str(drawing)],
                    source_sha256=hashes[str(source)])
    else:
        spec = json.loads(binding.read_text(encoding="utf-8-sig"))
    base_fields = {
        "drawing_sha256", "source_sha256", "endpoint_tolerance_m", "label_tolerance_m",
        "label_layers", "labels"
    }
    schemas = (base_fields | {"sections"}, base_fields | {"centreline_layers"})
    if not isinstance(basis, dict) or set(basis) - {"required_section_labels"} != {"tree", "terminals", "nodes_m"} or set(spec) not in schemas:
        raise ValueError("Expected exact source and drawing binding fields")
    if spec["drawing_sha256"] != hashes[str(drawing)] or spec["source_sha256"] != hashes[str(source)]:
        raise ValueError("Drawing or independent source hash differs")
    tolerance = spec["endpoint_tolerance_m"]
    label_tolerance = spec["label_tolerance_m"]
    if any(type(t) not in (int, float) or not math.isfinite(t) or t <= 0
           for t in (tolerance, label_tolerance)):
        raise ValueError("Expected positive finite endpoint and label tolerances in metres")
    layers = layer_names(spec["label_layers"])
    flow = air_tree_flow.aggregate(basis["tree"], basis["terminals"])
    topology = {edge["id"]: edge for edge in flow["sections"]}
    required = basis.get("required_section_labels", [])
    if (not isinstance(required, list) or any(not isinstance(k, str) or k not in topology for k in required)
            or len(set(required)) != len(required)):
        raise ValueError("Expected a list of distinct source section IDs requiring local labels")
    nodes = {name: point(coords) for name, coords in basis["nodes_m"].items()}
    if set(nodes) != {edge[key] for edge in topology.values() for key in ("from", "to")}:
        raise ValueError("Expected coordinates for every source node")
    if any((a - b).magnitude <= 2 * tolerance for a, b in combinations(nodes.values(), 2)):
        raise ValueError("Source nodes overlap within endpoint tolerance")
    doc = ezdxf.readfile(drawing)
    if doc.units not in cad_intake.METRES_PER_UNIT:
        raise ValueError("Known DXF length units required")
    scale = cad_intake.METRES_PER_UNIT[doc.units]
    model = {entity.dxf.handle.upper(): entity for entity in doc.modelspace()}
    candidates = {}
    if "centreline_layers" in spec:
        candidates = section_candidates(model, layer_names(spec["centreline_layers"]), topology,
                                        nodes, scale, tolerance)
        sections = {name: found[0] if len(found) == 1 else None
                    for name, found in candidates.items()}
    else:
        sections = spec["sections"]
    if set(sections) != set(topology):
        raise ValueError("Expected binding coverage for every source section")
    discover_labels = spec["labels"] == "text_or_linked_leader"
    labels = [] if discover_labels else spec["labels"]
    if not isinstance(labels, list):
        raise ValueError("Expected a list of label bindings")
    for entry in labels:
        if set(entry) - {"leader_handle"} != {"text_handle", "section"} or (
            entry["section"] is not None and entry["section"] not in topology
        ):
            raise ValueError("Bind labels to a source section or use null for supply total")
    selected_handles = [h for h in sections.values() if h is not None] if candidates else sections.values()
    handles = [*selected_handles, *(v for e in labels for k, v in e.items() if k.endswith("_handle"))]
    if any(not isinstance(h, str) or not re.fullmatch(r"[0-9A-Fa-f]+", h) for h in handles):
        raise ValueError("Expected hexadecimal DXF handles")
    if len({h.upper() for h in handles}) != len(handles):
        raise ValueError("Each bound drawing handle must be unique")
    lines = {name: line_points(model, handle.upper(), scale) if handle else None
             for name, handle in sections.items()}
    verified = {name for name, edge in topology.items()
                if lines[name] is not None and matches_line(
                    lines[name], (nodes[edge["from"]], nodes[edge["to"]]), tolerance)}
    total = flow["total_flow_L_s"]
    inlet_sections = {name for name, edge in topology.items() if edge["from"] == flow["root"]}
    section_rows = []
    for name, edge in topology.items():
        expected_ends = [list(nodes[edge["from"]]), list(nodes[edge["to"]])]
        saved_ends = [list(p) for p in lines[name]] if lines[name] else None
        section_rows.append({**edge, "line_handle": sections[name],
                             "expected_endpoints_m": expected_ends, "saved_endpoints_m": saved_ends,
                             "expected_L_s": flow["section_flow_L_s"][name],
                             "status": "pass" if name in verified else "fail" if saved_ends else "pending"})
    for row in section_rows:
        if candidates:
            row["candidate_line_handles"] = candidates[row["id"]]
            if len(row["candidate_line_handles"]) > 1:
                row["reason"] = "ambiguous_saved_centrelines"
                continue
        if row["status"] != "pass":
            row["reason"] = "wrong_section_endpoints" if row["status"] == "fail" else "section_missing_or_unsupported"

    linked_leaders = {}
    for handle, entity in model.items():
        if entity.dxftype() == "LEADER" and entity.dxf.annotation_handle:
            annotation = entity.dxf.annotation_handle.upper()
            linked_leaders.setdefault(annotation, []).append(handle)
    rows = []
    placed_lines = {name: ends for name, ends in lines.items() if ends}
    unbound_rows = []
    bound = {entry["text_handle"].upper() for entry in labels}
    for handle, entity in model.items():
        if handle in bound or entity.dxftype() not in ("TEXT", "MTEXT") or entity.dxf.layer.casefold() not in layers:
            continue
        raw = entity.dxf.text if entity.dxftype() == "TEXT" else entity.plain_text()
        if not FLOW_UNIT.search(raw):
            continue
        if discover_labels:
            labels.append({"text_handle": handle})
        else:
            unbound_rows.append(dict(text_handle=handle, text=raw, status="pending", reason="unbound_flow_label"))
    source_ids = set(topology) | {flow["root"]}
    for entry in labels:
        entry = {key: value.upper() if key.endswith("_handle") else value for key, value in entry.items()}
        name = entry.get("section")
        row = dict(entry)
        if not discover_labels:
            row["expected_L_s"] = total if name is None else flow["section_flow_L_s"][name]
        entity = model.get(entry["text_handle"])
        saved_leaders = linked_leaders.get(entry["text_handle"], [])
        if len(saved_leaders) > 1 or (
            saved_leaders and entry.get("leader_handle", saved_leaders[0]) != saved_leaders[0]
        ):
            row.update(status="pending", reason="conflicting_annotation_leaders",
                       saved_leader_handles=saved_leaders)
        elif entity is not None and entity.dxf.layer.casefold() not in layers:
            row.update(status="pending", reason="label_outside_declared_layers")
        else:
            if saved_leaders:
                entry["leader_handle"] = saved_leaders[0]
                row["leader_handle"] = saved_leaders[0]
            row.update(inspect_label(model, entry, placed_lines, nodes[flow["root"]], scale,
                                     tolerance, label_tolerance, source_ids))
        if "status" not in row:
            candidates = row["candidates"]
            if discover_labels:
                if not row["is_total"] and len(candidates) != 1:
                    row.update(status="pending", reason="ambiguous_or_unattached_label")
                    rows.append(row)
                    continue
                name = None if row["is_total"] else candidates[0]
                row.update(section=name, expected_L_s=total if name is None else flow["section_flow_L_s"][name])
            expected = row["expected_L_s"]
            displayed = row["shown_L_s"]
            rounding = row["rounding_L_s"]
            if name is None and not row["is_total"]:
                row.update(status="pending", reason="total_marker_missing")
            elif len(verified) != len(topology):
                row.update(status="pending", reason="unverified_topology")
            elif name is not None and len(candidates) != 1:
                row.update(status="pending", reason="ambiguous_or_unattached_label")
            elif (name is None and not row["near_supply_root"] and len(candidates) > 1
                  and any(section in inlet_sections for section in candidates)):
                row.update(status="pending", reason="ambiguous_total_at_inlet")
            elif (name is not None and (candidates != [name] or row["is_total"])
                  or name is None and not (row["near_supply_root"] or
                                           len(candidates) == 1 and candidates[0] in inlet_sections)):
                row.update(status="fail", reason="label_attached_to_wrong_section")
            elif ("source_id_prefix" in row and
                  row["source_id_prefix"] != (flow["root"] if name is None else name)):
                row.update(status="fail", reason="source_id_prefix_conflicts_with_target")
            elif abs(displayed - expected) > rounding + math.ulp(expected):
                is_unit_total = abs(displayed - total) <= rounding + math.ulp(total)
                row.update(status="fail", reason="unit_total_on_local_section" if is_unit_total
                           else "section_flow_mismatch")
            else:
                row.update(status="pass")
        rows.append(row)
    rows.extend(unbound_rows)
    coverage = []
    for section in required:
        found = [row["text_handle"] for row in rows
                 if row.get("candidates") == [section] and row.get("is_total") is False
                 and row.get("section") == section]
        if found:
            coverage.append(dict(section=section, status="pass", text_handles=found))
        elif len(verified) != len(topology) or any(row["status"] == "pending" for row in rows):
            coverage.append(dict(section=section, status="pending", reason="required_local_label_unconfirmed"))
        else:
            coverage.append(dict(section=section, status="fail", reason="required_local_label_missing"))
    if not rows:
        rows.append(dict(status="pending", reason="no_flow_labels_in_scope"))
    if any(digest(p) != hashes[str(p)] for p in paths):
        raise ValueError("An audit input changed during inspection")
    statuses = {row["status"] for row in rows + section_rows + coverage}
    status = "fail" if "fail" in statuses else "pending" if "pending" in statuses else "pass"
    result = {"status": status, "sections": section_rows, "labels": rows, "label_coverage": coverage,
            "unit_total_L_s": total, "inputs": hashes, "source_basis": flow["basis"],
            "drawing_insunits": doc.units, "endpoint_tolerance_m": tolerance,
            "label_tolerance_m": label_tolerance, "design_accepted": False}
    if inline:
        result["replay_binding"] = spec
    return result
