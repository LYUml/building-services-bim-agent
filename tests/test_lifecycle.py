"""Independent checks of discounted engineering quantities and economic decisions."""

from copy import deepcopy
from math import fsum
from random import Random
from unittest import TestCase

from bsa.lifecycle import PriceBook
from bsa.lifecycle.choice import regret, tariff_intervals, tariff_line


def prices():
    fan = dict(unit="item", source="test only", installed=100, annual_maintenance=4,
               life_years=4, replacement=80, removal=7, residual_fraction=0.8)
    base = dict(source="constant real rates", real_discount_rate=0.05, real_energy_growth=0.1,
                electricity_per_kwh=0.2, peak_per_kw_year=5, item_factors={})
    return dict(schema="bsa.lifecycle/1", basis_date="2025-01-01", currency="XTS",
                source="Illustrative arithmetic only", period_years=10,
                end_condition="continued_use", reference="central",
                rates=dict(fan=fan, run=dict(fan, unit="m", installed=10, life_years=25)),
                scenarios=dict(central=base, doubled=dict(base, item_factors={"fan": 2.0})))


FAN = dict(asset="U1", rate="fan", unit="item", quantity=2)


def cost(book, bill=None):
    rows = [FAN] if bill is None else bill
    return PriceBook(book).evaluate(rows, electricity_kwh=50, peak_electric_kw=1.2, detail=True)


