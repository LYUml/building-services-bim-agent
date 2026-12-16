"""Read-only physical checks of independent host captures. No authoring imports."""

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
import math
import re
from pathlib import Path

AIR = "DomainHvac"
PIPE = "DomainPiping"
TERMINAL = "DuctTerminal"
EQUIPMENT = "MechanicalEquipment"
SECTIONS = {
    "Round": ("diameter_mm",),
    "Rectangular": ("width_mm", "height_mm"),
    "Oval": ("width_mm", "height_mm"),
}


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def digest(p):
    with p.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def canonical_sha256(data):
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf8")).hexdigest()


def observations(capture):
    """Normalize unordered API collections only. Preserve route and coordinate order."""
    data = deepcopy(capture)
    data["elements"].sort(key=lambda row: row["unique_id"])
    for item in data["elements"]:
        item["connectors"].sort(key=lambda c: c["id"])
        for c in item["connectors"]:
            c["references"].sort(key=reference)
    data["views"].sort(key=lambda row: row["id"])
    data["link_instances"].sort()
    for row in data["warnings"]:
        row["ids"].sort()
    data["warnings"].sort(key=canonical_sha256)
    return canonical_sha256(data)


def reference(c):
    return c["owner_unique_id"], c["connector_id"]


def matches(a, b, tolerance):
    return (
        all(type(x) in (int, float) and math.isfinite(x) for x in (a, b))
        and abs(a - b) <= tolerance
    )


def same_size(a, b):
    dims = SECTIONS.get(a.get("shape"))
    return bool(
        dims and all(matches(a.get(k), b.get(k), 0.05) and a[k] > 0 for k in dims)
    )


def same_point(a, b):
    return len(a) == len(b) == 3 and math.dist(a, b) <= 0.0005


def pipe_routes(owners, adj, note):
    """Walk from indoor units, retaining every two-port component in order."""
    for origin, unit in owners.items():
        if unit["role"] != EQUIPMENT or not any(
            c["domain"] == AIR for c in unit["connectors"]
        ):
            continue
        for uid, start, inlet in adj[origin]:
            if start["domain"] != PIPE:
                continue
            route = []
            seen = {origin}
            while uid not in seen:
                item = owners[uid]
                if item["role"] == EQUIPMENT:
                    if any(c["domain"] == AIR for c in item["connectors"]):
                        note(item, "indoor to indoor pipe", unknown=True)
                    elif route and any(
                        owners[k]["native_class"] == "Pipe" for k, _, _ in route
                    ):
                        yield origin, start, route, uid, inlet
                    else:
                        note(item, "no rigid pipe on service", unknown=True)
                    break
                if item["native_class"] != "Pipe" and item["role"] != "PipeFitting":
                    note(item, "unsupported service component", unknown=True)
                    break
                ports = item["connectors"]
                if len(ports) != 2 or any(c["domain"] != PIPE for c in ports):
                    note(item, "branch or invalid fitting", unknown=True)
                    break
                nxt = [e for e in adj[uid] if e[1]["id"] != inlet["id"]]
                if len(nxt) != 1:
                    note(item, "broken service path")
                    break
                prev = uid
                seen.add(uid)
                uid, outlet, peer = nxt[0]
                if any(inlet[k] != outlet[k] for k in ("system", "classification")):
                    note(item, "pipe changes service")
                if not same_size(inlet, outlet):
                    note(item, "unverified pipe transition", unknown=True)
                route.append((prev, inlet, outlet))
                inlet = peer
            else:
                note(owners[uid], "looped pipe")


def slope(a, b):
    horizontal = math.dist(a[:2], b[:2])
    return (a[2] - b[2]) / horizontal if horizontal > 1e-9 else None


