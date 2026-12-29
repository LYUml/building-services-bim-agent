"""Build a self-contained Chinese decision view of the documented example runs."""

import argparse
import csv
import json
import math
from pathlib import Path

from bsa import workspace
from bsa.optimization import benchmark
from bsa.optimization.decision import read_study
from bsa.optimization.search import Frontier, objective_values
from bsa.optimization.tradeoffs import exchange_rates
from bsa.source_refs import file_hash

if __package__:
    from .zoned import CASES, catalogue
else:
    from zoned import CASES, catalogue

EXAMPLES = workspace.ROOT / "examples"
PROBLEMS = {"integrated": "coupled", "coupled-current": "coupled", "annual-current": "annual",
            "air-current": "air", "robust": "robust", "swiss": "roomair"}


def context(name, folder, saved):
    """The Chinese labels and conversions apply only to these fixtures."""
    sources = saved["inputs"]
    if name not in PROBLEMS and saved["evaluator"] != "roomair":
        raise ValueError("Expected a zoned residential study")
    if ("optics" in sources) != (name == "integrated"):
        raise ValueError("Unexpected optical layout study")
    if name in PROBLEMS:
        problem = EXAMPLES / "optimization" / (PROBLEMS[name] + ".json")
        if sources["problem"] != file_hash(problem):
            raise ValueError(f"Different optimization problem for {name}")
    if saved["evaluator"] == "roomair":
        base = folder / saved["baseline_id"]
        scope = json.loads((base / "result.json").read_bytes())["details"]["scope"]
        origin = json.loads((base / "source.json").read_bytes())
        original = json.loads((EXAMPLES / "optimization/roomair-config.json").read_bytes())
        if name in CASES:
            spec, original = catalogue(name)
            if saved["policy"] != spec["policy"]:
                raise ValueError("Different zoning decision or search budget")
        if (scope["building"] != "14870" or scope["site"] != "10257" or scope["served_rooms"] != 7
                or scope["floors"] != 2 or round(scope["energyplus_m2"], 2) != 109.23
                or origin["configuration"] != original
                or any(origin["inputs"][k] != sources[k] for k in ("model", "epw"))
                or origin["inputs"]["engine"] != sources["energyplus"]):
            raise ValueError("Different dwelling or control settings")
        return scope["credit"] + " " + scope["source"]
    required = {}
    if saved["evaluator"] == "air":
        required["model"] = "model-readback/model.json"
    else:
        required["annual"] = "optimization/annual-config.json"
        required["epw"] = "annual-energy/USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw.gz"
        if saved["evaluator"] == "coupled":
            required["model"] = "optimization/supply.json"
        if name == "integrated":
            required.update(optics="optimization/optics.json", ies="lighting/synthetic-1000cd.ies")
    if any(sources[k] != file_hash(EXAMPLES / p) for k, p in required.items()):
        raise ValueError(f"Different example inputs for {name}")
    return ""


def floors(path, source):
    """Display original floor polygons, including voids and unserved rooms."""
    from bsa.field import spaces

    path = Path(path).resolve()
    if not workspace.allowed(path) or file_hash(path) != source:
        raise ValueError("The selected survey does not match this ledger")
    model = json.loads(path.read_bytes())
    if file_hash(path) != source or model["units"] != "metres, +X east +Y north +Z up":
        raise ValueError("Changed survey or frame")
    outlines = {}
    for items in spaces.parse(model).values():
        for item in items:
            if item["category"] != "area":
                continue
            geom = item["p"]
            rings = []
            for polygon in [geom] if geom.geom_type == "Polygon" else geom.geoms:
                for ring in [polygon.exterior, *polygon.interiors]:
                    rings.append([[round(x, 5), round(y, 5)] for x, y in ring.coords])
            outlines[item["id"]] = dict(level=item["z"], floor=item["floor"], use=item["kind"],
                                         rings=rings, center=spaces.xy(spaces.seed(geom)))
    return outlines


