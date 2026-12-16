"""Independently check the cooling test plan against reopened rooms and ports."""

import math
from collections import Counter
import shapely as sh
from parity import require, read, sha


def verify(folder, issue, source, native, fields):
    f = folder / "air-test.json"
    summary = issue["measurement_plan"]
    require(
        sha(f) == summary["sha256"]
        and sha(folder / "plan.json") == issue["plan_sha256"],
        "Station plan binding",
    )
    plan = read(folder / "plan.json")
    z = read(f)
    proof = issue["native_review"]
    require(
        z["schema"] == "bsa.routed-measurements/1"
        and z["measured"] is summary["measured"] is False
        and z["basis"]
        == dict(
            ifc=issue["ifc_sha256"],
            design=issue["design_sha256"],
            model=proof["sha256"],
            review=proof["review_sha256"],
        ),
        "Measurement source",
    )
    criteria = z["criteria"]
    require(
        criteria["flow_tolerance"] == criteria["imbalance_fraction"] == 0.1
        and criteria["total_rise_tolerance_pa"] == 5
        and criteria["max_air_speed_ms_exclusive"] == 0.35
        and criteria["min_in_band"] == 0.8
        and criteria["edt_c"] == [-1.5, 1.0],
        "Cooling criteria",
    )

    def printed(row):
        require(
            any(fields[i : i + len(row)] == row for i in range(len(fields))),
            "Test plan row " + " ".join(row),
        )

    items = {e["mark"]: e for e in native["elements"]}
    expected = {
        k for k, n in source["nodes"].items() if n["kind"] in ("hood", "terminal")
    }
    require(
        z["ends"].keys() == expected
        and z["circuits"].keys() == source["circuits"].keys()
        and z["fans"].keys() == source.get("fans", {}).keys()
        and z["rooms"].keys() == source["rooms"].keys(),
        "Air test coverage",
    )
    hooks = 0
    covered = []
    for k, spec in source["circuits"].items():
        name = spec["unit"]
        side = spec["system"]
        unit = items[name]
        case = z["circuits"][k]
        ends = []
        origins = []
        total = 0
        for mark, d in spec["ducts"].items():
            for node in (d["a"], d["b"]):
                if node != name and node not in expected:
                    continue
                item = items[node]
                ports = [
                    p
                    for p in item["connectors"]
                    if p["domain"] == "DomainHvac"
                    and any(
                        link["owner_unique_id"] == items[mark]["unique_id"]
                        and link["api_connected_to"]
                        and link["reciprocal_reference"]
                        for link in p["references"]
                    )
                ]
                require(len(ports) == 1, "Test connection " + node)
                if node == name:
                    origins.append(ports[0]["origin_m"])
                    continue
                ref = z["ends"][node]
                basis = source["nodes"][node]
                q = ref["target_lps"]
                require(
                    ref["uid"] == item["unique_id"]
                    and ref["circuit"] == k
                    and ref["system"] == side
                    and ref["room"] == basis.get("room")
                    and q > 0
                    and abs(q * 3.6 - ports[0]["flow_m3h"]) < 0.01
                    and math.dist(ref["xyz_m"], item["origin_m"]) < 1e-6,
                    "Airflow test point " + node,
                )
                ends.append(node)
                total += q
                hooks += int(basis["kind"] == "hood")
        require(
            case["unit"] == name
            and case["system"] == side
            and case["uid"] == unit["unique_id"]
            and Counter(case["ends"]) == Counter(ends)
            and abs(total - case["target_lps"]) < 1e-5
            and len(origins) == len(case["ports"])
            and all(
                sum(math.dist(p, t) < 1e-6 for t in case["ports"]) == 1 for p in origins
            ),
            "Fan port survey " + name,
        )
        printed([k, name, side, str(len(ends)), f"{total:.2f}"])
        covered.extend(ends)
    require(Counter(covered) == Counter(expected), "Repeated stations")
    for key, ref in z["fans"].items():
        target = plan["fans"][key]
        require(
            ref["uid"] == items[ref["unit"]]["unique_id"]
            and ref["unit"] == target["unit"]
            and ref["circuits"] == source["fans"][key]["circuits"]
            and all(
                ref[state + "_pa"] == target[state]["pressure_pa"]
                and ref[state + "_speed"] == target[state]["speed_ratio"]
                for state in ("clean", "loaded")
            ),
            "Fan test target " + key,
        )
        printed(
            [
                key,
                ref["unit"],
                f"{ref['clean_pa']:.2f}",
                f"{ref['clean_speed']:.4f}",
                f"{ref['loaded_pa']:.2f}",
                f"{ref['loaded_speed']:.4f}",
            ]
        )
    held = []
    points = 0
    for key, room in z["rooms"].items():
        (volume,) = [
            obj
            for obj in native["enclosures"]
            if obj.get("kind") == "Room" and obj["number"] == key
        ]
        require(
            room["id"] == volume["id"]
            and abs(volume["level_m"] - room["floor_m"]) < 1e-6,
            "Tested room identity",
        )
        for direction in ("supply", "extract"):
            marks = {
                k
                for k, end in z["ends"].items()
                if end["room"] == key
                and (end["system"] == "S") == (direction == "supply")
            }
            require(
                Counter(room[direction]) == Counter(marks)
                and abs(
                    sum(z["ends"][k]["target_lps"] for k in marks) - room["target_lps"]
                )
                < 0.001,
                "Test room balance",
            )
        (loop,) = volume["loops"]
        poly = sh.Polygon([p[:2] for edge in loop for p in edge[:-1]])
        locations = set()
        for p in room["traverse"]:
            x, y, h = p["xyz_m"]
            point = sh.Point(x, y)
            require(
                poly.contains(point)
                and poly.boundary.distance(point) >= 0.5999
                and h in (0.1, 0.6, 1.1)
                and p["speed_ms"] is p["temperature_c"] is None,
                "Traverse point " + key,
            )
            locations.add((x, y, h))
        require(
            len(locations) == len(room["traverse"])
            and all(
                {h for u, v, h in locations if (u, v) == (x, y)} == {0.1, 0.6, 1.1}
                for x, y, _ in locations
            ),
            "Duplicate traverse or missing height",
        )
        if len(locations) != 12:
            held.append(key)
        points += len(locations)
        printed(
            [
                key,
                str(room["id"]),
                str(len(room["supply"])),
                str(len(room["extract"])),
                f"{room['target_lps']:.2f}",
                "Site review" if key in held else "12 points",
            ]
        )
    require(
        summary["unsampled"] == sorted(held)
        and summary["points"] == points
        and summary["hoods"] == hooks
        and all(summary[k] == len(z[k]) for k in ("rooms", "ends", "circuits", "fans")),
        "Test scope",
    )
    return summary
