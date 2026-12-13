"""Post-issue cross-check from saved evidence, independent of BSA and the design grade.

Use an original issue folder and the matching project brief. This reads recorded port
observations. It cannot certify an edited model or replace running the native operator.
"""

from pathlib import Path
import math
import json
from hashlib import sha256


def read(path):
    return json.loads(path.read_bytes())


def observe(directory, brief):
    """Independently trace physical connections in airflow order from the saved record."""
    d = Path(directory)
    issue = read(d / "issue.json")
    if sha256((d / "Air.rvt").read_bytes()).hexdigest() != issue["sha256"]["Revit"]:
        raise ValueError("Unmatched Revit record")
    if sha256(brief.read_bytes()).hexdigest() != issue["sha256"]["Brief"]:
        raise ValueError("Unmatched design criteria")
    if (
        sha256((d / "Performance.pdf").read_bytes()).hexdigest()
        != issue["report_sha256"]
    ):
        raise ValueError("Unmatched performance report")
    items = read(d / "reopened.json")["items"]
    perf = read(d / "performance.json")
    criteria = read(brief)
    routes = {}
    for terminal in sorted(
        k for k, v in items.items() if v["category"] == "Air Terminals"
    ):
        supply = terminal.startswith("S")
        idx = 0 if supply else 1
        cursor = terminal
        route = []
        stop = "OA" if supply else "EA"
        while cursor != stop:
            if cursor in route:
                raise ValueError("Cycle at " + cursor)
            route.append(cursor)
            options = [
                p
                for p in items[cursor]["ports"]
                if p["direction"] == ("In" if supply else "Out")
            ]
            # The two AHU streams exchange heat only.
            if cursor == "AHU":
                options = [p for p in options if p["owners"] == ["D" + stop]]
            if len(options) != 1 or not options[0]["connected"]:
                raise ValueError("No unique physical path at " + cursor)
            edge = options[0]
            (other,) = edge["owners"]
            (partner,) = [e for e in items[other]["ports"] if e["owners"] == [cursor]]
            if not (
                partner["connected"]
                and partner["direction"] != edge["direction"]
                and math.dist(partner["xyz"], edge["xyz"]) < 0.001
                and abs(partner["flow"] - edge["flow"]) < 0.1
                and abs(partner["mm"] - edge["mm"]) < 0.1
            ):
                raise ValueError("Mismatched port at " + cursor)
            cursor = other
        route.append(stop)
        if supply:
            route.reverse()
        runs = [k for k in route if items[k]["category"] == "Ducts"]
        if (runs if supply else list(reversed(runs))) != perf["paths"][terminal]:
            raise ValueError("Pressure path does not match actual route")
        rows = []
        for key in runs:
            raw = items[key]
            duct = perf["ducts"][key]
            if any(
                not math.isclose(raw[code], duct[code], rel_tol=0, abs_tol=1.0e-6)
                for code in ("mm", "m", "q")
            ):
                raise ValueError("Inconsistent duct register")
            index = route.index(key)
            if [duct["a"], duct["b"]] != [route[index - 1], route[index + 1]]:
                raise ValueError("Flow direction disagreement")
            rows.append(
                [
                    key,
                    duct["a"],
                    duct["b"],
                    raw["q"],
                    raw["mm"],
                    raw["m"],
                    duct["pa"],
                    raw["uid"],
                ]
            )
        duct_loss = sum(r[6] for r in rows)
        total = duct_loss + criteria["unit_pa"][idx] + criteria["terminal_pa"]
        static = perf["plant"]["static_pa"][idx]
        extra = perf["balance_pa"][terminal]
        if not (
            abs(total - perf["path_pa"][terminal]) <= 0.01
            and abs(total + extra - static) <= 0.01
        ):
            raise ValueError("Pressure imbalance at " + terminal)
        routes[terminal] = dict(
            chain=route,
            rows=rows,
            pressure=total,
            balance=extra,
            static=static,
            loss=duct_loss,
            unit=criteria["unit_pa"][idx],
            terminal=criteria["terminal_pa"],
            critical=terminal in perf["critical"],
        )
    if (
        set(routes) != set(perf["paths"])
        or len(routes) != issue["traced"]
        or not routes
    ):
        raise ValueError("Incomplete terminal list")
    return routes


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("issue", type=Path)
    parser.add_argument("brief", type=Path)
    args = parser.parse_args()
    print(json.dumps(observe(args.issue, args.brief), allow_nan=False, indent=2))
