"""Build a self-contained Chinese decision view of the documented example runs."""

import argparse
import csv
import json
import math
from pathlib import Path
import re

from bsa import workspace
from bsa.optimization import benchmark, mounting
from bsa.optimization.decision import read_study
from bsa.optimization.search import Frontier, objective_values
from bsa.optimization.tradeoffs import exchange_rates
from bsa.source_refs import file_hash

if __package__:
    from .links import deliveries, requested_books
    from .zoned import CASES, CONTROLLER, LOW_STATIC, ROOM_COOLING, SEASONS, TARGETED, catalogue
else:
    from links import deliveries, requested_books
    from zoned import CASES, CONTROLLER, LOW_STATIC, ROOM_COOLING, SEASONS, TARGETED, catalogue

EXAMPLES = workspace.ROOT / "examples"
AC026 = {*LOW_STATIC, *SEASONS, CONTROLLER, TARGETED, ROOM_COOLING}
PROBLEMS = {"integrated": "coupled", "branches": "branches", "coupled-current": "coupled", "annual-current": "annual",
            "air-current": "air", "robust": "robust", "swiss": "roomair"}


def context(name, folder, saved):
    """The Chinese labels and conversions apply only to these fixtures."""
    sources = saved["inputs"]
    if name not in PROBLEMS and saved["evaluator"] != "roomair":
        raise ValueError("Expected a zoned residential study")
    if ("optics" in sources) != (name in ("integrated", "branches")):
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
        if name in CASES or name in AC026:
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
        if "optics" in sources:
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


def room_values(folder, saved, outlines, hourly_cache=None):
    from bsa.optimization.room_limits import read_rooms

    result = {}
    common = None
    for row in saved["candidates"]:
        if not row["feasible"] and row["id"] != saved["baseline_id"]:
            continue
        basis, counts = read_rooms(folder / row["id"], row)
        if common is None:
            common = basis
        if basis != common or basis["speed_ms"] != {"primary": 0.1, "sensitivity": 0.2}:
            raise ValueError("Unexpected rooms or air speed assumptions for the example viewer")
        if hourly_cache is not None:
            hourly_cache[row["id"]] = basis, counts
        items = {}
        with (folder / row["id"] / "zones.csv").open(encoding="utf8", newline="") as file:
            for z in csv.DictReader(file):
                item = outlines[z["room_id"]]
                if z["floor"] != item["floor"] or z["use"] != item["use"] or z["zone"] in items:
                    raise ValueError("Inconsistent zone key or usage")
                items[z["zone"]] = dict(room=z["room_id"], heat=float(z["heat_c"]), cool=float(z["cool_c"]),
                    primary=float(z["comfort_fraction"]), sensitivity=float(z["sensitivity_fraction"]),
                    outside=counts[z["zone"]]["primary"], alternate=counts[z["zone"]]["sensitivity"])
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


def hourly_results(folder, saved, domain, cache):
    """Check native records for every row the viewer can select or display as a reference."""
    from bsa.optimization import hourly_speed

    subset = dict(saved, candidates=[r for r in saved["candidates"] if r["id"] in cache])
    data, _, evidence, profiles = hourly_speed.augment(subset, domain, lambda uid: folder / uid, cache)
    if evidence["comfort_target"] != 0.8 or evidence["awake_h_per_room"] != 3285:
        raise ValueError("Expected the original awake period and target for this dwelling")
    values = {row["id"]: {k: row["metrics"][k] for k in hourly_speed.UNITS} for row in data["candidates"]}
    return dict(evidence=evidence, profiles=profiles, values=values, units=hourly_speed.UNITS)


def check_sheets(folder, saved, *, energy_first=False):
    """Accept only a PDF bound to the selected model and original schedule."""
    tag = "energy-first" if energy_first else folder.name
    location = folder.parent / "review" / tag
    if not location.resolve().is_relative_to(folder.parent):
        raise ValueError("Expected drawing folder inside the project")
    selected = folder / saved["selected_id"]
    if energy_first:
        reference = saved["shared"][saved["selected_id"]]
        selected = folder / "air" / reference["air"]
    report = json.loads((location / "plan-report.json").read_bytes())
    inspection = json.loads((location / "inspection/report.json").read_bytes())
    for name in ("drawings.pdf", "plan.dxf", "inspection/report.json", "duct-inlets.csv", "terminal-points.csv"):
        if file_hash(location / name) != report["files"][name]:
            raise ValueError("Changed air coordination set")
    observation = location / "inspection/observation.json"
    problem = EXAMPLES / "optimization" / (PROBLEMS[folder.name] + ".json")
    brief = location.parent / (tag + "-brief.json")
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


