"""Read-only replay of reopened split schematics on the development floor."""

from collections import Counter
import json
import math
from pathlib import Path
import sys

import ezdxf
import networkx as nx
from pypdf import PdfReader

from check_program import read, require, sha


def inventory(root):
    elements = read(root / "NativeReview/services.json")["elements"]
    parts = {e["mark"]: e for e in elements}
    by_id = {e["unique_id"]: e["mark"] for e in elements}
    require(len(parts) == len(elements) == len(by_id), "Duplicate identities")
    air = nx.DiGraph()
    pipes = nx.Graph()
    for mark, item in parts.items():
        for p in item["connectors"]:
            require(p["physically_connected"] and len(p["references"]) == 1, mark)
            ref = p["references"][0]
            target = by_id[ref["owner_unique_id"]]
            require(
                ref["api_connected_to"]
                and ref["reciprocal_reference"]
                and ref["separation_m"] < 0.0002,
                "Joint " + mark,
            )
            (peer,) = [
                q for q in parts[target]["connectors"] if q["id"] == ref["connector_id"]
            ]
            require(
                abs(peer["diameter_mm"] - p["diameter_mm"]) < 0.01, "Diameter " + mark
            )
            if p["domain"] == "DomainHvac":
                require(
                    {p["direction"], peer["direction"]} == {"In", "Out"}
                    and p["flow_m3h"] > 0
                    and abs(p["flow_m3h"] - peer["flow_m3h"]) < 0.01,
                    "Direction or flow " + mark,
                )
                if p["direction"] == "Out":
                    air.add_edge(mark, target, lps=p["flow_m3h"] / 3.6)
            else:
                require(p["domain"] == "DomainPiping", "Service domain " + mark)
                pipes.add_edge(mark, target)
    return parts, air, pipes


def text_and_arrows(root, info, tag):
    path = root / tag
    require(sha(path / "Drawing.dwg") == info["sha256"][tag], "DWG identity")
    exported = path / "reopened/source-export.dxf"
    require(
        sha(exported) == read(path / "drawing-result.json")["native_export_sha256"],
        "Export identity",
    )
    page = ezdxf.readfile(exported).modelspace()
    words = [
        (e.dxf.insert.x, e.dxf.insert.y, " ".join(e.dxf.text.split()))
        for e in page.query("TEXT")
        if e.dxf.layer == "H-NOTE"
    ]
    arrows = []
    for e in page.query("LINE"):
        if e.dxf.layer not in {"H-SUPPLY", "H-EXTRACT", "P-DRAIN"}:
            continue
        start, end = e.dxf.start, e.dxf.end
        dx = start.x - end.x
        if abs(abs(dx) - 4) < 0.01 and abs(abs(start.y - end.y) - 1.7) < 0.01:
            arrows.append(
                (round(start.x, 5), round(start.y, 5), e.dxf.layer, 1 if dx > 0 else -1)
            )
    return words, Counter(arrows)