def examine(capture):
    """Restrict this check to tree-shaped air systems and unbranched rigid split lines."""
    if (capture["schema"], capture["frame"], capture["units"]) != (
        "reopened-services/1",
        "shared",
        "metres",
    ):
        raise ValueError("Unsupported coordinate frame or capture")
    items = capture["elements"]
    owners = {e["unique_id"]: e for e in items}
    if (
        not owners
        or len(owners) != len(items)
        or len({e["id"] for e in items}) != len(items)
    ):
        raise ValueError("Missing or duplicate Revit identities")
    marks = Counter(e["mark"] for e in items)
    errors, pending, ports, pairs = [], [], {}, set()
    adj = defaultdict(list)

    def note(e, reason, c=None, *, unknown=False):
        d = dict(id=e["id"], mark=e["mark"], reason=reason)
        if c is not None:
            d["port"] = c["id"]
        (pending if unknown else errors).append(d)

    for uid, e in owners.items():
        if not (e["mark"] or "").strip() or marks[e["mark"]] != 1:
            note(e, "missing or ambiguous mark")
        if (
            e["native_class"]
            not in {"FamilyInstance", "Duct", "Pipe", "FlexDuct", "FlexPipe"}
            or not e["role"]
        ):
            note(e, "unsupported component", unknown=True)
        if e["pinned"] or e["grouped"]:
            note(e, "editing restrictions", unknown=True)
        if not e["connectors"]:
            note(e, "no physical ports")
        for c in e["connectors"]:
            key = uid, c["id"]
            if key in ports:
                raise ValueError("Duplicate native port")
            ports[key] = c
            if c["domain"] not in {AIR, PIPE} or c["connector_type"] not in (
                "End",
                "Curve",
                "Physical",
            ):
                note(e, "unsupported port", c)
            if c["domain"] == AIR:
                q = c["flow_m3h"]
                if (
                    not matches(q, q, 0)
                    or q <= 0
                    or c["direction"] not in ("Out", "In")
                ):
                    note(e, "invalid design flow or direction", c)
            if not c["system"] or not c["classification"]:
                note(e, "no system assignment", c)
        if e["native_class"] in ("Duct", "Pipe"):
            axis = e["axis_m"]
            ends = e["connectors"]
            if (
                len(ends) != 2
                or len(axis) != 2
                or not matches(math.dist(*axis), e["length_m"], 0.0005)
            ):
                note(e, "expected straight two-ended curve", unknown=True)
            elif not any(
                all(same_point(point, c["origin_m"]) for point, c in zip(axis, ordered))
                for ordered in (ends, ends[::-1])
            ):
                note(e, "curve endpoints differ from ports")
            for c in ends:
                if not same_size(c, e):
                    note(e, "section differs from curve", c)
                if c["domain"] == AIR and not matches(
                    e.get("flow_m3h"), c["flow_m3h"], 0.05
                ):
                    note(e, "flow differs from duct", c)
        air = [c for c in e["connectors"] if c["domain"] == AIR]
        if len(air) > 1:
            if any(c["flow_m3h"] is None for c in air) or not matches(
                sum((1 if c["direction"] == "In" else -1) * c["flow_m3h"] for c in air),
                0,
                0.1,
            ):
                note(e, "unbalanced air")
            if e["role"] != EQUIPMENT and len({c["system"] for c in air}) != 1:
                note(e, "system changes within a fitting or duct")

    for key, c in ports.items():
        u = key[0]
        e = owners[u]
        if c["physically_connected"] is not True or len(c["references"]) != 1:
            note(e, "unconnected or ambiguous port", c)
            continue
        r = c["references"][0]
        target = reference(r)
        other = ports.get(target)
        if (
            not other
            or u == target[0]
            or len(other["references"]) != 1
            or reference(other["references"][0]) != key
        ):
            note(e, "missing reciprocal physical endpoint", c)
            continue
        if r["api_connected_to"] is not True or r["reciprocal_reference"] is not True:
            note(e, "API relation not confirmed", c)
            continue
        if (
            r["domain"] != other["domain"]
            or r["connector_type"] != other["connector_type"]
            or any(
                c[k] != other[k]
                for k in ("domain", "system", "classification", "shape")
            )
            or not same_size(c, other)
        ):
            note(e, "incompatible connected ports", c)
            continue
        if not (
            same_point(c["origin_m"], other["origin_m"])
            and same_point(r["origin_m"], other["origin_m"])
            and matches(
                r["separation_m"], math.dist(c["origin_m"], other["origin_m"]), 1e-6
            )
        ):
            note(e, "separated or inconsistent endpoints", c)
            continue
        if c["domain"] == AIR and (
            c["direction"] == other["direction"]
            or not matches(c["flow_m3h"], other["flow_m3h"], 0.05)
        ):
            note(e, "air continuity", c)
            continue
        pairs.add((key, target))

    for k, j in pairs:
        if (j, k) in pairs:
            adj[k[0]].append((j[0], ports[k], ports[j]))

    flows = Counter()
    paths = {}
    reached = set()
    for start, terminal in owners.items():
        if terminal["role"] != TERMINAL:
            continue
        if (
            len(terminal["connectors"]) != 1
            or terminal["connectors"][0]["domain"] != AIR
        ):
            note(terminal, "expected one air endpoint")
            continue
        c = terminal["connectors"][0]
        direction = c["direction"]
        if (direction, c["classification"]) not in {
            ("In", "SupplyAir"),
            ("Out", "ReturnAir"),
            ("Out", "ExhaustAir"),
        }:
            note(terminal, "incorrect terminal direction", c)
            continue
        route = [start]
        while True:
            edges = [
                v
                for v, p, _ in adj[route[-1]]
                if p["domain"] == AIR and p["direction"] == direction
            ]
            if len(edges) != 1 or edges[0] in route:
                note(owners[route[-1]], "no unique path from " + str(terminal["mark"]))
                break
            route.append(edges[0])
            end = owners[route[-1]]
            if end["role"] == EQUIPMENT:
                if len([p for p in end["connectors"] if p["domain"] == AIR]) < 2:
                    note(end, "terminal routed to unpaired equipment port")
                    break
                reached.update(route)
                paths[terminal["mark"]] = [owners[u]["mark"] for u in route]
                flows[c["classification"]] += c["flow_m3h"]
                break
    if not paths:
        errors.append(dict(reason="no complete terminal routes"))
    for uid, e in owners.items():
        if uid in reached or not any(c["domain"] == AIR for c in e["connectors"]):
            continue
        # Separate weather legs must join a serving air unit to a one-port exterior endpoint.
        if e["role"] == EQUIPMENT and len(e["connectors"]) == 1:
            previous, current = None, uid
            seen = set()
            while current not in seen and current not in reached:
                seen.add(current)
                others = [
                    v
                    for v, p, _ in adj[current]
                    if v != previous and p["domain"] == AIR
                ]
                if len(others) != 1:
                    break
                previous, current = current, others[0]
            if current in reached and owners[current]["role"] == EQUIPMENT:
                reached.update(seen)
    for uid, e in owners.items():
        if uid not in reached and any(c["domain"] == AIR for c in e["connectors"]):
            note(e, "outside terminal or weather paths")

    lines = []
    services = defaultdict(lambda: defaultdict(list))
    covered = set()
    for source, a, route, dest, b in pipe_routes(owners, adj, note):
        e = owners[next(k for k, _, _ in route if owners[k]["native_class"] == "Pipe")]
        for key, entry, exit_port in [(source, a, a), *route, (dest, b, b)]:
            for idx in {entry["id"], exit_port["id"]}:
                if (key, idx) in covered:
                    note(owners[key], "shared physical service port")
                covered.add((key, idx))
        service = a["system"]
        directions = [a.get("assigned_direction"), b.get("assigned_direction")]
        instantaneous = [a["direction"], b["direction"]]
        fall = slope(a["origin_m"], b["origin_m"])
        labels = re.findall(r"\b(condensate|gas|liquid)\b", service or "", re.I)
        kind = labels[0].lower() if len(labels) == 1 else None
        if service != b["system"]:
            note(e, "pipe changes service")
        elif kind is None:
            note(e, "unclassified service", unknown=True)
        else:
            services[source][kind].append(dest)
        if None in directions:
            note(e, "missing assigned pipe direction", unknown=True)
        elif kind == "condensate":
            if directions != ["Out", "In"] or instantaneous != ["Out", "In"]:
                note(e, "condensate must leave indoor unit and enter receiver")
        elif kind in ("liquid", "gas") and directions != ["Bidirectional"] * 2:
            note(e, "reversible line has fixed direction")
        if kind == "condensate":
            for key, inlet, outlet in route:
                x, y = inlet["origin_m"], outlet["origin_m"]
                grade = slope(x, y)
                if y[2] >= x[2] or (grade is not None and grade < 0.01 - 1e-8):
                    note(owners[key], "insufficient gravity fall")
                # A passive OtherPipe segment can expose Bidirectional at both
                # ends. The actual source and receiver must still be directional.
                if (inlet["direction"], outlet["direction"]) not in {
                    ("In", "Out"),
                    ("Bidirectional", "Bidirectional"),
                }:
                    note(owners[key], "incorrect drain direction")
        lines.append(
            dict(
                mark=e["mark"],
                unit=owners[source]["mark"],
                end=owners[dest]["mark"],
                service=service,
                assigned=directions,
                instantaneous=instantaneous,
                fall=fall,
                **(
                    dict(
                        segments=[
                            dict(
                                mark=owners[key]["mark"],
                                fall=slope(x["origin_m"], y["origin_m"]),
                            )
                            for key, x, y in route
                        ]
                    )
                    if len(route) > 1
                    else {}
                ),
            )
        )
    for uid, e in owners.items():
        for c in e["connectors"]:
            if c["domain"] == PIPE and (uid, c["id"]) not in covered:
                note(e, "untraced piping port", c, unknown=True)
    for uid, connections in services.items():
        if any(len(connections[k]) != 1 for k in ("gas", "liquid", "condensate")):
            note(owners[uid], "incomplete split services")
        elif (
            connections["gas"] != connections["liquid"]
            or connections["gas"] == connections["condensate"]
        ):
            note(owners[uid], "incorrect split service destination")
    return dict(
        status="fail" if errors else "pending" if pending else "pass",
        errors=errors,
        pending=pending,
        objects=len(items),
        ports=len(ports),
        connections=sum(len(a) for a in adj.values()) // 2,
        paths=dict(sorted(paths.items())),
        flow_m3h={k: round(q, 3) for k, q in sorted(flows.items())},
        lines=sorted(lines, key=lambda r: r["mark"]),
        duct_m=round(
            sum(e["length_m"] for e in items if e["native_class"] == "Duct"), 4
        ),
    )


