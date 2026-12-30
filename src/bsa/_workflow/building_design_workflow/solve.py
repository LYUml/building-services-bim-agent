"""Run the complete physical join, prove the objective and reopen the issued alternatives."""

from collections import Counter
from math import isclose
from pathlib import Path

from bsa.mep_design import bound, catalogue, services
from bsa.mep_design.join import Join
from bsa.mep_design.rank import rank
from bsa.optimization.receipts import _same
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash
from bsa.system_design import evidence
from . import annual, intake, issue, sites


def _stop(join):
    if not join.air.variants:
        return "annual_load_over_capacity"
    for system in (join.water, join.power):
        if not system.layouts:
            return "no_" + system.service + "_route"
        if not system.variants:
            return "no_" + system.service + "_duty"
    if not join.counts["coordinated"]:
        return "no_common_clearance"
    if not join.eligible:
        return "over_capital_budget"
    return "generated_combinations_exhausted"


def _registries(folder, pool, verify):
    variants = {v.uid: v.record() for v in pool.variants.values()}
    evidence.record(folder / (pool.service + ".json"),
                    dict(variants=variants, rejected=pool.rejected), verify, compact=True)
    if pool.service != "air":
        for key, entry in pool.levels.items():
            evidence.record(folder / (key + "-site.json"), entry["site"], verify, compact=True)
            evidence.record(folder / (key + "-routes.json"), entry["routes"], verify, compact=True)


def _joint(folder, upstream, problem, saved, brief, model, book, verify):
    site = load_json(upstream / "site.json")
    sample = next(row for row in saved["candidates"] if row["feasible"])
    job = load_json(upstream / "simulations.json")["assignments"][sample["id"]]
    if not isinstance(job, str) or not job.startswith("E") or not job[1:].isdecimal():
        raise ValueError("Invalid annual assignment")
    hours = load_json(upstream / "annual" / job / "result.json")["details"]["hours"]
    if type(hours) is not int or hours not in (8760, 8784):
        raise ValueError("Complete hourly annual operation required")

    def pool(name):
        config = brief[name]
        planes = sites.compile_layers(config, site, model)
        return services.generate(name, config, site, planes, book, days=hours // 24)

    power, water = pool("power"), pool("water")
    air, profiles = annual.generate(upstream, model, saved, problem, book, power)
    if any(len(p.facility_w) != hours for p in profiles.values()):
        raise ValueError("Calendar length differs from the annual meter data")
    pools = air, water, power
    for system in pools:
        _registries(folder, system, verify)
    join = Join(pools, profiles, book, brief)
    decision = rank(join)
    proof = bound.certify(join, decision)
    evidence.record(folder / "optimality.json", proof, verify)
    evidence.record(folder / "ranking.json", decision, verify)
    evidence.table(folder / "combinations.csv", (v.record() for v in join.eligible), verify)
    indexed = {v.uid: v for v in join.eligible}
    targets = sorted(set(decision["winners"].values()) | set(decision["best_by_feeds"].values()))
    issued = [issue.issue(join, indexed[uid], folder / uid, verify=verify) for uid in targets]
    selected = indexed.get(decision["selected"])
    ties = Counter()
    for row in join.eligible:
        for key, winner in decision["winners"].items():
            if isclose(bound._value(row, key), bound._value(indexed[winner], key),
                       abs_tol=1e-7, rel_tol=1e-12):
                ties[key] += 1
    results = dict(stop=_stop(join), selected_id=decision["selected"],
                   selection=selected.record() if selected else None, issued=issued,
                   profiles=len(profiles), hours=hours, counts=join.counts, spatial=join.clear.output,
                   services={p.service: p.counts() for p in pools}, pareto_count=len(decision["pareto_ids"]),
                   winners=decision["winners"], ties=dict(ties), certificate=proof["status"],
                   complete_grid=all(level["routes"]["exhaustive_on_grid"]
                                     for p in pools for level in p.levels.values()))
    return results, join, decision


def execute(model, folder, *, brief, verify, air_study=None, air=None, workers=1, **thermal):
    model = intake.source(model, "IFC model")
    path = intake.source(brief, "services brief")
    spec = load_json(path)
    catalogue.check(spec)
    root, receipt = intake.destination(folder, model, path, air_study, verify, [air, *thermal.values()])
    inputs = dict(model_sha256=file_hash(model), brief_sha256=file_hash(path),
                  annual_source="linked" if air_study is not None else "embedded")
    if verify:
        _same({key: receipt["inputs"][key] for key in inputs}, inputs, "model, brief or study mode")
    if type(workers) is not int or not 1 <= workers <= 8:
        raise ValueError("Choose 1 to 8 workers")
    if not verify:
        root.mkdir(parents=True, exist_ok=False)
    upstream, problem, saved, refs = intake.study(model, root, verify, air_study=air_study, air=air,
                                                 workers=workers, **thermal)
    refs.update(inputs)
    book = catalogue.economics(problem["prices"], spec["prices"])
    evidence.record(root / "sources.json", refs, verify)
    evidence.record(root / "brief.json", spec, verify)
    evidence.record(root / "price-book.json", book.book, verify)
    if saved["feasible_count"]:
        results, join, decision = _joint(root, upstream, problem, saved, spec, model, book, verify)
    else:
        join = decision = None
        results = dict(stop="no_eligible_annual_design", complete_grid=False, selected_id=None,
                       selection=None, issued=[], services={}, winners={}, pareto_count=0,
                       counts=dict(eligible=0), certificate="empty_annual_support")
    summary = dict(schema="bsa.building-result/1", **results,
                   source_designs=saved["evaluated_count"], annual_eligible=saved["feasible_count"],
                   annual_search_complete=saved["search_complete"], annual_source=inputs["annual_source"],
                   criterion=spec["policy"]["criterion"], currency=book.currency,
                   period_years=book.book["period_years"], design_accepted=False,
                   scope="recorded_annual_and_generated_service_candidates", report="report.html")
    evidence.record(root / "summary.json", summary, verify)
    from .report import render

    evidence.write(root / "report.html", render(root, summary, join, decision, spec, book), verify)
    _same(file_hash(model), refs["model_sha256"], "model during calculation")
    _same(file_hash(path), refs["brief_sha256"], "brief during calculation")
    intake.seal(root, receipt, refs, upstream, verify)
    return summary
