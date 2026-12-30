"""Export reviewed linked Revit fixture evidence to a Hydro Designer points file."""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import sys

from bsa import workspace


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected a nonempty identity or source string")
    return value


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Expected a finite number")
    return value


def vector(values):
    if not isinstance(values, list) or len(values) != 3:
        raise ValueError("Expected a three-coordinate vector")
    return [number(value) for value in values]


def digest(value):
    if not re.fullmatch(r"[0-9a-f]{64}", text(value)):
        raise ValueError("Expected a lowercase SHA-256 digest")
    return value


def unique(rows):
    keyed = {}
    for row in rows:
        key = text(row["unique_id"])
        if key in keyed:
            raise ValueError(f"Repeated UniqueId: {key}")
        keyed[key] = row
    return keyed


def validate_transform(record):
    origin = vector(record["origin_mm"])
    axes = [vector(axis) for axis in record["axes"]]
    if len(axes) != 3:
        raise ValueError("Expected three link basis vectors")
    for i, left in enumerate(axes):
        for j, right in enumerate(axes):
            dot = sum(a * b for a, b in zip(left, right))
            if not math.isclose(dot, int(i == j), rel_tol=0, abs_tol=1e-9):
                raise ValueError("Expected an orthonormal Revit link transform")
    return origin, axes


def host_point(local, origin, axes):
    return [offset + sum(value * axis[i] for value, axis in zip(local, axes))
            for i, offset in enumerate(origin)]


def validate_basis(basis):
    if basis["schema"] != "bsa-revit-fixture-basis/1":
        raise ValueError("Unsupported fixture basis schema")
    if number(basis["accessory_tolerance_mm"]) <= 0:
        raise ValueError("Expected a positive accessory tolerance in millimetres")
    digest(basis["source_sha256"])
    number(basis["project_coefficient_l_s"])
    if basis["project_coefficient_l_s"] <= 0:
        raise ValueError("Expected a positive project coefficient")
    text(basis["method"])
    rules = {}
    for rule in basis["types"]:
        key = (digest(rule["document_sha256"]), text(rule["type_unique_id"]))
        if key in rules:
            raise ValueError("Repeated fixture classification")
        text(rule["source_ref"])
        if rule["role"] == "fixture":
            text(rule["tipo_peca"])
            text(rule["desc"])
            for field in ("vazao_ls", "peso", "pressao_min_kpa", "esgoto_uhc"):
                if number(rule[field]) < 0:
                    raise ValueError(f"Negative fixture input: {field}")
        elif rule["role"] == "accessory":
            text(rule["parent_type_unique_id"])
        else:
            raise ValueError(f"Unsupported fixture classification: {rule['role']}")
        rules[key] = rule
    return rules


