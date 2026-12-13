"""Independent read-only check of four development pressure tasks on a known shell."""

from collections import Counter
import json
import math
from pathlib import Path
import runpy
import sys

import ezdxf
import networkx as nx
from pypdf import PdfReader

from check_program import read, require, sha

# The historical competition still requires minimum bores. Only its independent
# envelope load calculation and Colebrook iteration apply to this study.
reference = runpy.run_path(str(Path(__file__).parents[1] / "plant/judge.py"))


def physical(items):
    graph = nx.DiGraph()
    require(
        len({r["uid"] for r in items.values()}) == len(items), "duplicate physical id"
    )
    for k, rec in items.items():
        require(k == rec["mark"] and not rec["pinned"], "mark or pin " + k)
        for port in rec["ports"]:
            require(
                port["connected"] and len(port["owners"]) == 1, "missing joint " + k
            )
            target = port["owners"][0]
            other = [p for p in items[target]["ports"] if p["owners"] == [k]]
            require(
                len(other) == 1
                and {port["direction"], other[0]["direction"]} == {"In", "Out"}
                and math.dist(port["xyz"], other[0]["xyz"]) < 0.001
                and abs(port["mm"] - other[0]["mm"]) < 0.05,
                "bad port " + k,
            )
            if port["direction"] == "Out":
                graph.add_edge(k, target)
    require(nx.is_tree(graph.to_undirected()), "unserved or duplicate route")
    return graph


def losses(b, items, expected):
    traces = physical(items)
    ducts = {k: r for k, r in items.items() if r["category"] == "Ducts"}
    flows = Counter()
    duty = {}
    velocity_pressure = {}
    for key, d in ducts.items():
        x, y = d["ports"]
        require(
            abs(math.dist(x["xyz"], y["xyz"]) - d["m"]) < 0.001
            and all(
                abs(p["mm"] - d["mm"]) < 0.05 and abs(p["flow"] - d["q"]) < 0.1
                for p in (x, y)
            ),
            "duct readings " + key,
        )
        velocity, grad, local = reference["loss"](b, d["q"], d["mm"])
        velocity_pressure[key] = b["rho"] * velocity**2 / 2
        duty[key] = grad * d["m"] + local
    totals = {}
    for i, side in enumerate("SE"):
        for key, row in expected.items():
            label = side + key
            ends = ("OA", label) if side == "S" else (label, "EA")
            chain = nx.shortest_path(traces, *ends)
            route = [d for d in chain if d in ducts]
            require(
                "AHU" in chain
                and "B" + label in route
                and items[label]["writable_flow"]
                and abs(items[label]["airflow"] - row["q"]) < 0.1,
                "terminal " + label,
            )
            for edge in route:
                flows[edge] += row["q"]
            totals[label] = (
                b["unit_pa"][i] + b["terminal_pa"] + sum(duty[d] for d in route)
            )
    require(
        set(flows) == set(ducts)
        and all(abs(flows[k] - d["q"]) < 0.1 for k, d in ducts.items()),
        "branch conservation",
    )
    return ducts, totals, velocity_pressure


def verify_sheet(folder, number, scale, zones, ducts, trim):
    cells = Counter()

    def entry(x, y, text):
        cells[(x, y, text)] += 1

    for i, key in enumerate(sorted(k for k in zones if k[0] == str(number))):
        y = 104 - 14 * i
        s, e = "S" + key, "E" + key
        entry(14, y, s + " / " + e)
        entry(163, y, str(int(zones[key]["q"])))
        entry(308, y, "%.0f" % ducts["M" + s]["q"])
        entry(393, y, "%.2f" % ducts["B" + s]["m"])
        for x, code in [(94, "B"), (237, "M")]:
            entry(x, y, "%.0f / %.0f" % (ducts[code + s]["mm"], ducts[code + e]["mm"]))
        entry(456, y, "%.1f / %.1f" % (trim[s], trim[e]))
    native = ezdxf.readfile(folder / "reopened/source-export.dxf")
    seen = Counter()
    for t in native.modelspace().query("TEXT"):
        x, y, _ = t.dxf.insert
        col, row = round(x / scale + 272, 2), round(y / scale + 352, 2)
        if 8 < col < 538 and 52 < row < 113:
            seen[(col, row, " ".join(t.dxf.text.split()))] += 1
    require(seen == cells and cells, "paired schedule " + folder.name)
    return len(cells)


