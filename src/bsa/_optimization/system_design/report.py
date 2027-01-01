"""Compact offline geometry and decision viewer. No third-party browser runtime."""

import json
from pathlib import Path


def _paths(routes):
    trees = {}
    for uid, tree in routes["trees"].items():
        trees[uid] = dict(
            source=tree["source"], outlets=tree["outlets"],
            nodes={k: v["kind"] for k, v in tree["nodes"].items()},
            runs=[[s["a"], s["b"], s["flow_l_s"], s["length_m"], s["crossings"]] for s in tree["runs"]],
        )
    return dict(trees=trees, layouts={k: r["trees"] for k, r in routes["layouts"].items()})


def _grid(site):
    data = {k: site[k] for k in ("rooms", "transit_rooms", "obstacles", "sources", "terminals", "z_m")}
    return dict(data, points={node["id"]: node["xyz_m"][:2] for node in site["nodes"]},
                edges=[[e["a"], e["b"]] for e in site["edges"]])


def _rows(ledger):
    metrics = ["life_cycle_cost", "electricity_kwh", "source_count", "duct_length_m", "initial_cost",
               "fan_pressure_pa", "pressure_margin_pa", "opening_count", "elbow_count", "tee_count",
               "maintenance_pv", "replacement_pv", "removal_pv", "residual_credit_pv", "energy_pv",
               "peak_electric_kw", "fan_design_w"]
    metrics.extend(sorted(k for k in ledger["units"] if k not in metrics))
    choices = sorted(ledger["variables"])
    failures = {}
    rows = []
    for row in ledger["candidates"]:
        reasons = tuple(row["failures"])
        code = failures.setdefault(reasons, len(failures))
        rows.append([row["id"], code, [row["choices"][k] for k in choices],
                     [row["metrics"][k] for k in metrics]])
    return dict(metrics=metrics, choices=choices, reasons=list(failures), rows=rows)


_ROOT = Path(__file__).parent
_ACCESS = "/* access extension */"
_DATA = "<!-- design -->"


def snapshot() -> tuple[str, str]:
    """Freeze the offline viewer before any long-running simulation."""
    def source(name, *slots):
        text = (_ROOT / name).read_text(encoding="utf8")
        if not text.strip():
            raise ValueError(f"Empty distribution viewer resource: {name}")
        for slot in slots:
            if text.count(slot) != 1:
                raise ValueError(f"Expected exactly one {slot} in {name}")
        return text

    html = source("viewer.html", "/* style */", "/* viewer */", _DATA)
    html = html.replace("/* style */", source("theme.css"))
    script = source("plan.js") + "\n" + source("app.js", _ACCESS)
    return html.replace("/* viewer */", script), source("access.js")


def render(domain, ledger, costs, coverage, *, viewer=None):
    html, extension = snapshot() if viewer is None else viewer
    data = dict(
        **_grid(domain.grid.site), **_paths(domain.routes), **_rows(ledger),
        coverage=coverage, prices=domain.book.book, costs=costs, policy=ledger["policy"],
        options=domain.config, selected=ledger["selected_id"], baseline=ledger["baseline_id"],
        front=ledger["pareto_ids"], units=ledger["units"],
    )
    encoded = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"), sort_keys=True)
    # Keep the large ASCII ledger out of the viewer's wide Unicode string.
    del data
    access = extension if coverage.get("coordination", {}).get("service_access") else ""
    template = html.replace(_ACCESS, access).encode("utf8")
    payload = encoded.replace("<", r"\u003c").encode("ascii")
    del encoded
    return template.replace(_DATA.encode("ascii"), payload)
