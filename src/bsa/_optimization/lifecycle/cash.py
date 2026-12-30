"""Discount actual cash events, including the last in-service asset's residual.

Timing and examples in NIST HB 135e2025, Chapters 3, 4 and 8. Project
assumptions supply every price, life, year-one rate and real escalation.
"""

from copy import deepcopy
from math import fsum, isclose, isfinite

from bsa.optimization.policy import number
from .inputs import quantities, validate

ASSET = ("installed", "maintenance", "replacement", "removal", "residual_credit")
UTILITY = ("electricity", "peak")
CATEGORIES = ASSET + UTILITY


def _costs(item, horizon, end):
    """Unit flows. Replace only if service is needed after retirement."""
    life = item["life_years"]
    start = 0
    flows = [dict.fromkeys(ASSET, 0.0) for _ in range(horizon + 1)]
    flows[0]["installed"] = item["installed"]
    for year in range(1, horizon + 1):
        cash = flows[year]
        cash["maintenance"] = item["annual_maintenance"]
        if year - start == life or year == horizon and end == "remove":
            cash["removal"] = item["removal"]
            if year < horizon:
                cash["replacement"] = item["replacement"]
                start = year
        elif year == horizon:
            basis = item["replacement" if start else "installed"]
            unused = (start + life - year) / life
            cash["residual_credit"] = -basis * item["residual_fraction"] * unused
    return flows


def _checked(v):
    if not isfinite(v) or abs(v) > 1e100:
        raise ValueError("Life cycle cost calculation exceeds supported range")
    return v


class _Scenario:
    def __init__(self, spec, horizon, costs):
        self.spec = spec
        discount = 1 + spec["real_discount_rate"]
        self.discounts = [discount ** -y for y in range(horizon + 1)]
        growth = 1 + spec["real_energy_growth"]
        self.utility = [0.0] + [growth ** (y - 1) for y in range(1, horizon + 1)]
        self.asset = costs
        self.factors = {key: spec["item_factors"].get(key, 1.0) for key in costs}
        self.prices = {}
        for code, events in costs.items():
            self.prices[code] = {
                name: _checked(self.factors[code] * fsum(
                    event[name] * d for event, d in zip(events, self.discounts, strict=True)
                ))
                for name in ASSET
            }
        self.energy_factor = _checked(fsum(a * d for a, d in zip(
            self.utility, self.discounts, strict=True
        )))
        self.annuity = fsum(self.discounts[1:])

    def present(self, bill, kwh, kw):
        pv = {key: _checked(fsum(self.prices[k][key] * qty for k, qty in bill.items())) for key in ASSET}
        pv["electricity"] = _checked(self.energy_factor * self.spec["electricity_per_kwh"] * kwh)
        pv["peak"] = _checked(self.energy_factor * self.spec["peak_per_kw_year"] * kw)
        total = _checked(fsum(pv.values()))
        return dict(present=pv, life_cycle_cost=total, equivalent_annual_cost=_checked(total / self.annuity),
                    kwh_present_factor=self.energy_factor)

    def cash(self, bill, kwh, kw):
        values = self.present(bill, kwh, kw)
        rows = []
        for year, d in enumerate(self.discounts):
            flows = {key: fsum(self.asset[k][year][key] * self.factors[k] * q for k, q in bill.items())
                     for key in ASSET}
            flows["electricity"] = self.utility[year] * self.spec["electricity_per_kwh"] * kwh
            flows["peak"] = self.utility[year] * self.spec["peak_per_kw_year"] * kw
            total = _checked(fsum(flows.values()))
            rows.append(dict(year=year, discount=d, **flows, cost=total, discounted=total * d))
        for name, pv in values["present"].items():
            if not isclose(fsum(row[name] * row["discount"] for row in rows), pv,
                           abs_tol=1e-8, rel_tol=1e-12):
                raise ValueError(f"Yearly cash flows disagree for {name}")
        items = {k: dict(quantity=q, factor=self.factors[k],
                         present={field: amount * q for field, amount in self.prices[k].items()})
                 for k, q in bill.items()}
        return dict(**values, cash_flows=rows, items=items)


class PriceBook:
    """Use one schedule for the entire design space, without rounding before rank."""

    def __init__(self, assumptions):
        validate(assumptions)
        self.book = deepcopy(assumptions)
        self.currency = self.book["currency"]
        self.reference = self.book["reference"]
        self.rates = self.book["rates"]
        horizon = self.book["period_years"]
        events = {key: _costs(item, horizon, self.book["end_condition"]) for key, item in self.rates.items()}
        self.scenarios = {name: _Scenario(spec, horizon, events)
                          for name, spec in self.book["scenarios"].items()}

    def evaluate(self, rows, *, electricity_kwh, peak_electric_kw, detail=False):
        """Annual kWh and coincident electric kW cover the same declared boundary."""
        bill = quantities(rows, self.rates)
        load = (number(electricity_kwh, "annual kWh", minimum=0),
                number(peak_electric_kw, "annual electric peak kW", minimum=0))
        return {name: (case.cash if detail else case.present)(bill, *load)
                for name, case in self.scenarios.items()}
