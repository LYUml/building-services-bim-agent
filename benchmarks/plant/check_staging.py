"""Read-only audit of a staged ventilation issue using only the saved native evidence and explicit duties."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path


def sha(path):
    digest = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read(path, expected=None):
    if expected is not None and sha(path) != expected:
        raise ValueError("Changed file " + path.name)
    return json.loads(path.read_text(encoding="utf-8-sig"))


def near(x, y):
    return (
        all(type(n) in (int, float) and math.isfinite(n) and n > 0 for n in (x, y))
        and abs(x - y) <= 0.1
    )


def require(test, issue):
    if not test:
        raise ValueError(issue)


def peer(k, pins):
    p = pins[k]
    if not p["physically_connected"] or len(p["references"]) != 1:
        return None
    (ref,) = p["references"]
    key = ref["owner_unique_id"], ref["connector_id"]
    if key not in pins:
        raise ValueError("Unknown remote air connector")
    other = pins[key]
    if not other["physically_connected"] or len(other["references"]) != 1:
        return None
    (back,) = other["references"]
    if (
        k[0] == key[0]
        or (back["owner_unique_id"], back["connector_id"]) != k
        or any(
            not row["reciprocal_reference"]
            or not row["api_connected_to"]
            or row["domain"] != "DomainHvac"
            or row["connector_type"] != face["connector_type"]
            or face["connector_type"] != "End"
            or not 0 <= row["separation_m"] <= 0.000001
            or not math.dist(row["origin_m"], face["origin_m"]) <= 0.000001
            for row, face in ((ref, other), (back, p))
        )
        or not math.dist(p["origin_m"], other["origin_m"]) <= 0.000001
        or not math.dist(p["normal"], [-v for v in other["normal"]]) <= 0.0015
        or p["system_id"] != other["system_id"]
        or p["system_type_id"] != other["system_type_id"]
        or p["system_type"] != other["system_type"]
        or p["classification"] != other["classification"]
        or p["shape"] != other["shape"]
    ):
        return None
    dims = {"Round": ["diameter_mm"], "Rectangular": ["width_mm", "height_mm"]}[
        p["shape"]
    ]
    if any(
        not 0 < min(p[d], other[d]) or not abs(p[d] - other[d]) <= 0.01 for d in dims
    ):
        return None
    if (
        p["shape"] == "Rectangular"
        and not abs(
            math.fsum(
                a * b for a, b in zip(p["width_axis"], other["width_axis"], strict=True)
            )
        )
        >= 0.999999
    ):
        return None
    return key


def verify(folder):
    rec = read(folder / "reconcile.json")
    require(
        rec["staging"]
        and rec["status"] == "review"
        and not rec["design_accepted"]
        and not (folder / "Air.rvt").exists(),
        "Unexpected promotion",
    )
    design = read(folder / "Duties.json", rec["duties_sha256"])
    require(design["model_sha256"] == rec["source_sha256"], "Stale schedule")
    if "connections_sha256" in rec:
        d = folder / "connections"
        stage = read(d / "connect.json", rec["connections_sha256"])
        require(
            stage["source_sha256"] == design["model_sha256"]
            and stage["intent_sha256"] == rec["intent_sha256"]
            and stage["status"] == rec["connections_status"]
            and stage["verified"] == rec["connections_verified"]
            and stage["requested"] == rec["connections_requested"]
            and 0 < stage["verified"] <= stage["requested"]
            and stage["status"]
            == ("connected" if stage["verified"] == stage["requested"] else "review")
            and stage["faults"] == 0
            and stage["reviewed_sha256"]
            == rec["before"]["sha256"]
            == rec["air_source_sha256"]
            == stage["after"]["sha256"],
            "Broken model handoff",
        )
        read(d / "Intent.json", rec["intent_sha256"])
        audit = read(d / "connections.json", stage["audit_sha256"])
        require(
            not audit["faults"] and len(audit["verified"]) == stage["verified"],
            "Joint audit discrepancy",
        )
        read(d / "after/services.json", stage["after"]["capture_sha256"])
        require(
            sha(
                d
                / (
                    "Connected.rvt"
                    if stage["status"] == "connected"
                    else "work/Working.rvt"
                )
            )
            == rec["before"]["sha256"],
            "Connection file changed",
        )
    else:
        require(rec["before"]["sha256"] == rec["source_sha256"], "Wrong input RVT")
    require(
        sha(folder / "work/Candidate.rvt") == rec["after"]["sha256"],
        "Candidate changed",
    )
    after = read(folder / "after/services.json", rec["after"]["capture_sha256"])
    read(folder / "before/services.json", rec["before"]["capture_sha256"])
    proof = read(folder / "presets.json", rec["evidence_sha256"])
    read(folder / "components.json", rec["components_sha256"])
    read(folder / "work/edits.json", rec["edits"]["receipt_sha256"])
    read(folder / "resolved.json", rec["resolved_sha256"])
    require(not after["link_instances"], "Linked documents outside scope")
    owners = {e["unique_id"]: e for e in after["elements"]}
    require(
        len(owners)
        == len(after["elements"])
        == len({e["id"] for e in owners.values()}),
        "Duplicate instance",
    )
    pins = {
        (uid, p["id"]): p
        for uid, e in owners.items()
        for p in e["connectors"]
        if p["domain"] == "DomainHvac"
    }
    require(
        len(pins)
        == sum(
            p["domain"] == "DomainHvac"
            for e in owners.values()
            for p in e["connectors"]
        ),
        "Duplicate connector",
    )
    systems = defaultdict(list)
    for k, p in pins.items():
        systems[p["system_id"]].append(k)
    duties = {r["mark"]: r for r in design["terminals"]}
    services = {
        "supply": ("SupplyAir", "In"),
        "return": ("ReturnAir", "Out"),
        "extract": ("ExhaustAir", "Out"),
        "intake": ("OtherAir", "Out"),
        "discharge": ("ExhaustAir", "In"),
    }
    require(
        len(duties) == len(design["terminals"]) > 0
        and all(
            r["service"] in services and type(r.get("flow_lps")) in (float, int)
            for r in duties.values()
        ),
        "Need explicit terminal duties for the independent check",
    )
    passive = set(design.get("stage_controls", {}).get("passive_transfers", []))
    actual = {
        e["mark"]
        for e in owners.values()
        if e["role"] == "DuctTerminal" and not e["connectors"]
    }
    tags = [e["mark"] for e in owners.values() if e["role"] == "DuctTerminal"]
    require(
        passive == actual
        and len(tags) == len(set(tags))
        and set(tags) == passive | duties.keys(),
        "Changed passive or terminal scope",
    )
    equipment = {r["equipment"] for r in duties.values()}
    require(
        all(
            sum(
                e["mark"] == tag and e["role"] == "MechanicalEquipment"
                for e in owners.values()
            )
            == 1
            for tag in equipment
        ),
        "Missing or ambiguous equipment",
    )
    cells = defaultdict(list)
    for t in after.get("air_tables", []):
        if t["role"] == "DuctTerminal" and "flow" in t.get("columns", {}):
            for row in t["rows"]:
                cells[row["mark"]].append(row["flow"])
    terms = {}
    paths = set()
    for key, p in pins.items():
        item = owners[key[0]]
        if item["role"] != "DuctTerminal":
            continue
        tag = item["mark"]
        require(tag not in terms and tag in duties, "Duplicate or unrequested terminal")
        terms[tag] = key
        row = duties[tag]
        q = row["flow_lps"] * 3.6
        service, sense = services[row["service"]]
        display = item["displayed_flow"]
        require(
            p["flow_configuration"] == "Preset"
            and p["classification"] == service
            and len(item["connectors"]) == 1
            and p["assigned_direction"] == sense
            and near(p["flow_m3h"], q)
            and near(p["assigned_flow_m3h"], q)
            and near(display["m3h"], q)
            and display["text"]
            and cells[tag]
            and set(cells[tag]) == {display["text"]},
            "Duty or schedule " + tag,
        )
        # Follow the unique equipment-facing direction through each fitting.
        local = key
        visited = set()
        while local[0] not in visited:
            visited.add(local[0])
            remote = peer(local, pins)
            if (
                remote is None
                or pins[local]["direction"] != sense
                or pins[remote]["direction"] != {"In": "Out", "Out": "In"}[sense]
            ):
                break
            other = owners[remote[0]]
            if other["role"] == "MechanicalEquipment":
                require(
                    other["mark"] == row["equipment"]
                    and pins[remote]["flow_configuration"] == "Calculated"
                    and pins[remote]["assigned_direction"] == pins[remote]["direction"],
                    "Wrong equipment " + tag,
                )
                paths.add(tag)
                break
            require(
                other["role"]
                in ("DuctFitting", "DuctCurves", "FlexDuctCurves", "DuctAccessory"),
                "Unknown passage",
            )
            next_ports = [
                (remote[0], port["id"])
                for port in other["connectors"]
                if port["direction"] == sense
                and port["domain"] == "DomainHvac"
                and port["classification"] == service
                and port.get("system_id") == p["system_id"]
            ]
            if len(next_ports) != 1:
                break
            (local,) = next_ports
    require(terms.keys() == duties.keys(), "Missing terminals")
    full = set()
    count = 0
    for keys in systems.values():
        if any(peer(k, pins) is None for k in keys):
            continue
        ids = {k[0] for k in keys}
        roots = [k for k in keys if owners[k[0]]["role"] == "MechanicalEquipment"]
        leaves = {
            owners[k[0]]["mark"] for k in keys if owners[k[0]]["role"] == "DuctTerminal"
        }
        require(
            len(keys) == 2 * (len(ids) - 1)
            and len(roots) == 1
            and leaves
            and leaves <= paths,
            "Incomplete closed circuit",
        )
        require(
            near(
                pins[roots[0]]["flow_m3h"],
                math.fsum(duties[t]["flow_lps"] * 3.6 for t in leaves),
            ),
            "Equipment total",
        )
        for k in keys:
            p, q = pins[k], pins[peer(k, pins)]
            require(
                near(p["flow_m3h"], q["flow_m3h"])
                and {p["direction"], q["direction"]} == {"In", "Out"},
                "Joint duty or direction",
            )
        for uid in ids:
            e = owners[uid]
            if e["role"] in ("DuctTerminal", "MechanicalEquipment"):
                continue
            residual = math.fsum(
                (1 if p["direction"] == "In" else -1) * p["flow_m3h"]
                for p in e["connectors"]
                if p["domain"] == "DomainHvac"
            )
            require(abs(residual) <= 0.1, "Unbalanced fitting " + str(e["mark"]))
        full.update(leaves)
        count += len(keys)
    result = dict(
        presets=len(terms),
        closed_traced_matches=len(full),
        closed_ports=count,
        traced=len(paths),
    )
    require(
        all(rec[k] == v for k, v in result.items())
        and rec["schedules"]["flow_cells"] == len(terms),
        f"Reported counts differ from independent results {result}",
    )
    require(
        len(proof["terminals"]) == len(terms)
        and {r["mark"] for r in proof["terminals"]} == terms.keys()
        and {r["mark"] for r in proof["terminals"] if r["traced"]} == paths
        and {r["mark"] for r in proof["terminals"] if r["closed_tree"]} == full
        and rec["live_matches"] == len(terms)
        and not proof["closed_disagreements"]
        and not rec["closed_disagreements"],
        "Reported terminal identities or duties differ",
    )
    return dict(
        **result,
        outside_closed_trees=sorted(terms.keys() - full),
        passive_unverified=sorted(passive),
        design_accepted=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(verify(parser.parse_args().folder), indent=2))
