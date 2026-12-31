"""Compact offline inspection of joint decisions. Only numeric arrays are rounded for display."""

import json
from pathlib import Path

from bsa.readback.codec import load_json
from bsa.service_routes.geometry import asset


def _geometry(layout):
    nodes, runs = [], []
    grid = layout.grid
    for tree in layout.trees:
        for k, n in tree["nodes"].items():
            nodes.append([asset(k, n), n["kind"], *grid.xyz[k][:2]])
        for r in tree["runs"]:
            runs.append([*grid.xyz[r["a"]][:2], *grid.xyz[r["b"]][:2], r[grid.duty_key]])
    return dict(z=grid.site["z_m"], nodes=nodes, runs=runs,
                fixtures=[[v["id"], *v["centre_m"]] for v in layout.fixtures])


def _pool(pool, ids):
    rows, layouts = {}, {}
    needed = {"source_count", "duct_length_m", "electricity_kwh", "flow_l_s", "fan_pressure_pa",
              "pressure_margin_pa", "luminaire_count", "minimum_lux", "lowest_room_average_lux",
              "occupied_discomfort_kh", "max_zone_unmet_h", "ventilation_fan_kwh", "booster_w",
              "max_drop_percent", "max_feed_a", "protected_circuits", "length_m", "min_head_margin_m",
              "peak_velocity_m_s", "water_m3", "lighting_kwh", "ptac_kwh", "equipment_kwh"}
    for uid in sorted(ids):
        v = pool.variants[uid]
        key = v.geometry
        if key not in layouts:
            layouts[key] = _geometry(pool.layouts[key])
        sections = [[s["id"], s["section"], s["length_m"], s["outer_m"]] for s in v.segments]
        rows[uid] = dict(g=key, choice=v.choices, values={k: u for k, u in v.metrics.items() if k in needed},
                         segments=sections, job=v.job)
    return dict(options=rows, layouts=layouts)


def data(root, summary, join, decision, spec, book):
    result = dict(summary=summary, decision=decision, policy=spec["policy"], operation=spec["operation"],
                  source=spec["source"], basis=book.book["source"], scenarios=list(book.scenarios),
                  reference=book.reference, gap=spec["clearance_m"], rates=book.book["scenarios"])
    if join is None:
        return result
    site = join.air.levels["A"]["site"]
    result.update(frame=site["frame"], rooms=site["rooms"], transit=site["transit_rooms"],
                  obstacles=site["obstacles"], groups={}, native={}, diagnostics={})
    for i, pool in enumerate((join.air, join.water, join.power)):
        ids = {row.ids[i] for row in join.eligible}
        result["groups"][pool.service] = _pool(pool, ids)
        result["diagnostics"][pool.service] = {
            "levels": {key: item["site"]["failures"] for key, item in pool.levels.items()},
            "examples": list(pool.rejected.values())[:4],
        }
    for entity in summary["issued"]:
        uid = entity["id"]
        costs = load_json(root / uid / "costs.json")["scenarios"]
        result["native"][uid] = dict(
            checks=entity, gaps=load_json(root / uid / "clearance.json")["pairs"],
            pv={k: case["present"] for k, case in costs.items()},
            flows={k: [[v["year"], v["cost"], v["discounted"]] for v in case["cash_flows"]]
                   for k, case in costs.items()},
        )
    result["points"] = [[x.uid, *x.ids, x.capital, x.kwh, x.peak, x.pair.loss, x.regret,
                         *[x.prices[k] for k in book.scenarios]] for x in join.eligible]
    if "coordination" in summary:
        result["energyTies"] = {x.uid: x.electricity_ties for x in join.eligible}
    return result


_ROOT = Path(__file__).parent
_NOTICE = '<section id="no"'
_DATA = "<!-- data -->"


def snapshot() -> str:
    """Capture the complete viewer before the annual and utility searches."""

    def contents(name):
        text = (_ROOT / name).read_text(encoding="utf8")
        if not text.strip():
            raise ValueError(f"Empty building viewer resource: {name}")
        return text

    view = contents("index.html")
    for slot in ("/* style */", "/* viewer */", _NOTICE, _DATA):
        if view.count(slot) != 1:
            raise ValueError(f"Expected exactly one {slot} in building index.html")
    script = "\n".join(contents(k + ".js") for k in ("plan", "graph", "viewer"))
    return view.replace("/* style */", contents("theme.css")).replace("/* viewer */", script)


def _reduced(view, summary):
    """Use the frozen legacy viewer for old inventories, with explicit slots for the smaller table."""
    from .profile_report import coordination_notice

    changes = {
        _NOTICE: coordination_notice(summary) + _NOTICE,
        'data-zh="全部可行组合" data-en="All eligible combinations"':
            'data-zh="保留的组合" data-en="Retained combinations"',
        't(" 个可选组合"," choices")': 't(" 个保留组合"," retained choices")',
        't("没有该可行编号。","No such eligible ID.")':
            't("保留表内无该编号。","ID outside the retained table.")',
        'function numTies(){': '''function numTies(){
  if(mode==="electricity"){
    const kWh=ranking[0][5],tol=Math.max(1e-7,Math.abs(kWh)*1e-12);
    return ranking.reduce((n,r)=>n+(Math.abs(r[5]-kWh)<=tol?D.energyTies[r[0]]:0),0);
  }''',
    }
    for slot, replacement in changes.items():
        if view.count(slot) != 1:
            raise ValueError(f"Expected one coordination viewer slot for {slot}")
        view = view.replace(slot, replacement)
    return view


def html(values, *, viewer=None):
    view = snapshot() if viewer is None else viewer
    encoded = json.dumps(values, ensure_ascii=True, allow_nan=False, separators=(",", ":"), sort_keys=True)
    if "coordination" in values.get("summary", {}):
        view = _reduced(view, values["summary"])
    if "room_selection" in values.get("summary", {}):
        from .profile_report import lighting_notice

        view = view.replace(_NOTICE, lighting_notice(values["summary"]["room_selection"]) + _NOTICE)
    if "clearance_study" in values.get("summary", {}):
        from .clearance_report import notice as clearance_notice

        view = view.replace(_NOTICE, clearance_notice(values["summary"]) + _NOTICE)
    if "annual_rejections" in values.get("summary", {}):
        from .profile_report import notice

        view = view.replace(_NOTICE, notice(values["summary"]) + _NOTICE)
    return view.replace(_DATA, encoded.replace("<", r"\u003c")).encode("utf8")


def render(root, summary, join, decision, spec, book, *, viewer=None):
    return html(data(root, summary, join, decision, spec, book), viewer=viewer)