def drawings(out, sheets, originals):
    import ezdxf

    if len(sheets) != len(originals) or not sheets:
        raise ValueError("Supply all original DWGs in capture order")
    result = []
    for index, (source, entry) in enumerate(zip(originals, sheets), 1):
        path = out / f"sheet-{index:02}" / "source-export.dxf"
        if (
            entry["export"] != path.relative_to(out).as_posix()
            or not path.resolve().is_relative_to(out.resolve())
            or digest(source) != entry["sha256"]
            or digest(path.with_name("source-copy.dwg")) != entry["sha256"]
            or digest(path) != entry["export_sha256"]
        ):
            raise ValueError("Unmatched AutoCAD file at index " + str(index))
        doc = ezdxf.readfile(path)
        audit = doc.audit()
        if audit.errors or audit.fixes:
            raise ValueError("AutoCAD export requires repair")
        entities = doc.modelspace()
        counts = Counter(i.dxftype() for i in entities)
        measurements = [
            e.get_measurement()
            for e in entities.query("DIMENSION")
            if e.dimtype in (0, 1)
        ]
        dims = [
            e
            for e in entities.query("DIMENSION")
            if e.dxf.get("text") not in (None, "", "<>")
        ]
        result.append(
            dict(
                sha256=entry["sha256"],
                export_sha256=entry["export_sha256"],
                units=int(doc.units),
                entities=dict(sorted(counts.items())),
                total_text=counts["TEXT"] + counts["MTEXT"],
                linear=[round(v, 3) for v in measurements],
                manual_dimension_text=len(dims),
            )
        )
    return result