def compare_schedules(expanded, bundled):
    """Reconcile each physically identical combination by its five measured bore selections."""
    def unchanged(case):
        return {k: v for k, v in case["inputs"].items() if k != "problem"}

    if unchanged(expanded) != unchanged(bundled):
        raise ValueError("Different physical studies")
    spec = json.loads((EXAMPLES / "optimization/coupled.json").read_bytes())
    options = spec["air"]["sizes"]["supply"]["options"]
    full = {tuple(sorted(r["choices"].items())): r for r in expanded["candidates"]}
    crosswalk = {}
    for row in bundled["candidates"]:
        x = row["choices"].copy()
        sizes = options[x.pop("duct.supply")]
        x.update({"duct." + k: "D" + str(round(1000 * v)) for k, v in sizes.items()})
        other = full[tuple(sorted(x.items()))]
        if any(row[k] != other[k] for k in ("metrics", "failures", "score")):
            raise ValueError("Physical results changed for a bundled schedule")
        crosswalk[row["id"]] = other["id"]
    return dict(count=len(crosswalk), bundled_id=bundled["selected_id"],
                expanded_id=crosswalk[bundled["selected_id"]])


def priority_sheet(folder, saved, domain):
    """Reconstruct the example decision to identify the alternate drawing, independent of the browser."""
    from bsa.optimization.decision import _rank
    from bsa.optimization.factored import evidence

    prefs = json.loads((EXAMPLES / "optimization/energy-first.json").read_bytes())
    chosen = _rank(saved, prefs, domain)
    uid = chosen["selected_id"]
    if not uid or not evidence(folder, saved, chosen["selection"])["shared"]:
        raise ValueError("Expected an independently sized alternative with a shared annual request")
    digest = check_sheets(folder, dict(saved, selected_id=uid), energy_first=True)
    return dict(id=uid, drawing_digest=digest)


def compare_equipment(parent, cases, name, building):
    """Rebuild the same product-space ledger as reselect, then bind each room back to its source."""
    from bsa.optimization import equipment
    from bsa.optimization.decision import _rank

    first = LOW_STATIC[name]
    studies = [(parent / k, cases[k], cases[k]["digest"]) for k in (first, name)]
    joint, domain, digest, sources, origins, exclusions = equipment.combine(studies, building)
    prefs = dict(schema="bsa.decision/1", objectives=joint["policy"]["objectives"],
                 source=joint["policy"]["source"], additional_constraints=[])
    decision = _rank(joint, prefs, domain, digest, exclusions=exclusions)
    initial = joint["feasible_count"]
    for row in joint["candidates"]:
        if row["id"] in exclusions:
            row["failures"].extend(exclusions[row["id"]])
            row["feasible"] = False
    for field in ("selected_id", "feasible_count", "pareto_ids", "selected_minus_baseline"):
        joint[field] = decision[field]
    index = {r["id"]: r for r in joint["candidates"]}
    folders = {"FDXM": first, "AC026": name}
    rooms = {}
    for uid, original in origins.items():
        if index[uid]["feasible"] or uid == joint["baseline_id"]:
            rooms[uid] = cases[folders[original["system"]]]["rooms"][original["candidate_id"]]
    front = [index[k] for k in joint["pareto_ids"]]
    return dict(joint, digest=digest, rooms=rooms, inputs={"model": cases[first]["inputs"]["model"]},
                credit=cases[first]["credit"], trace=progression(joint, index, domain),
                exchange_rates=exchange_rates(front, joint["policy"]["objectives"]),
                paired=dict(original=initial, folders=folders, origins=origins, sources=sources))