def export(inventory, basis, *, inventory_sha256, basis_sha256):
    """Project a read-only inventory and explicitly sourced classification to the upstream schema."""
    if inventory["schema"] != "bsa-revit-linked-fixtures/1" or inventory["units"] != "mm":
        raise ValueError("Expected a linked fixture inventory in millimetres")
    host = inventory["host"]
    digest(host["sha256"])
    text(host["path"])
    rules = validate_basis(basis)
    links = unique(inventory["links"])
    if not links:
        raise ValueError("Select at least one explicit link occurrence")
    positions, rooms, points, pending, evidence = set(), [], [], [], []
    for link_id, link in sorted(links.items()):
        source = link["document"]
        source_hash = digest(source["sha256"])
        text(source["path"])
        origin, axes = validate_transform(link["transform"])
        placement = source_hash, tuple(round(v, 7) for v in [*origin, *(v for axis in axes for v in axis)])
        if placement in positions:
            raise ValueError("Repeated source-model occurrence at the same host transform")
        positions.add(placement)
        link_rooms = unique(link["rooms"])
        fixtures = unique(link["fixtures"])
        if not link_rooms or not fixtures:
            pending.append({"link_unique_id": link_id, "reason": "empty_room_or_fixture_inventory"})
        scoped_rooms = {}
        for room_id, room in sorted(link_rooms.items()):
            area = number(room["area_m2"])
            if area <= 0:
                raise ValueError("Placed room area must be positive")
            scoped = {
                "id": f"{link_id}/{room_id}", "nome": text(room["name"]), "area_m2": area,
                "nivel": text(room["level_name"]), "room_number": text(room["number"]),
                "link_unique_id": link_id, "room_unique_id": room_id,
                "level_unique_id": text(room["level_unique_id"]),
            }
            scoped_rooms[room_id] = scoped
            rooms.append(scoped)
        resolved = {}
        for element_id, fixture in sorted(fixtures.items()):
            type_id = text(fixture["type_unique_id"])
            loc = fixture["local_point_mm"]
            local = vector(loc) if loc is not None else None
            candidates = fixture["room_candidates"]
            if not isinstance(candidates, list) or len(candidates) != len(set(candidates)):
                raise ValueError("Expected unique room candidates")
            if any(candidate not in link_rooms for candidate in candidates):
                raise ValueError("Fixture names a room outside its link inventory")
            room = scoped_rooms[candidates[0]] if len(candidates) == 1 else None
            record = {
                "id": f"{link_id}/{element_id}", "link_unique_id": link_id,
                "element_unique_id": element_id, "type_unique_id": type_id,
                "document_sha256": source_hash, "local_point_mm": local,
                "xyz_mm": host_point(local, origin, axes) if local is not None else None,
                "room_candidates": candidates,
                "parent_unique_id": fixture["parent_unique_id"],
            }
            reason = None
            if room is None:
                reason = "missing_or_ambiguous_room"
            elif fixture["level_unique_id"] != room["level_unique_id"]:
                reason = "fixture_room_level_unconfirmed"
            elif local is None:
                reason = "missing_location"
            rule = rules.get((source_hash, type_id))
            if rule is None and reason is None:
                reason = "type_classification_missing"
            if reason is not None:
                pending.append({**record, "reason": reason})
                continue
            resolved[element_id] = (record, room, rule)
        grouped = {}
        for element_id, (record, room, rule) in resolved.items():
            if rule["role"] != "accessory":
                continue
            parent = resolved.get(record["parent_unique_id"])
            if (parent is None or parent[1]["id"] != room["id"]
                    or parent[2]["role"] != "fixture"
                    or parent[0]["type_unique_id"] != rule["parent_type_unique_id"]
                    or math.dist(record["local_point_mm"], parent[0]["local_point_mm"])
                    > basis["accessory_tolerance_mm"]):
                pending.append({**record, "reason": "accessory_parent_unconfirmed"})
                continue
            grouped.setdefault(parent[0]["element_unique_id"], []).append({
                **record, "classification_source_ref": rule["source_ref"],
                "familia": text(fixtures[element_id]["family_name"]),
            })
        for element_id, (record, room, rule) in resolved.items():
            if rule["role"] != "fixture":
                continue
            fixture = fixtures[element_id]
            members = grouped.get(element_id, [])
            family = text(fixture["family_name"])
            point = {
                **record, "familia": family, "tipo_familia": text(fixture["type_name"]),
                "nivel": room["nivel"], "room_id": room["id"],
                "tipo_peca": rule["tipo_peca"], "desc": rule["desc"],
                "confianca": "source-bound classification", "motivo": rule["source_ref"],
                "familias_agrupadas": [family, *(item["familia"] for item in members)],
                "ids_agrupados": [record["id"], *(item["id"] for item in members)],
                "accessory_evidence": members,
            }
            for field in ("vazao_ls", "peso", "pressao_min_kpa", "esgoto_uhc"):
                point[field] = rule[field]
            points.append(point)
        evidence.append({"link_unique_id": link_id, "document": source, "transform": link["transform"]})
    names = Counter(room["nome"].casefold() for room in rooms)
    labels = {}
    for room in rooms:
        room["source_room_name"] = room["nome"]
        if names[room["nome"].casefold()] > 1:
            room["nome"] = f"{room['nome']} [{room['id']}]"
        if room["nome"].casefold() in labels:
            raise ValueError("Generated room labels collide")
        labels[room["nome"].casefold()] = room
    room_labels = {room["id"]: room["nome"] for room in rooms}
    for point in points:
        point["ambiente"] = room_labels[point["room_id"]]
    weights = sum(point["peso"] for point in points)
    if not points and not pending:
        pending.append({"reason": "no_classified_fixtures"})
    return {
        "modelo": text(host["title"]), "norma": basis["method"],
        "resumo": {"ambientes_colocados": len(rooms), "pontos_identificados": len(points),
                   "pontos_a_revisar": len(pending), "peso_total": weights,
                   "vazao_soma_simples_ls": sum(point["vazao_ls"] for point in points),
                   "coef_C": basis["project_coefficient_l_s"],
                   "vazao_projeto_ls": basis["project_coefficient_l_s"] * math.sqrt(weights)},
        "ambientes": rooms, "pontos_consumo": points, "revisar": pending, "ignorados": {},
        "bsa_evidence": {
            "status": "pending" if pending else "ready_for_handoff",
            "design_accepted": False,
            "inventory_sha256": digest(inventory_sha256), "basis_sha256": digest(basis_sha256),
            "classification_source_sha256": basis["source_sha256"], "host": host, "links": evidence,
            "coordinate_frame": "Revit host internal origin in mm; local link coordinates retained",
        },
    }


def load(path):
    data = path.read_bytes()
    return json.loads(data.decode("utf-8-sig")), hashlib.sha256(data).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--basis", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True,
                        help="Source document whose bytes are pinned in the classification basis")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if not all(workspace.allowed(path) for path in (args.inventory, args.basis, args.source)):
            raise ValueError("Input files must be in the permitted workspace")
        if args.out.name != "pontos_consumo.json" or not workspace.intake_output(args.out):
            raise ValueError("Select a new pontos_consumo.json in the permitted output workspace")
        inventory, inv_hash = load(args.inventory)
        basis, basis_hash = load(args.basis)
        if hashlib.sha256(args.source.read_bytes()).hexdigest() != basis["source_sha256"]:
            raise ValueError("Classification source SHA-256 does not match the basis")
        result = export(inventory, basis, inventory_sha256=inv_hash, basis_sha256=basis_hash)
        serialized = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        if result["revisar"]:
            print(json.dumps(result, ensure_ascii=True, indent=2))
            print("Pending fixture evidence; no upstream points file written", file=sys.stderr)
            return 2
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(serialized + "\n")
    except (ValueError, KeyError, TypeError, OverflowError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