def published_read(out, model, token):
    """Verify a retained issue after the duplicate RVT has been retired."""
    path = model.parent / "transmittal.json"
    seal = read(out.parent / "readback.json")
    if (
        digest(path) != token
        or seal["manifest_sha256"] != token
        or seal["reopen_sha256"] != digest(out / "reopen.json")
        or read(path)["sha256"][model.name] != digest(model)
    ):
        raise ValueError("Unmatched published model or host receipt")


def verify(out, model, sheets, *, published_sha256=None):
    if published_sha256 is not None:
        published_read(out, model, published_sha256)
    evidence = read(out / "reopen.json")
    m = evidence["model"]
    duplicate = out / "submitted.rvt"
    if (
        evidence["schema"] != "bsa.hvac-reopen/1"
        or m["revit_exit_code"] != 0
        or digest(model) != m["sha256"]
        or (
            (published_sha256 is None or duplicate.exists() or duplicate.is_symlink())
            and digest(duplicate) != m["sha256"]
        )
        or digest(out / "services.json") != m["capture_sha256"]
    ):
        raise ValueError("Unmatched Revit submission or capture")
    capture = read(out / "services.json")
    r = examine(capture)
    if (
        (r["objects"], r["ports"]) != (m["elements"], m["ports"])
        or len(capture["warnings"]) != m["warnings"]
        or len(capture["link_instances"]) != m["links"]
    ):
        raise ValueError("Native quantities changed")
    r.update(
        model_sha256=m["sha256"],
        reader_sha256=m["reader_sha256"],
        capture_sha256=m["capture_sha256"],
        observations_sha256=observations(capture),
        warnings=m["warnings"],
        links=m["links"],
        sheets=drawings(out, evidence["sheets"], sheets),
    )
    if m["links"] or m["warnings"]:
        r["pending"].append(dict(reason="review host warnings and links"))
    for i, sheet in enumerate(r["sheets"], 1):
        if (
            sheet["manual_dimension_text"]
            or sheet["units"] != 4
            or not sheet["total_text"]
        ):
            r["pending"].append(
                dict(reason="check model units, dimensions and text", sheet=i)
            )
    if r["pending"] and r["status"] == "pass":
        r["status"] = "pending"
    route = "routed" if any("segments" in line for line in r["lines"]) else "direct"
    r["scope"] = (
        f"Physical continuity of balanced air trees and {route} split lines, editable CAD census. Inspect drawings, report, loads and field evidence separately."
    )
    if published_sha256 is not None:
        published_read(out, model, published_sha256)
    return r


def summary(record):
    result = {k: v for k, v in record.items() if k not in {"sheets", "paths", "lines"}}
    raw = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
    result.update(
        trace_sha256=hashlib.sha256(raw.encode()).hexdigest(),
        terminal_paths=len(record["paths"]),
        service_lines=len(record["lines"]),
        dwg_sha256=[s["sha256"] for s in record["sheets"]],
        linear_dimensions=sum(len(s["linear"]) for s in record["sheets"]),
        text_items=sum(s["total_text"] for s in record["sheets"]),
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Retain counts, findings and a digest of the detailed traces",
    )
    parser.add_argument("capture", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("dwgs", type=Path, nargs="+")
    args = parser.parse_args()
    record = verify(args.capture, args.model, args.dwgs)
    print(
        json.dumps(
            summary(record) if args.summary else record, indent=2, allow_nan=False
        )
    )
    raise SystemExit(0 if record["status"] == "pass" else 2)
