"""Run the complete physical join, prove the objective and reopen the issued alternatives."""

from collections import Counter
from pathlib import Path

from bsa.mep_design import bound, catalogue, services
from bsa.mep_design.join import Join
from bsa.mep_design.rank import rank, tie_counts
from bsa.optimization.receipts import _same
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash
from bsa.system_design import evidence
from . import annual, coordination, intake, issue, lighting_records, sites
from .annual_records import Records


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
    records = Records(upstream, model, saved, problem)
    site, hours = records.site, records.hours

    def pool(name):
        config = brief[name]
        planes = sites.compile_layers(config, site, model)
        return services.generate(name, config, site, planes, book, days=hours // 24)

    power, water = pool("power"), pool("water")
    air, profiles = annual.generate(records, saved, book, power)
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
    rows = (v.record() if join.reduction is None else
            dict(v.record(), equal_electricity_count=v.electricity_ties) for v in join.eligible)
    evidence.table(folder / "combinations.csv", rows, verify)
    indexed = {v.uid: v for v in join.eligible}
    targets = sorted(set(decision["winners"].values()) | set(decision["best_by_feeds"].values()))
    issued = [issue.issue(join, indexed[uid], folder / uid, verify=verify) for uid in targets]
    selected = indexed.get(decision["selected"])
    ties = tie_counts(indexed, decision["winners"])
    results = dict(stop=_stop(join), selected_id=decision["selected"],
                   selection=selected.record() if selected else None, issued=issued,
                   profiles=len(profiles), hours=hours, counts=join.counts, spatial=join.clear.output,
                   services={p.service: p.counts() for p in pools}, pareto_count=len(decision["pareto_ids"]),
                   winners=decision["winners"], ties=ties, certificate=proof["status"],
                   complete_grid=all(level["routes"]["exhaustive_on_grid"]
                                     for p in pools for level in p.levels.values()))
    if join.reduction is not None:
        results["coordination"] = coordination.record(folder, join, records, saved, verify)
    if records.lights and records.lights.selection is not None:
        lighting = selected.pair.air.choices["lighting"] if selected else None
        results["room_selection"] = lighting_records.publish(folder, records.lights, lighting, verify)
    return results, join, decision


def execute(model, folder, *, brief=None, verify, air_study=None, air=None, workers=1,
            profile=None, prepare_only=False, **thermal):
    model = intake.source(model, "IFC model")
    digest = file_hash(model)
    if type(workers) is not int or not 1 <= workers <= 8:
        raise ValueError("Choose 1 to 8 workers")
    if type(prepare_only) is not bool:
        raise ValueError("Use a boolean for prepare_only")
    if prepare_only and profile is None:
        if (brief is None or air is None or air_study is not None
                or any(value is not None for value in thermal.values())):
            raise ValueError("Prepare a building profile or check connections with only a brief and air problem")
        from . import connection_review

        return connection_review.execute(model, digest, folder, brief, air, verify)
    from . import report

    viewer = None if prepare_only else report.snapshot()
    if profile is not None:
        from . import profile as research

        if any(x is not None for x in (brief, air, air_study, thermal.get("annual"), thermal.get("optics"))):
            raise ValueError("Use either a profile or an explicit design brief and annual inputs")
        root, receipt = intake.destination(folder, model, None, None, verify, thermal.values())
        if not prepare_only:
            thermal["energyplus"], thermal["radiance_bin"] = research.engines(
                thermal.get("energyplus"), thermal.get("radiance_bin"))
        paths, info, thermal["epw"], thermal["ies"] = research.prepare(
            model, profile, root, verify, epw=thermal.get("epw"), ies=thermal.get("ies"))
        _same(digest, info["observed"]["sha256"], "source building during measurement")
        if prepare_only:
            return research.preview(root, model, paths, info, receipt, verify)
        path, air = paths["brief"], paths["air"]
        thermal.update(annual=paths["annual"], optics=paths["optics"])
    else:
        if brief is None:
            raise ValueError("Select a building profile or provide the services brief")
        path = intake.source(brief, "services brief")
        root, receipt = intake.destination(folder, model, path, air_study, verify, [air, *thermal.values()])
    spec = load_json(path)
    catalogue.check(spec)
    inputs = dict(model_sha256=digest, brief_sha256=file_hash(path),
                  annual_source="linked" if air_study is not None else "embedded")
    if profile is not None:
        inputs.update(profile=profile, profile_sha256=file_hash(root / "inputs/profile.json"))
    if verify:
        _same({key: receipt["inputs"][key] for key in inputs}, inputs, "model, brief or study mode")
    elif profile is None:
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
    if "clearance_checks_m" in spec.get("coordination", {}):
        from . import clearance_report

        summary["clearance_study"] = clearance_report.publish(root, spec, summary, join, decision, verify)
    if profile is not None:
        summary.update(profile=profile, assumptions="inputs/profile.json", bundled_epw=info["bundled_epw"])
        if "optical_sampling" in info:
            summary["room_count"] = len(info["observed"]["spaces"])
            summary["annual_rejections"] = dict(Counter(
                reason for item in saved["candidates"] for reason in set(item["failures"])))
    evidence.record(root / "summary.json", summary, verify)
    page = report.render(root, summary, join, decision, spec, book, viewer=viewer)
    evidence.write(root / "report.html", page, verify)
    _same(file_hash(model), refs["model_sha256"], "model during calculation")
    _same(file_hash(path), refs["brief_sha256"], "brief during calculation")
    intake.seal(root, receipt, refs, upstream, verify)
    return summary