def verify(root):
    info = read(root / "issue.json")
    parts, air, pipes = inventory(root)
    survey = read(root / "inputs/building.json")
    zones = {z["id"]: z["key"] for z in survey["zones"]}
    proposal = read(root / "plan.json")["rooms"]
    by_zone = {r["key"]: zones[r["room"]] for r in proposal}
    pages = {
        q["sheet"]: text_and_arrows(root, info, q["sheet"])
        for q in info["sheets"]
        if q["sheet"].startswith("M-2")
    }
    require(
        pages and set(pages) == set(info["system_schematics"].values()), "Diagram count"
    )
    report = " ".join(
        " ".join(
            p.extract_text() for p in PdfReader(root / "Performance.pdf").pages
        ).split()
    )
    duty = {}
    used = set()
    counts = Counter()
    shown = {}
    for circuit, zone in by_zone.items():
        j = circuit[1:]
        tag = info["system_schematics"][circuit]
        words, arrows = pages[tag]
        _, anchor, _ = next(t for t in words if t[2] == "U" + j)
        y = round(anchor - 5, 5)
        line = Counter(t for _, v, t in words if y - 32 < v < y + 32)
        require(
            line[zone] == 1 and line[parts["U" + j]["comment"]] == 1,
            "Room or unit " + circuit,
        )
        require(
            line[
                "Room "
                + str(
                    survey["ifc_rooms"][next(k for k, v in zones.items() if v == zone)][
                        "number"
                    ]
                )
            ]
            == 1,
            "Source room",
        )

        def pointed(x, offset, layer, sign):
            require(
                arrows.pop((x, round(y + offset, 5), layer, sign), 0) == 2,
                "Missing or reversed arrow " + circuit,
            )

        pointed(214, 12, "H-EXTRACT", 1)
        pointed(143, -12, "H-SUPPLY", -1)
        pointed(384, -28, "P-DRAIN", 1)
        path = nx.shortest_path(air, "R" + j, "S" + j)
        q = air[path[0]][path[1]]["lps"]
        require(
            path[2] == "U" + j
            and len(path) == 5
            and line[f"{q:.2f} L/s each way"] == 1,
            "Loop " + j,
        )
        duty[circuit] = q
        for k in path:
            if parts[k]["role"] == "DuctCurves":
                require(line[k + " D" + format(parts[k]["diameter_mm"], "g")] == 1, k)
            else:
                require(line[k] == 1, k)
        require(not used.intersection(path), "Duplicate loop")
        used.update(path)
        for code in ("L", "G", "C"):
            key = code + j
            u = parts[key]
            end = ("T" if code == "C" else "O") + j
            require(set(pipes.neighbors(key)) == {end, "U" + j}, "Service joint " + key)
            if code == "C":
                a, b = u["axis_m"]
                fall = a[2] - b[2]
                slope = fall / math.dist(a[:2], b[:2])
                require(
                    slope >= 0.01 - 1e-8
                    and line[
                        f"{key} DN{u['diameter_mm']:g} {slope:.2%} fall {fall * 1000:.1f} mm"
                    ]
                    == 1
                    and line[end + " air break"] == 1,
                    "Drain " + j,
                )
            else:
                require(
                    line[f"{key} OD {u['od_mm']:g} {u['length_m']:.3f} m"] == 1
                    and line[end] == 1,
                    key,
                )
            used.update((key, end))
        index = zone[1:]
        pair = []
        for side, start, end in [
            ("S", "OAVS" + index, "VS" + index),
            ("X", "VX" + index, "EAVX" + index),
        ]:
            if not line[start]:
                continue
            chain = nx.shortest_path(air, start, end)
            fan = "FV" + side + index
            require(
                chain[2] == fan
                and line[fan] == 1
                and line[end] == 1
                and not used.intersection(chain),
                "Fan path " + fan,
            )
            used.update(chain)
            pair.append(air[start][chain[1]]["lps"])
            if side == "S":
                for x in (664, 770):
                    pointed(x, 15, "H-SUPPLY", 1)
            else:
                for x in (620, 719):
                    pointed(x, -15, "H-EXTRACT", -1)
        if pair:
            counts[zone] += 1
            transferred = 0
            for r in survey.get("sanitary", {}).get("pairs", {}).values():
                if r["zone"] != zone:
                    continue
                key = r["terminal"]
                chain = nx.shortest_path(air, key, "EA" + key)
                require(
                    chain == [key, "B" + key, "F" + key, "DEA" + key, "EA" + key]
                    and not used.intersection(chain),
                    "WC path " + key,
                )
                transferred += air[key][chain[1]]["lps"]
                used.update(chain)
            if transferred:
                require(
                    line[f"WC transfer {transferred:.2f} L/s / See M-301 onwards"] == 1,
                    "transfer amount " + zone,
                )
            required = Counter(f"{v:.2f} L/s" for v in pair)
            require(
                len(pair) == 2
                and abs(pair[0] - pair[1] - transferred) < 0.001
                and all(line[v] == n for v, n in required.items()),
                "Outdoor pair " + zone,
            )
        vent = " ".join(f"{v:.2f}" for v in pair) if pair else "- -"
        required = f"{tag} {zone} {circuit} R{j} / U{j} / S{j} {q:.2f} {vent} L{j} / G{j} / O{j} C{j} / T{j}"
        require(report.count(required) == 1, "Report row " + circuit)
        shown[circuit] = line
    require(all(not arrows for _, arrows in pages.values()), "Unmatched flow arrows")
    for k, zone in by_zone.items():
        total = math.fsum(q for key, q in duty.items() if by_zone[key] == zone)
        require(shown[k][f"Room total {total:.1f} L/s"] == 1, "Room sum " + k)
    if "balanced_ventilation" in info:
        require(
            counts == Counter(set(by_zone.values())), "Duplicate or missing outdoor air"
        )
    require(used == set(parts), "Unshown parts " + str(sorted(set(parts) - used)[:5]))
    return dict(
        sheets=sorted(pages),
        parts=len(used),
        circuits=len(duty),
        ventilation_pairs=sum(counts.values()),
        recirculation_lps=round(sum(duty.values()), 3),
    )


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), indent=2))