def assemble(output, studies, building=None, sheets=False, dwellings=(), energy_first_sheet=False, *,
             reading_copy=False, summary_pdf=None, full_html=None, hourly=()):
    output = Path(output).resolve()
    suffix = ".zip" if reading_copy else ".html"
    if not workspace.intake_output(output) or output.suffix.lower() != suffix:
        raise ValueError(f"Select a new {suffix} file in the host study workspace")
    if summary_pdf is not None and not reading_copy:
        raise ValueError("A summary PDF requires a reading copy")
    if output.exists():
        raise FileExistsError(output)
    if full_html is not None:
        full_html = Path(full_html).resolve()
        if not reading_copy or full_html.parent != output.parent or full_html.suffix.lower() != ".html":
            raise ValueError("A simultaneous full viewer requires a new sibling HTML path and reading copy")
        if full_html.exists():
            raise FileExistsError(full_html)
    if hourly and (not building or not set(hourly) <= set(studies) or len(set(hourly)) != len(hourly)):
        raise ValueError("Supply a building and distinct included dwelling studies for hourly checks")
    cases, surveys = {}, {}
    if energy_first_sheet and "branches" not in studies:
        raise ValueError("The energy-first sheet requires the branches study")
    linked = requested_books(studies, dwellings)
    for name in studies:
        if name not in {*PROBLEMS, *CASES, *AC026} or name in cases:
            raise ValueError("Use unique documented example directory names")
        folder = output.parent / name
        if folder.resolve().parent != output.parent:
            raise ValueError("Use a sibling directory in the same study workspace")
        saved, digest, domain = read_study(folder)
        index = {r["id"]: r for r in saved["candidates"]}
        rates = exchange_rates([index[k] for k in saved["pareto_ids"]], saved["policy"]["objectives"])
        case = dict(saved, digest=digest, exchange_rates=rates, credit=context(name, folder, saved),
                    trace=progression(saved, index, domain))
        if saved["evaluator"] == "roomair":
            config = json.loads((folder / saved["baseline_id"] / "source.json").read_bytes())["configuration"]
            case["thermostats"] = {k: config["options"][k] for k in ("heating", "cooling")}
            case["family"] = "AC026" if name in AC026 else "FDXM"
        if "optics" in saved["inputs"]:
            case["grids"] = sensor_grids(folder, saved)
        if name == "branches":
            mapping = json.loads((folder / "factorization.json").read_bytes())
            shared = mapping["assignments"]
            if set(shared) != set(index) or any(
                set(v) != {"air", "annual"} or not all(re.fullmatch(r"C[0-9]{5}", j) for j in v.values())
                for v in shared.values()
            ):
                raise ValueError("Unrecognized shared job mapping")
            case.update(shared=shared, counts=mapping["counts"])
            if energy_first_sheet:
                case["energy_first"] = priority_sheet(folder, case, domain)
        if sheets and name in ("integrated", "robust", "branches"):
            case["drawing_digest"] = check_sheets(folder, saved)
        if name in hourly and saved["evaluator"] != "roomair":
            raise ValueError("Hourly speed analysis requires a dwelling study")
        if building and saved["evaluator"] == "roomair":
            case["height"], _ = mounting.screen(folder, saved, building)
            key = saved["inputs"]["model"]
            if key not in surveys:
                surveys[key] = floors(building, key)
            cache = {} if name in hourly else None
            case["rooms"] = room_values(folder, saved, surveys[key], cache)
            if cache is not None:
                case["hourly"] = hourly_results(folder, saved, domain, cache)
        if name in linked:
            case.update(deliveries(folder, saved, linked[name], case.get("height")))
        cases[name] = case
    if not cases:
        raise ValueError("Choose at least one completed study")
    if "ternary" in cases and "independent" in cases:
        cases["ternary"]["live_trials"] = compare_trials(cases["ternary"], cases["independent"])
    if "branches" in cases and "integrated" in cases:
        cases["branches"]["bundled"] = compare_schedules(cases["branches"], cases["integrated"])
    if building:
        for name in reversed(LOW_STATIC):
            if name in cases and LOW_STATIC[name] in cases:
                comparison = compare_equipment(output.parent, cases, name, building)
                first = next(iter(cases))
                cases = {first: cases[first], "equipment": comparison, **cases}
                break
    template = Path(__file__).with_name("compare.html").read_text(encoding="utf8")
    for module in ("maps", "budget", "choices", "conflicts", "effects", "questions",
                   "zoning", "comfort", "controller", "hourly", "duration", "sharing"):
        source = Path(__file__).with_name(module + ".js").read_text(encoding="utf8")
        template = template.replace(f"/* {module} */", source)
    if reading_copy:
        if __package__:
            from .reading import write_copy
        else:
            from reading import write_copy
        write_copy(output, cases, surveys, template, summary_pdf)
        if full_html is None:
            return
        output = full_html
    payload = json.dumps(dict(cases=cases, surveys=surveys), ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    with output.open("x", encoding="utf8") as file:
        file.write(template.replace("<!--cases-->", payload.replace("<", r"\u003c")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("studies", nargs="+")
    parser.add_argument("--building", type=Path, help="Optional original survey to display room polygons")
    parser.add_argument("--sheets", action="store_true", help="Bind the original air coordination sets in review/")
    parser.add_argument("--energy-first-sheet", action="store_true", help="Also bind review/energy-first to branches")
    parser.add_argument("--dwelling", nargs=2, metavar=("CASE[@ID]", "DIRECTORY"), action="append", default=[],
                        help="Link one checked delivery to the original choice or a specified candidate. Repeatable.")
    parser.add_argument("--reading-copy", action="store_true", help="Write a ZIP for offline viewing without native runs")
    parser.add_argument("--summary-pdf", type=Path, help="Optional sibling briefing PDF to include in the reading copy")
    parser.add_argument("--full-html", type=Path, help="Also save the full project viewer alongside a reading copy")
    parser.add_argument("--hourly", action="append", metavar="CASE", default=[],
                        help="Reconstruct adverse hourly speeds from a dwelling study's SQL. Repeatable.")
    args = parser.parse_args()
    assemble(args.output, args.studies, args.building, args.sheets, args.dwelling, args.energy_first_sheet,
             reading_copy=args.reading_copy, summary_pdf=args.summary_pdf, full_html=args.full_html, hourly=args.hourly)
