"""Account for each shortlist before disclosing the smaller joint decision table."""

from collections import Counter

from bsa.system_design import evidence


def route_counts(routes):
    settings = routes["settings"]
    assignments = routes["allocations"]
    valid = sum(a["valid"] for a in assignments)
    intermediate = sum(a.get("before_source_count_limit", len(a["retained"])) for a in assignments)
    counts = Counter(str(len(r["trees"])) for r in routes["layouts"].values())
    return dict(requested={k: settings.get(k) for k in (
        "mode", "min_sources", "max_sources", "max_rooms_per_source", "paths_per_exit",
        "layouts_per_assignment", "layouts_per_source_count")},
        tested=routes["tested_forests"], valid_before_shortlists=valid,
        after_assignment_limit=intermediate, admitted=len(routes["layouts"]),
        admitted_by_feed_count=dict(sorted(counts.items())), exhaustive_on_grid=routes["exhaustive_on_grid"])


def record(folder, join, records, saved, verify):
    """Keep service identifiers independent of the numbering of joint combinations."""
    study = join.reduction
    evidence.record(folder / "dominance.json", study.record(), verify, compact=True)
    routes = {name: route_counts(layer["routes"]) for system in (join.air, join.water, join.power)
              for name, layer in system.levels.items()}
    annual = dict(catalogue=saved["space_size"], evaluated=saved["evaluated_count"],
                  simulation_limit=records.operation["max_simulations"], jobs=len(records.index["requests"]),
                  profiles_admitted=len(join.profiles))
    return dict(method="strict_dominance", ledger="dominance.json", annual=annual, routing=routes,
                support_sets=len(study.alternatives), pairs_retained=len(study.equal),
                combinations_csv="retained_rows_only", tie_counts="all_eligible_combinations")
