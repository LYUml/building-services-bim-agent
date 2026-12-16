"""Assess a proposed layout change from three native captures of the same IFC.

The previous, first feasible and issued packages must be retained separately.
This checks achieved results. It makes no independent optimality claim.
"""

import json
import math
from pathlib import Path
import sys

from pypdf import PdfReader
from check_direct_ventilation import verify as duty
from check_split_schematic import inventory, text_and_arrows
from check_program import read, require, sha


def openings(root, info):
    result = {}
    for page in info["sheets"]:
        tag = page["sheet"]
        if not tag.startswith("M-3"):
            continue
        words, _ = text_and_arrows(root, info, tag)
        for x, y, key in words:
            if not (key.startswith(("VS", "VX", "WX")) and key[2:].isdigit()):
                continue
            line = [t for _, b, t in sorted(words) if abs(y - b) < 0.00001]
            if len(line) == 17 and line[0] == key:
                require(key not in result, "duplicate DWG ventilation schedule")
                result[key] = tuple(line[11:])
    require(len(result) == len(set(result.values())) and result, "overlaid openings")
    return result


def measure(root):
    info = read(root / "issue.json")
    v = duty(root)
    parts, graph, _ = inventory(root)
    cuts = openings(root, info)
    measured = read(root / "reopened.json")["survey"]["air_openings"]
    state = {}
    skin = []
    runs = []
    for k, cut in cuts.items():
        hood = ("OA" if k.startswith("VS") else "EA") + k
        chain = [hood, "D" + hood, "F" + k, "B" + k, k]
        if not k.startswith("VS"):
            chain.reverse()
        q = parts[k]["displayed_flow"]["m3h"]
        signatures = []
        for a, b in zip(chain, chain[1:]):
            require(
                graph.has_edge(a, b) and abs(graph[a][b]["lps"] * 3.6 - q) < 0.01,
                "wrong air direction or quantity " + k,
            )
        for mark in chain:
            p = parts[mark]
            if p["role"] == "DuctCurves":
                a, b = p["axis_m"]
                length = math.dist(a, b)
                bore = p["diameter_mm"]
                runs.append(length)
                skin.append(length * math.pi * bore / 1000)
                signatures.append([round(x, 5) for x in (*a, *b, bore)])
                if mark == "B" + k:
                    point = [float(x) / 1000 for x in cut[2:5]]
                    require(
                        abs(math.dist(a, point) + math.dist(b, point) - length)
                        < 0.0001,
                        "duct misses cut " + k,
                    )
            else:
                signatures.append([p["comment"], *[round(x, 5) for x in p["origin_m"]]])
        a = measured["B" + k]
        require(
            abs(a[0] * 1000 - float(cut[1])) < 0.01
            and abs(a[3] * 1000 - float(cut[5])) < 0.01,
            "different cut " + k,
        )
        state[k] = (signatures, round(q / 3.6, 5), cut)
    return state, math.fsum(runs), math.fsum(skin), v["setout"]["peak_dba"]


def summary(old, measured):
    new, length, area, sound = measured
    prior = {r[2]: k for k, r in old.items()}
    changed = sorted(
        k
        for k in old.keys() & new.keys()
        if old[k][0] != new[k][0] or old[k][2] != new[k][2]
    )
    return dict(
        duct_m=round(length, 6),
        skin_m2=round(area, 6),
        bound_dba=round(sound, 6),
        changed=changed,
        same_lps=[k for k in changed if old[k][1] == new[k][1]],
        matching_cuts={k: prior[r[2]] for k, r in new.items() if r[2] in prior},
    )


def verify(previous, first, issued):
    files = [previous, first, issued]
    require(
        len({sha(p / "inputs/brief.json") for p in (first, issued)}) == 1,
        "unequal current tasks",
    )
    require(
        len({read(p / "inputs/building.json")["ifc_sha256"] for p in files}) == 1,
        "different source models",
    )
    for p in (first, issued):
        info = read(p / "issue.json")
        require(
            sha(p / "revision.json") == info["sha256"]["Revision"]
            and info["revision"]["previous_issue_sha256"]
            == sha(previous / "issue.json"),
            "different preceding issue",
        )
    record = read(issued / "revision.json")["ventilation"]
    proof = record["retention"]
    report = " ".join(
        " ".join(
            p.extract_text() for p in PdfReader(issued / "Performance.pdf").pages
        ).split()
    )
    old = measure(previous)[0]
    results = {}
    for label, row, path in (
        ("initial", "First feasible", first),
        ("selected", "Issued", issued),
    ):
        result = summary(old, measure(path))
        for k, v in result.items():
            expected = proof[label][k]
            require(
                abs(v - expected) < 0.00001 if isinstance(v, float) else v == expected,
                "installation delta " + k,
            )
        line = f"{row} {len(result['changed'])} {len(result['same_lps'])} {len(result['matching_cuts'])} {result['duct_m']:.3f} {result['skin_m2']:.3f} {result['bound_dba']:.3f}"
        require(report.count(line) == 1, "incorrect study totals")
        results[label] = result
    baseline, chosen = results.values()
    require(
        chosen["duct_m"] <= baseline["duct_m"] + 0.00001
        and chosen["bound_dba"] <= baseline["bound_dba"] + 0.00001,
        "route regression",
    )
    require(
        chosen["changed"] == record["changed"]["layout"],
        "undisclosed installation change",
    )
    reassigned = {
        k: old_key for k, old_key in chosen["matching_cuts"].items() if k != old_key
    }
    require(
        all(
            k + " " + v in report and k in chosen["changed"]
            for k, v in reassigned.items()
        ),
        "undisclosed cut reuse",
    )
    return dict(results, reassigned=reassigned)


if __name__ == "__main__":
    print(json.dumps(verify(*map(Path, sys.argv[1:])), indent=2))
