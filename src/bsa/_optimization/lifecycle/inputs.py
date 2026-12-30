"""Quantity take-off and scenario contracts. All rates are in one base currency."""

from datetime import date
import re

from bsa.design_inputs import identifier, keys, number, table


def _years(n, label):
    if type(n) is not int or not 1 <= n <= 200:
        raise ValueError(f"Use 1 to 200 whole years for {label}")


def _case(case, items):
    fields = {"source", "real_discount_rate", "real_energy_growth", "electricity_per_kwh",
              "peak_per_kw_year", "item_factors"}
    if isinstance(case, dict) and "water_per_m3" in case:
        fields.update(("water_per_m3", "real_water_growth"))
    keys(case, fields, "economic scenario")
    identifier(case["source"], "economic scenario basis")
    for name in fields.intersection(("real_discount_rate", "real_energy_growth", "real_water_growth")):
        rate = number(case[name], name)
        if not -0.5 <= rate <= 1:
            raise ValueError(f"Expected {name} in [-0.5, 1] as a fraction")
    for name in fields.intersection(("electricity_per_kwh", "peak_per_kw_year", "water_per_m3")):
        number(case[name], name, minimum=0)
    factors = case["item_factors"]
    if not isinstance(factors, dict) or factors.keys() - items.keys():
        raise ValueError("Unknown price multiplier key")
    for name, factor in factors.items():
        number(factor, f"{name} multiplier", positive=True)


def validate(book):
    keys(book, ("schema", "source", "basis_date", "currency", "period_years", "end_condition",
                "rates", "scenarios", "reference"), "life cycle cost assumptions")
    if book["schema"] != "bsa.lifecycle/1":
        raise ValueError("Expected bsa.lifecycle/1")
    identifier(book["source"], "cost scope and source")
    d = identifier(book["basis_date"], "price date")
    if date.fromisoformat(d).isoformat() != d:
        raise ValueError("Use YYYY-MM-DD as price basis")
    if not re.fullmatch("[A-Z]{3}", identifier(book["currency"], "currency")):
        raise ValueError("Use a three-letter currency or XTS for a test scenario")
    _years(book["period_years"], "study period")
    if book["end_condition"] not in ("continued_use", "remove"):
        raise ValueError("Specify continued_use or remove at the horizon")
    for name, rate in table(book["rates"], "unit rates").items():
        keys(rate, ("unit", "source", "installed", "annual_maintenance", "life_years",
                    "replacement", "removal", "residual_fraction"), name)
        identifier(rate["source"], "rate and service life basis")
        if rate["unit"] not in ("m", "m2", "item", "kW"):
            raise ValueError(f"Unsupported rate unit for {name}")
        _years(rate["life_years"], name)
        for field in ("installed", "annual_maintenance", "replacement", "removal", "residual_fraction"):
            number(rate[field], name + " " + field, minimum=0)
        if rate["residual_fraction"] > 1:
            raise ValueError(f"Residual fraction exceeds unity for {name}")
    cases = table(book["scenarios"], "economic scenarios")
    if identifier(book["reference"], "reference scenario") not in cases:
        raise ValueError("Missing reference scenario")
    for name, case in cases.items():
        if not re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,47}", name):
            raise ValueError(f"Invalid scenario name {name}")
        _case(case, book["rates"])
    if len({"water_per_m3" in case for case in cases.values()}) > 1:
        raise ValueError("Supply water tariffs for all scenarios or none")


def quantities(rows, rates):
    """Every cost line has a stable key and a link to a measured or scheduled asset."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected nonempty bill of quantities")
    seen, by_rate = set(), {}
    for row in rows:
        keys(row, ("asset", "rate", "quantity", "unit"), "quantity")
        code = identifier(row["rate"], "rate")
        key = identifier(row["asset"], "asset"), code
        if key in seen:
            raise ValueError(f"Repeated charge for {key}")
        seen.add(key)
        if code not in rates:
            raise ValueError(f"Unpriced asset {key}")
        if rates[code]["unit"] != row["unit"]:
            raise ValueError(f"Unit mismatch for {code}")
        value = number(row["quantity"], "quantity", positive=True)
        if row["unit"] == "item" and type(value) is not int:
            raise ValueError("Discrete equipment requires a whole item count")
        by_rate.setdefault(code, []).append(value)
    from math import fsum

    return {code: fsum(values) for code, values in sorted(by_rate.items())}
