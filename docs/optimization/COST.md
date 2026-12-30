# Compare whole-life costs

Use [PriceBook](../../src/bsa/_optimization/lifecycle/cash.py) with the quantities
of **each** design and a common service boundary. This is a constant purchasing
power analysis. All prices, lives, loads, exclusions and future real rates need
a project basis. `XTS` marks a numerical test. A cheaper test bill is no
evidence of a cheaper tender.

## What a price book declares

In `bsa.lifecycle/1`, supply the scope and exclusions in `source`, a common
`currency` and `basis_date` (YYYY-MM-DD), the number of full service years
`period_years` and an `end_condition`. Each entry in `rates` includes its
own source, unit, installation and replacement costs including labour,
yearly routine maintenance, removal cost on retirement, service life in
whole years and the recoverable fraction of the unused investment.
A replacement excludes removal of its predecessor. Specify explicit zeroes
when a cost is bundled elsewhere.

```json
{
  "schema": "bsa.lifecycle/1",
  "source": "Arithmetic test, one unit and its electric service only. No tax or financing.",
  "currency": "XTS",
  "basis_date": "2025-01-01",
  "period_years": 10,
  "end_condition": "continued_use",
  "rates": {
    "fan": {
      "source": "Test values for the replacement and residual calculation.",
      "unit": "item",
      "installed": 100,
      "annual_maintenance": 4,
      "life_years": 4,
      "replacement": 80,
      "removal": 7,
      "residual_fraction": 0.8
    }
  },
  "reference": "base",
  "scenarios": {
    "base": {
      "source": "Test rates. Year one is quoted directly.",
      "real_discount_rate": 0.05,
      "real_energy_growth": 0.1,
      "electricity_per_kwh": 0.2,
      "peak_per_kw_year": 5,
      "item_factors": {}
    }
  }
}
```

When including metered water, set `water_per_m3` and `real_water_growth`
in every scenario and pass the annual volume as `water_m3` to
`PriceBook.evaluate`. The first charge falls at the end of year one.
Its real growth rate is independent of the electricity price. The volume
and tariffs must be present together. Account separately for the electric
input to any booster inside the study boundary.

The bill contains unique asset and rate pairs. A row with `asset` U1,
`rate` fan, `quantity` 1 and `unit` item prices the unit once. The same
asset may use several distinct rates for separately measured work. A positive
quantity, exact unit match and price are mandatory. A missing scope item
cannot be detected from the bill alone. Check the model take-off and omitted
work. Compare equivalent service and any common costs on the same basis.

## Cash flow convention

1. Installation occurs at time zero. Charge maintenance at each year end
   through the last year. For a four-year component in a ten-year study
   pay removal and replacement at times 4 and 8. An asset retiring at time
   10 incurs removal only.
2. Under `continued_use`, credit the remaining share of the last asset's
   purchase price multiplied by its recoverable fraction. The example
   gives a credit of 80 × 0.8 × 2/4 per item at year 10. Under `remove`,
   charge removal for the asset in service and omit that credit.
3. Repeat the design's annual electricity and coincident electric peak.
   Multiply the year-one flat energy and annual peak charges by
   `(1 + real_energy_growth) ** (year - 1)`. Only use an annual maximum
   tariff if the contract warrants it. Set its rate to zero when excluded.
   Monthly demand, time-of-use, price steps and replacement downtime
   require different operating records.
4. Divide each year's total by `(1 + real_discount_rate) ** year` and sum.
   The equivalent annual cost divides that result by the present value
   of one unit paid each year. `item_factors` scale named rate entries
   across their whole lives including maintenance and residual. Multiple
   scenarios use the same service period, bill and energy demand.

This timing follows the year-end convention and present value principles in
[NIST Handbook 135, 2025 edition, chapters 3 and 4](https://nvlpubs.nist.gov/nistpubs/hb/2025/NIST.HB.135e2025.pdf).
Section 8.6.6.1 illustrates a linear remaining-life allowance. The analysis
does not claim conformity with federal programme rules. It does not prescribe
a discount rate, tariff, service life, escalation series or recoverability.

## How price uncertainty affects decisions

[Cost decisions](../../src/bsa/_optimization/lifecycle/choice.py) compare the
same eligible designs under each scenario. Regret is the extra present cost
over the cheapest eligible design in that scenario. Minimizing the maximum
regret needs no probability weights. The energy-price table also finds the
lowest-cost designs over **all nonnegative flat year-one energy tariffs**.
It keeps the peak tariff and physical quantities fixed and reports intervals
between switches. Identical lines share an interval. Adjacent solutions
tie at a switch, and designs tied only at a single point can be absent.
A changed budget, equipment policy, service level or time schedule needs
a fresh eligibility review.

The [tests](../../tests/test_lifecycle.py) include a separate geometric-series
calculation, exact retirement at the horizon, early removal, replacement
credit, negative and zero real rates, invalid quantities, and comparison
of the price envelope to direct enumeration.