def room_values(folder, saved, outlines):
    result = {}
    for row in saved["candidates"]:
        if not row["feasible"] and row["id"] != saved["baseline_id"]:
            continue
        items = {}
        with (folder / row["id"] / "zones.csv").open(encoding="utf8", newline="") as file:
            for z in csv.DictReader(file):
                item = outlines[z["room_id"]]
                if z["floor"] != item["floor"] or z["use"] != item["use"] or z["zone"] in items:
                    raise ValueError("Inconsistent zone key or usage")
                items[z["zone"]] = dict(room=z["room_id"], heat=float(z["heat_c"]),
                    primary=float(z["comfort_fraction"]), sensitivity=float(z["sensitivity_fraction"]),
                    outside=int(z["outside_or_unavailable_h"]))
        if len(items) != 7 or sum(x["outside"] for x in items.values()) != row["metrics"]["awake_discomfort_h"]:
            raise ValueError("Inconsistent comfort table")
        result[row["id"]] = items
    return result


def sensor_grids(folder, saved):
    result = {}
    for i, layout in enumerate(saved["variables"]["lighting"], 1):
        rooms = []
        for room in sorted((folder / "lighting" / f"L{i:03d}").glob("R*")):
            scene = json.loads((room / "scene.json").read_bytes())
            with (room / "simulation/illuminance.csv").open(encoding="utf8", newline="") as file:
                sensors = [[float(r[v]) for v in ("x_m", "y_m", "total_lux")] for r in csv.DictReader(file)]
            rooms.append(dict(name=scene["name"], size=scene["room"]["size_m"][:2], sensors=sensors,
                              lights=[f["position_m"][:2] for f in scene["luminaires"]]))
        points = [v for room in rooms for _, _, v in room["sensors"]]
        match = next(r for r in saved["candidates"] if r["choices"]["lighting"] == layout)
        if (len(points) != 102 or not math.isclose(min(points), match["metrics"]["minimum_lux"])
                or sum(len(r["lights"]) for r in rooms) != match["metrics"]["luminaire_count"]):
            raise ValueError("Inconsistent optical grid")
        result[layout] = rooms
    return result


def check_sheets(folder, saved):
    """Accept only a PDF bound to the selected model and original schedule."""
    location = folder.parent / "review" / folder.name
    if not location.resolve().is_relative_to(folder.parent):
        raise ValueError("Expected drawing folder inside the project")
    selected = folder / saved["selected_id"]
    report = json.loads((location / "plan-report.json").read_bytes())
    inspection = json.loads((location / "inspection/report.json").read_bytes())
    for name in ("drawings.pdf", "plan.dxf", "inspection/report.json", "duct-inlets.csv", "terminal-points.csv"):
        if file_hash(location / name) != report["files"][name]:
            raise ValueError("Changed air coordination set")
    observation = location / "inspection/observation.json"
    problem = EXAMPLES / "optimization" / (PROBLEMS[folder.name] + ".json")
    brief = location.parent / (folder.name + "-brief.json")
    if (inspection["air"] != "pass" or report["air"] != "pass"
            or file_hash(observation) != inspection["files"]["observation.json"]
            or json.loads(observation.read_bytes()) != json.loads((selected / "model.json").read_bytes())
            or file_hash(brief) != inspection["brief_sha256"]
            or json.loads(brief.read_bytes()) != json.loads(problem.read_bytes())["air"]["brief"]):
        raise ValueError("Drawing source differs from selected model or brief")
    return report["files"]["drawings.pdf"]


