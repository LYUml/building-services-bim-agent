"""Present cost switch points and performance differences on a fixed eligible set."""

from collections import defaultdict
from math import fsum

from bsa.lifecycle.choice import regret, tariff_intervals


def _best(rows, key):
    return min(rows, key=lambda row: (row["metrics"][key], row["score"], row["id"]))["id"]


def summarize(domain, ledger):
    eligible = [row for row in ledger["candidates"] if row["feasible"]]
    case = domain.book.reference
    assumptions = domain.book.scenarios[case]
    result = dict(
        currency=domain.book.currency, reference=case, feasible_count=len(eligible),
        eligibility_held_fixed=True, end_condition=domain.book.book["end_condition"],
        period_years=domain.book.book["period_years"], by_source_count={}, issued_ids=[],
        scenario_optima={}, tariff_intervals=[], minimax_ids=[], minimax_regret=None,
        policy_id=ledger["selected_id"], design_accepted=False,
    )
    issue = {ledger["baseline_id"]} if ledger["baseline_id"] else set()
    if eligible:
        groups = defaultdict(list)
        costs, lines = {}, {}
        for row in eligible:
            uid, m = row["id"], row["metrics"]
            groups[m["source_count"]].append(row)
            costs[uid] = {name: m["lcc." + name] for name in domain.book.scenarios}
            non_energy = fsum(m[k] for k in ("initial_cost", "maintenance_pv", "replacement_pv",
                                               "removal_pv", "residual_credit_pv"))
            peak = m["peak_electric_kw"] * assumptions.spec["peak_per_kw_year"]
            lines[uid] = (non_energy + peak * assumptions.energy_factor,
                          m["electricity_kwh"] * assumptions.energy_factor)
        sensitivity = regret(costs)
        for count, records in sorted(groups.items()):
            best = min(records, key=lambda r: (r["score"], r["id"]))
            result["by_source_count"][str(count)] = dict(
                feasible=len(records), weighted_id=best["id"],
                min_cost_id=_best(records, "life_cycle_cost"),
                min_energy_id=_best(records, "electricity_kwh"),
            )
            issue.add(best["id"])
        result.update(
            minimax_ids=sensitivity["minimax_ids"], minimax_regret=sensitivity["minimax_regret"],
            selected_worst_regret=sensitivity["worst_by_id"][ledger["selected_id"]],
            minimum_cost=sensitivity["minimum_cost"], scenario_optima=sensitivity["minimizing_ids"],
            tariff_intervals=tariff_intervals(lines),
            least_electricity_id=_best(eligible, "electricity_kwh"),
            least_capital_id=_best(eligible, "initial_cost"),
        )
        issue.update((ledger["selected_id"], result["least_electricity_id"], result["least_capital_id"],
                      sensitivity["minimax_ids"][0]))
        issue.update(ids[0] for ids in result["scenario_optima"].values())
    result["issued_ids"] = sorted(issue)
    return result
