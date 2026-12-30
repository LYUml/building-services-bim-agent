# Supplying outdoor air to occupied rooms

Use `bsa.roomair.optimization.build` with a copy of
[the low static pressure study](../../examples/optimization/roomair-low-static.json).
The optional top-level `outdoor_air` field binds measured zone IDs to
explicit design assumptions. With the field absent the original loads,
input deck, CSV columns and metric set remain unchanged.

```json
{
  "outdoor_air": {
    "source": "Three-room example. Constant fan pressure rounded up to the next Pa, separate assumed background leakage.",
    "background_ach": 0.7,
    "zones": {
      "Z001": {"flow_l_s": 10, "pressure_pa": 120, "total_efficiency": 0.6},
      "Z002": {"flow_l_s": 10, "pressure_pa": 126, "total_efficiency": 0.6},
      "Z003": {"flow_l_s": 15, "pressure_pa": 126, "total_efficiency": 0.6}
    }
  }
}
```

Use the operating pressure of the **supplying fan** for every branch on that
fan. Its work is divided by delivered volume. A 25 L/s fan serving two
rooms at 126 Pa contributes the same electrical energy as 10 and 15 L/s at
126 Pa with the same total efficiency. Enter a fan pressure once per
delivered litre, without summing individual branch drops. Include a real
design reference in `source`. The [routing site](../bim/ROUTING_SITE.md)
defines room identities and requested flows. The network solver supplies
pressure and efficiency. A reachable path alone supplies neither.

## What changes

* Only named rooms receive a constant standard-density intake and the stated
  residual infiltration. Other rooms retain the original background rate.
  This is a separate outdoor stream from each room's existing recirculation.
  The evaluator rejects overlapping room-program or shared-air definitions.
* The equipment selection includes outdoor sensible, moisture and winter
  duty. Peak fan power is flow in m³/s times pressure in Pa divided by
  efficiency. It contributes to summer sensible heat. Winter sizing takes no
  credit for that heat. Annual EnergyPlus simulation uses the intake heat
  balance, weather and the selected controls. Design and annual densities
  have different bases.
* `zones.csv` adds the background rate, flow, pressure, efficiency, delivered
  volume and fan energy, with blank pressure and efficiency on unserved rooms.
  `result.json` exposes `metrics.ventilation_fan_kwh` as a **subset** of
  HVAC and facility electricity. Do not add this item when costing the total.
  `details.outdoor_air.all_zone_heating_electricity` separates primary,
  supplemental, defrost and crankcase electricity for all simulated zones.

## Reproduction checks

`evaluate` and `verify` use the same external model, weather and engine.
Verification rebuilds the candidate and reruns the year independently.
The reader checks every infiltration and ventilation object, including
pressure and efficiency separately. It matches native SQL object and zone
identities, schedules and nominal flows. For every one of 8,760 hours it
checks actual standard flow, background ACH, mechanical fan energy,
recirculation plus supply fans against the fan meter, and the four heating
terms against the heating meter. End uses reconcile to HVAC and facility
electricity. These tests reject, for example, a different fan at the same
input watts or one hour of missing defrost energy.

The following local reproduction used [Swiss Dwellings](https://zenodo.org/records/7788422)
building 14870, the existing normalized two-storey, seven-room scope, Zurich
weather and Windows EnergyPlus 25.2. The AC026 study used the minimum eligible
equipment rank, 24.5 °C cooling and 23 °C heating except 22.8 °C in Z003 and
Z006. Only Z001 to Z003 on storey 39204 receive the 35 L/s. The first row
retains the historical model. All five cases were run and independently
replayed.

| Fan pressures (Pa) | Background ACH in first three rooms | Facility kWh | Intake fan kWh | Discomfort room-h | Lowest alternate-speed fraction |
| --- | ---: | ---: | ---: | ---: | ---: |
| No mechanical intake | 0.70 | 13,535.31 | 0 | 2,158 | 0.8454 |
| 130 / 130 / 130 | 0.70 | 15,617.13 | 66.43 | 2,294 | 0.7686 |
| 120 / 126 / 126 | 0.70 | 15,615.07 | 63.51 | 2,293 | 0.7686 |
| 130 / 130 / 130 | 0.35 | 14,801.48 | 66.43 | 2,254 | 0.7976 |
| 130 / 130 / 130 | 0.00 | 14,005.21 | 66.43 | 2,183 | 0.8362 |

The 130 Pa, 0.70 ACH case included 6,787.81 kWh of heating coil electricity
and 1,011.31 kWh of defrost. Supplemental and crankcase electricity were
zero. Changing only the pressures saved 2.92 kWh in fan work and 2.06 kWh
at the facility meter. Z001 remains below 0.80 in the higher-speed
sensitivity check for both pressure choices and also at 0.35 ACH.

Background ACH is uncalibrated. The zero-leakage run is a sensitivity
bound. Do not optimize away infiltration to make a case pass. These studies
use the existing surrogate heat pump curves. No exhaust, heat recovery,
interzone pressure network, measured leakage or ventilation compliance is
implied. No room outside the measured thermal scope is included in the
reported facility total. Use `tests/test_roomair_intake.py` with
`BSA_TEST_ROOM_AIR_DATA` and `BSA_TEST_ENERGYPLUS` to repeat the native test.