def check(folder):
    m, b = (read(folder / s) for s in ("building.json", "brief.json"))
    d = folder / "issued"
    a = read(d / "issue.json")
    proposal = read(d / "plan.json")
    require(proposal == read(folder / "design.json"), "autonomous plan drift")
    report = read(d / "performance.json")
    receipt = read(d / "reopened.json")
    require(
        sha(d / "Performance.pdf") == a["report_sha256"] and a["revit_exit"] == 0,
        "report or Revit exit",
    )
    pdf = PdfReader(d / "Performance.pdf")
    text = " ".join(page.extract_text() for page in pdf.pages)
    for tag, file in {
        "Model": folder / "building.json",
        "Brief": folder / "brief.json",
        "Proposal": d / "plan.json",
        "Revit": d / "Air.rvt",
    }.items():
        require(sha(file) == a["sha256"][tag] and sha(file) in text, "binding " + tag)
    zones = reference["expected"](m, b)[-1]
    ducts, totals, dynamic = losses(b, receipt["items"], zones)
    duty = {
        side: max(p for k, p in totals.items() if k.startswith(side)) for side in "SE"
    }
    balance = {k: duty[k[0]] - v for k, v in totals.items()}
    for k, v in totals.items():
        require(
            abs(v - report["path_pa"][k]) < 0.001
            and abs(balance[k] - report["balance_pa"][k]) < 0.001
            and abs(balance[k] / dynamic["B" + k] - report["balance_zeta"][k]) < 0.001,
            k + " index or balance",
        )
    bound = b["fan_budget_pa"] - b.get("fan_reserve_pa", 0)
    for index, (side, pa) in enumerate(duty.items()):
        watts = pa * sum(z["q"] for z in zones.values()) / 3600 / b["fan_eff"]
        require(
            pa <= bound
            and abs(pa - report["plant"]["static_pa"][index]) < 0.001
            and abs(watts - 1000 * report["plant"]["fan_electric_kw"][index]) < 0.01
            and "%.2f Pa" % pa in text,
            "duty " + side,
        )
    require(len(a["sheets"]) == m["storeys"], "drawing count")
    cells = 0
    for i, item in enumerate(a["sheets"], 1):
        tag = "M-%03d" % i
        file = d / tag
        plot = item["plot"]
        require(
            sha(file / "Drawing.dwg") == a["sha256"][tag]
            and a["sha256"][tag] in text
            and sha(file / "Drawing.pdf") == plot["pdf_sha256"]
            and abs(plot["reference_measured_mm"] - 50) < 0.1,
            "sheet " + tag,
        )
        cells += verify_sheet(file, i, plot["scale_denominator"], zones, ducts, balance)
    sizes = {k: round(v["mm"]) for k, v in ducts.items()}
    require(proposal["spec"]["mm"] == sizes, "proposal bores")
    return dict(
        inputs=a["sha256"],
        report=a["report_sha256"],
        reopen=sha(d / "reopened.json"),
        fan_budget_pa=b["fan_budget_pa"],
        protected_pa=b.get("fan_reserve_pa", 0),
        recalculated_pa=duty,
        fan_electric_kw=report["plant"]["fan_electric_kw"],
        area_m2=sum(math.pi * r["m"] * r["mm"] / 1000 for r in ducts.values()),
        terminals=len(totals),
        cells=cells,
        ducts=len(ducts),
        warnings=len(a["host_warnings"]),
        report_pages=len(pdf.pages),
    ), sizes


def study(root):
    b = read(root / "550/brief.json")
    known = read(Path(__file__).parents[2] / "docs/evidence/plant-final.json")
    result = {}
    for tag, cap, reserve in [
        ("550", 550, 0),
        ("385", 385, 0),
        ("reserve", 385, 15),
        ("330", 330, 0),
    ]:
        folder = root / tag
        expected = dict(b, fan_budget_pa=cap)
        if reserve:
            expected["fan_reserve_pa"] = reserve
        require(
            sha(folder / "building.json") == known["results"][2]["model_sha256"]
            and sha(root / "550/brief.json") == known["brief"]
            and read(folder / "brief.json") == expected,
            "case boundary",
        )
        if tag == "330":
            require(
                cap <= sum([b["unit_pa"][0], b["terminal_pa"]])
                and not (folder / "issued").exists()
                and not (folder / "design.json").exists(),
                "infeasible issue",
            )
            result[tag] = {"no_issue": True}
            continue
        row, sizes = check(folder)
        if tag == "550":
            baseline = sizes
        delta = {k: [baseline[k], v] for k, v in sizes.items() if v != baseline[k]}
        require(
            len(delta) == {"550": 0, "385": 4, "reserve": 9}[tag]
            and all(k[1] == "S" or k == "DOA" for k in delta),
            "physical changes",
        )
        result[tag] = dict(row, bores_mm=delta)
    return result


if __name__ == "__main__":
    print(json.dumps(study(Path(sys.argv[1])), indent=2, sort_keys=True))