class LifeCycleTests(TestCase):
    def test_replacements_residual_and_escalation(self):
        result = cost(prices())
        ref = result["central"]
        flows = ref["cash_flows"]
        self.assertEqual(len(flows), 11)
        self.assertEqual(flows[0]["cost"], 200)
        self.assertEqual(flows[1]["cost"], 8 + 10 + 6)
        self.assertEqual([e["year"] for e in flows if e["replacement"]], [4, 8])
        self.assertEqual(flows[4]["removal"], 14)
        self.assertEqual(flows[10]["residual_credit"], -64)
        d = 1.05
        annuity = (1 - d**-10) / 0.05
        # Difference of a geometric series, with the year-one price quoted directly.
        utilities = 16 * ((1.1 / d) ** 10 - 1) / 0.05
        asset = 200 + 8 * annuity + 174 * (d**-4 + d**-8) - 64 * d**-10
        self.assertAlmostEqual(ref["life_cycle_cost"], asset + utilities)
        self.assertAlmostEqual(ref["equivalent_annual_cost"], (asset + utilities) / annuity)
        self.assertAlmostEqual(result["doubled"]["life_cycle_cost"], 2 * asset + utilities)
        fixed, slope = tariff_line(ref, 50)
        self.assertAlmostEqual(fixed + 0.2 * slope, ref["life_cycle_cost"])
        self.assertAlmostEqual(fixed, asset + utilities * 6 / 16)

    def test_retirement_at_horizon_no_extra_purchase(self):
        b = prices()
        b["period_years"] = 8
        end = cost(b)["central"]["cash_flows"][-1]
        self.assertEqual((end["replacement"], end["removal"], end["residual_credit"]), (0, 14, 0))
        b.update(period_years=9, end_condition="remove")
        end = cost(b)["central"]["cash_flows"][-1]
        self.assertEqual((end["replacement"], end["removal"], end["residual_credit"]), (0, 14, 0))

    def test_zero_rate_partial_life_and_multiple_items(self):
        b = prices()
        b["scenarios"]["central"].update(real_discount_rate=0, real_energy_growth=0)
        rows = [FAN, dict(asset="D1", rate="run", unit="m", quantity=3.25),
                dict(asset="D2", rate="run", unit="m", quantity=4.75)]
        ref = cost(b, rows)["central"]
        self.assertEqual(ref["items"]["run"]["quantity"], 8)
        self.assertAlmostEqual(ref["present"]["residual_credit"], -64 - 80 * 0.8 * 15 / 25)
        self.assertAlmostEqual(ref["life_cycle_cost"], fsum(r["cost"] for r in ref["cash_flows"]))
        self.assertEqual(ref["present"]["installed"], 280)
        self.assertEqual(ref["present"]["electricity"], 100)
        self.assertEqual(ref["present"]["peak"], 60)

    def test_discount_equal_growth_and_signed_real_rates(self):
        for rate in (0.06, -0.015, 0):
            book = prices()
            book["scenarios"]["central"].update(real_discount_rate=rate, real_energy_growth=rate)
            self.assertAlmostEqual(cost(book)["central"]["present"]["electricity"], 100 / (1 + rate))

    def test_water_usage_and_real_prices_are_independent_of_electricity(self):
        b = prices()
        b["scenarios"]["central"].update(water_per_m3=2, real_water_growth=0.03)
        with self.assertRaisesRegex(ValueError, "all scenarios"):
            PriceBook(b)
        b["scenarios"]["doubled"].update(water_per_m3=4, real_water_growth=-0.02)
        p = PriceBook(b)
        use = dict(electricity_kwh=50, peak_electric_kw=1.2, detail=True)
        baseline = cost(prices())
        result = p.evaluate([FAN], **use, water_m3=30)
        for k, case in b["scenarios"].items():
            charge = 30 * case["water_per_m3"]
            growth = 1 + case["real_water_growth"]
            expected = sum(charge * growth ** (year - 1) / 1.05 ** year for year in range(1, 11))
            self.assertAlmostEqual(result[k]["present"]["water"], expected)
            self.assertAlmostEqual(result[k]["life_cycle_cost"] - baseline[k]["life_cycle_cost"], expected)
            self.assertEqual(result[k]["cash_flows"][0]["water"], 0)
            self.assertEqual(result[k]["cash_flows"][1]["water"], charge)
        for invalid in (None, -1, True, float("nan")):
            with self.assertRaises(ValueError):
                p.evaluate([FAN], **use, water_m3=invalid)
        with self.assertRaises(ValueError):
            PriceBook(prices()).evaluate([FAN], **use, water_m3=0)

    def test_no_implicit_zeroes(self):
        book = prices()
        for rows in ([], [FAN, FAN], [dict(FAN, unit="m")], [dict(FAN, quantity=0)],
                     [dict(FAN, quantity=0.2)], [dict(FAN, quantity=True)], [dict(FAN, rate="missing")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                cost(book, rows)
        for field, value in (("life_years", 1.2), ("residual_fraction", 1.01), ("removal", -1),
                             ("annual_maintenance", True), ("installed", float("nan")), ("source", " ")):
            b = deepcopy(book)
            b["rates"]["fan"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                PriceBook(b)
        for field, value in (("real_discount_rate", -1), ("real_energy_growth", 5),
                             ("peak_per_kw_year", -1), ("item_factors", {"missing": 2})):
            b = deepcopy(book)
            b["scenarios"]["central"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                PriceBook(b)
        for field, value in (("basis_date", "2025-02-29"), ("reference", "x"),
                             ("period_years", True), ("currency", "cents"), ("end_condition", None)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                PriceBook(dict(book, **{field: value}))

    def test_regret_balances_opposing_price_cases(self):
        results = regret(dict(a=dict(x=10, y=25), b=dict(x=22, y=10), c=dict(x=15, y=15)))
        self.assertEqual(results["minimax_ids"], ["c"])
        self.assertEqual(results["minimax_regret"], 5)
        with self.assertRaises(ValueError):
            regret(dict(a=dict(x=10), b=dict(y=10)))

    def test_tariff_switches_all_prices(self):
        lines = dict(a=(0, 30), b=(10, 20), c=(15, 20), d=(30, 10), e=(30, 10), f=(11, 19.9))
        answer = tariff_intervals(lines)
        self.assertEqual([x["ids"] for x in answer], [["a"], ["b"], ["d", "e"]])
        self.assertEqual([x["until_per_kwh"] for x in answer], [1, 2, None])
        rng = Random(299)
        for _ in range(10):
            lines = {str(i): (rng.randint(-1, 40), rng.randint(0, 30)) for i in range(80)}
            intervals = tariff_intervals(lines)
            for t in [0, *(rng.uniform(0, 50) for _ in range(80))]:
                row = next(x for x in reversed(intervals) if x["from_per_kwh"] <= t)
                self.assertAlmostEqual(row["fixed"] + row["discounted_kwh"] * t,
                                       min(a + t * b for a, b in lines.values()))
