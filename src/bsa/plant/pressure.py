"""Pressure checks and bounded duct size revisions for radial air networks."""

from copy import deepcopy
import math

from bsa.field.routes import section
from . import wenta


def circuits(ducts, paths, b):
    """Independently derive the paths from the terminal flows and physical links."""
    result = {}
    for index, (code, root) in enumerate([("S", "OA"), ("E", "EA")]):
        group = {k: d for k, d in ducts.items() if d["system"] in (code, root)}
        links = {
            k: (d["a"], d["b"]) if code == "S" else (d["b"], d["a"])
            for k, d in group.items()
        }
        expected = {k: v for k, v in paths.items() if k.startswith(code)}
        if any(not v or v[-1] not in group for v in expected.values()):
            raise ValueError("Missing or misclassified runout " + code)
        loads = {k: group[v[-1]]["q"] for k, v in expected.items()}
        trace = wenta.solve(
            root,
            links,
            loads,
            group,
            fixed_pa=b["unit_pa"][index],
            terminal_pa=dict.fromkeys(loads, b["terminal_pa"]),
            rho=b["rho"],
        )
        if expected != trace["paths"]:
            raise ValueError("Pressure path disagrees with network " + code)
        result[code] = trace
    if sum(len(t["duct_m3h"]) for t in result.values()) != len(ducts):
        raise ValueError("Unassigned network duct")
    return result


def limit(b, code, q):
    budget = wenta.number(b["fan_budget_pa"], "pressure budget", positive=True)
    reserve = wenta.number(b.get("fan_reserve_pa", 0), "fan reserve")
    if "fan_curves" not in b:
        return budget - reserve
    data = b["fan_curves"]
    if (
        not isinstance(data, dict)
        or set(data) != {"S", "E", "source", "basis"}
        or data["basis"] != "design_path_pa"
        or not isinstance(data["source"], str)
        or not data["source"].strip()
    ):
        raise ValueError(
            "Both fan curves, compatible pressure basis and source required"
        )
    available = wenta.margin(data[code], q / 3600, 0)
    if available is None:
        raise ValueError(code + " fan flow outside supported curve")
    return min(available, budget) - reserve


def resized(d, mm, b):
    v, dyn, grad, _ = section(d["q"], mm, False, b)
    return dict(
        d, mm=mm, velocity_ms=v, gradient=grad, pa=grad * d["m"] + dyn * b["exit_k"]
    )


def revise(ducts, paths, b):
    """Minimise added barrel area at fixed design duties on a fixed topology.

    Each segment gets exactly one size. Include every terminal path, including
    ties and changes of index. The caller must check space and host readback.
    """
    initial = circuits(ducts, paths, b)
    bounds = {s: limit(b, s, t["q_m3h"]) for s, t in initial.items()}
    deficits = {
        k: pa - bounds[s]
        for s, t in initial.items()
        for k, pa in t["path_pa"].items()
        if pa > bounds[s] + 1e-8
    }
    working = deepcopy(ducts)
    changes = []
    if deficits:
        sizes = assign(ducts, paths, b, deficits)
        for edge, new in sizes.items():
            d = working[edge]
            working[edge] = new
            changes.append(
                dict(
                    duct=edge,
                    before_mm=d["mm"],
                    after_mm=new["mm"],
                    relief_pa=d["pa"] - new["pa"],
                    affected=[k for k, path in paths.items() if edge in path],
                )
            )
    final = circuits(working, paths, b) if deficits else initial
    if any(t["required_pa"] > bounds[s] + 1e-7 for s, t in final.items()):
        raise ValueError("Post-sizing pressure check")
    return working, dict(
        limits_pa=bounds,
        original_pa={s: v["required_pa"] for s, v in initial.items()},
        final_pa={s: v["required_pa"] for s, v in final.items()},
        steps=changes,
        added_m2=math.fsum(
            math.pi * ducts[r["duct"]]["m"] * (r["after_mm"] - r["before_mm"]) / 1000
            for r in changes
        ),
    )


def combine(left, right):
    """Each upstream saving benefits both subtrees. Pay for both, cover the larger deficit.

    The lists are ordered by increasing residual deficit and decreasing cost.
    At each breakpoint take the cheapest feasible option from each side.
    """
    i = j = -1
    rows = []
    while i + 1 < len(left) or j + 1 < len(right):
        a = left[i + 1][0] if i + 1 < len(left) else math.inf
        b = right[j + 1][0] if j + 1 < len(right) else math.inf
        if a <= b:
            i += 1
        if b <= a:
            j += 1
        if min(i, j) >= 0:
            rows.append((min(a, b), left[i][1] + right[j][1], left[i][2] + right[j][2]))
    return rows


def surface_frontier(paths, deficits, offers):
    """Pareto choices (remaining Pa, area added, sizes) in ascending pressure order.

    Each offer is (Pa saved, area added, bore). Pass full path pressures to
    retain different possible allocations between the inlet and outlet of
    one fan. The caller verifies the rooted forest before sizing.
    """
    children = {}
    parent = {}
    loads = {}
    for key in sorted(deficits):
        prev = None
        for edge in paths[key]:
            if parent.setdefault(edge, prev) != prev:
                raise ValueError("Rejoined pressure paths")
            children.setdefault(prev, set()).add(edge)
            prev = edge
        if prev is None or prev in loads:
            raise ValueError("Missing or duplicate pressure path")
        loads[prev] = deficits[key]
    if loads.keys() & children.keys():
        raise ValueError("Unterminated pressure branch")

    def visit(edge):
        if edge in loads:
            rows = [(loads[edge], 0.0, ())]
        else:
            rows = [(0.0, 0.0, ())]
            for child in sorted(children[edge]):
                rows = combine(rows, visit(child))
        if edge is None:
            return rows
        trials = list(rows)
        for saving, area, mm in offers[edge]:
            for needed, cost, chosen in rows:
                trials.append(
                    (max(0.0, needed - saving), cost + area, chosen + ((edge, mm),))
                )
        # Smaller deficits and lower material cost dominate independently.
        best = math.inf
        frontier = []
        for row in sorted(trials):
            if row[1] < best:
                best = row[1]
                frontier.append(row)
        return frontier

    return visit(None)


def minimum_surface(paths, deficits, offers):
    """Cheapest selection covering every requested pressure deficit."""
    remaining, cost, selection = surface_frontier(paths, deficits, offers)[0]
    if remaining > 1e-9:
        raise ValueError(
            "No remaining bore meets fan pressure at " + ", ".join(sorted(deficits))
        )
    return dict(sorted(selection))


def assign(ducts, paths, b, deficits):
    edges = sorted({edge for key in deficits for edge in paths[key]})
    offers = {}
    for edge in edges:
        d = ducts[edge]
        ceiling = 710 if d["role"] == "runout" else 1000
        offers[edge] = []
        for mm in sorted(set(b["duct_mm"])):
            if d["mm"] < mm <= ceiling:
                trial = resized(d, mm, b)
                saving = d["pa"] - trial["pa"]
                if saving > 0:
                    offers[edge].append(
                        (saving, math.pi * d["m"] * (mm - d["mm"]) / 1000, mm)
                    )
    sizes = minimum_surface(paths, deficits, offers)
    return {edge: resized(ducts[edge], mm, b) for edge, mm in sizes.items()}