def progression(saved, index, domain):
    """Trace an adaptive search under the original criteria on a complete catalogue."""
    if not saved["search_complete"] or not saved["pareto_ids"]:
        return None
    full = [index[uid] for uid in saved["pareto_ids"]]
    policy = dict(saved["policy"], constraints=[])  # Recorded failures already include these limits.
    report = benchmark.compare(saved, domain, policy, full, saved["space_size"])
    goals = sorted(policy["objectives"].items())
    changes, front = [], Frontier()
    for i, uid in enumerate(report["trial_ids"], 1):
        row = index[uid]
        if not row["feasible"]:
            continue
        front.add(objective_values(goals, row["metrics"])[0], dict(row, id=f"C{i:05d}", original=uid))
        chosen = front.ranked()[0]["original"]
        if not changes or chosen != changes[-1][1]:
            changes.append([i, chosen])
    if changes[-1][1] != report["selected_id"] or set(report["pareto_ids"]) != set(saved["pareto_ids"]):
        raise ValueError("Inconsistent adaptive search trace")
    return dict(order=report["trial_ids"], first=report["first_optimal_trial"], changes=changes)


def compare_trials(full, limited):
    """The independently executed limited search must match the predictions in order."""
    for field in ("variables", "units"):
        if full[field] != limited[field]:
            raise ValueError("Different control variables or metrics")
    for field, separate in (("inputs", "problem"), ("policy", "search")):
        if ({k: v for k, v in full[field].items() if k != separate} !=
                {k: v for k, v in limited[field].items() if k != separate}):
            raise ValueError("Search comparison requires matching physical inputs and priorities")
    index = {r["id"]: r for r in full["candidates"]}
    order = full["trace"]["order"][:limited["evaluated_count"]]
    for uid, other in zip(order, limited["candidates"], strict=True):
        if any(index[uid][k] != other[k] for k in ("choices", "metrics", "failures", "score")):
            raise ValueError("The live adaptive search differs from the catalogue trace")
    return len(order)


def assemble(output, studies, building=None, sheets=False):
    output = Path(output).resolve()
    if not workspace.intake_output(output) or output.suffix.lower() != ".html":
        raise ValueError("Select a new HTML file in the host study workspace")
    cases, surveys = {}, {}
    for name in studies:
        if name not in {*PROBLEMS, *CASES} or name in cases:
            raise ValueError("Use unique documented example directory names")
        folder = output.parent / name
        if folder.resolve().parent != output.parent:
            raise ValueError("Use a sibling directory in the same study workspace")
        saved, digest, domain = read_study(folder)
        index = {r["id"]: r for r in saved["candidates"]}
        rates = exchange_rates([index[k] for k in saved["pareto_ids"]], saved["policy"]["objectives"])
        case = dict(saved, digest=digest, exchange_rates=rates, credit=context(name, folder, saved),
                    trace=progression(saved, index, domain))
        if name == "integrated":
            case["grids"] = sensor_grids(folder, saved)
        if sheets and name in ("integrated", "robust"):
            case["drawing_digest"] = check_sheets(folder, saved)
        if building and saved["evaluator"] == "roomair":
            key = saved["inputs"]["model"]
            if key not in surveys:
                surveys[key] = floors(building, key)
            case["rooms"] = room_values(folder, saved, surveys[key])
        cases[name] = case
    if not cases:
        raise ValueError("Choose at least one completed study")
    if "ternary" in cases and "independent" in cases:
        cases["ternary"]["live_trials"] = compare_trials(cases["ternary"], cases["independent"])
    template = Path(__file__).with_name("compare.html").read_text(encoding="utf8")
    template = template.replace("/* maps */", Path(__file__).with_name("maps.js").read_text(encoding="utf8"))
    template = template.replace("/* budget */", Path(__file__).with_name("budget.js").read_text(encoding="utf8"))
    payload = json.dumps(dict(cases=cases, surveys=surveys), ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    with output.open("x", encoding="utf8") as file:
        file.write(template.replace("<!--cases-->", payload.replace("<", r"\u003c")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("studies", nargs="+")
    parser.add_argument("--building", type=Path, help="Optional original survey to display room polygons")
    parser.add_argument("--sheets", action="store_true", help="Bind the original air coordination sets in review/")
    args = parser.parse_args()
    assemble(args.output, args.studies, args.building, args.sheets)
