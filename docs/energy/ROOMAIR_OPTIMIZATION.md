# Annual choices for surveyed dwellings

The [room-air evaluator](../../src/bsa/roomair/optimization) compares source
polygons, room loads, local duct and terminal layouts, nominal catalogue pairs
and occupied comfort. The [example](../../examples/optimization/roomair-config.json)
retains the [project brief](../../benchmarks/roomair/brief.json), including the
equipment, diffuser and climate references. Its embedded brief is checked
against a canonical JSON SHA-256. A test checks equality to the repository brief.

## Scope and provenance

Tests used the normalized metric survey of building 14870, site 10257 from
[Swiss Dwellings v3](https://zenodo.org/records/7788422) by Matthias Standfest
et al., Archilyse AG, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The existing extraction changed field names and retained metric WKT polygons.
Heights may include defaults. See the [survey source and interpretation
limits](../../benchmarks/roomair/PROTOCOL.md). The building file and
[Zurich Affoltern weather](https://climate.onebuilding.org/WMO_Region_6_Europe/CHE_Switzerland/ZH_Zurich/CHE_ZH_Zurich.Affoltern.066640_TMYx.2009-2023.zip)
are local inputs. The climate is imposed for comparison.

Of the 246 source elements, 30 were area objects. The brief selected four
bedrooms, two living rooms and one dining room on two floors, with 15 recorded
openings. Combined source net area was 109.236739 m². The thermal polygons
measured 109.230298 m² after boundary preparation. EnergyPlus reported
109.230295 m². The evaluator retains all three areas. Its electricity covers
only these seven rooms, excluding wet rooms, other unserved spaces and external
systems. No installed HVAC equipment, measured consumption or as-built
performance is inferred from the survey.

For floor models, return and supply checks and A3 drawings after a trial,
see [Deliver one evaluated candidate](ROOMAIR_DELIVERY.md).

## Run and verify

Use the installed BSA environment and EnergyPlus 25.2.0 with ExpandObjects and
the matching IDD. Set `BSA_PROJECT_ROOT` to a selected project holding
`building.json` and `Zurich.epw`. Set `BSA_TEST_ENERGYPLUS` to the host executable.
From the BSA source root, run the following in Python.

```python
import os
from pathlib import Path
from bsa.readback.codec import load_json
from bsa.roomair.optimization import build

folder = Path(os.environ["BSA_PROJECT_ROOT"])
config = load_json("examples/optimization/roomair-config.json")
e = build(config, model=folder / "building.json", epw=folder / "Zurich.epw",
          energyplus=Path(os.environ["BSA_TEST_ENERGYPLUS"]))
out = folder / "baseline"
result = e.evaluate(e.baseline, out)
assert e.verify(e.baseline, out) == result
print(result["metrics"], result["failures"])
```

Select a new output folder for each trial. The data contract requires a complete
normalized survey with named site, building, provenance and metric east/north/up
coordinates. Arbitrary JSON, partial scopes and raw RVT files cannot establish
the served population. The executable and input locations come from the host.

## What changes between choices

1. Resolve the heating and cooling setpoints. Recalculate sensible, latent,
   total cooling and heating duties for each served room at these temperatures.
2. Select the smallest eligible catalogue pair or the next larger eligible pair.
   Each must cover all four duties with the project margin. Recalculate the
   equipment strip, clearances, pressure, throw and visible plan coverage.
3. Run a single annual EnergyPlus model. Check both thermostat series for
   every hour and zone, nominal coil capacities, fixed airflow, fan power,
   room areas, volumes and the monthly and annual electric balance.
4. Keep failed plan, capacity, unmet-time and primary comfort screens in
   `failures`. The example also excludes out-of-range coil ratings from
   selection. Other warnings and the higher air speed remain visible separately.
   A missing installation, invalid input or solver error stops the calculation
   without assigning a fictitious objective.

The thermal model uses the existing single-speed heat-pump template, generic
performance curves and the original COP assumptions. Each room has two short
duct connections. Their combined length excludes risers, refrigerant lines and
outdoor systems. Nominal cooling kW is thermal capacity. The peak kW metric is
the coincident hourly electrical average.

## Interpreting the comparison

| Trial | Electricity kWh | Nominal cooling kW | Awake room-hours outside or unavailable | Lowest primary pass fraction | Lowest higher-speed fraction | Selection screen |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Minimum, 22.8 / 24.5 °C | 13,431.34 | 16.45 | 2,232 | 83.20% | 78.45% | Pass, review Z001 sensitivity |
| Minimum, 22 / 24.5 °C | 12,867.98 | 16.45 | 3,924 | 74.55% | 51.14% | Three primary failures |
| Minimum, 23 / 24.5 °C | 13,584.33 | 16.45 | 2,140 | 83.74% | 84.47% | Pass |
| Next larger, 22.8 / 24.5 °C | 13,592.73 | 23.24 | 2,053 | 84.84% | 78.48% | Seven coil warnings |

These four separately executed and replayed trials are examples from the
12-choice space. The configuration also allows 25.5 °C cooling. The original
minimum equipment had a 133 L/s operating point. In the next catalogue size,
145 L/s divided by 4,000 W gives 0.00003625 m³/(s·W), below the
[EnergyPlus heating coil range](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-heating-and-cooling-coils.html#coilheatingdxsinglespeed).
The seven warnings concern simulation applicability. They cannot establish a
manufacturer defect. The original ratings are unchanged.

`awake_discomfort_h` counts the room-hours outside the project PMV/PPD band or
without a valid result. Each room contributed 3,285 awake hours. The primary
speed was 0.1 m/s and the sensitivity speed was 0.2 m/s. Each primary fraction
must reach 80% with no indeterminate comfort status. `max_zone_unmet_h` takes
the largest per-room sum of heating and cooling unmet time, with a 120 h
project limit. These screens do not establish sleeping comfort or code compliance.

## Optional heating groups

The default configuration keeps its single heating choice. To give one room
its own thermostat and keep the other rooms together, extend the in-memory
configuration before calling `build`. Use the zone keys in the current plan.

```python
config["heating_groups"] = {
    "priority": ["Z001"],
    "others": ["Z002", "Z003", "Z004", "Z005", "Z006", "Z007"],
}
e = build(config, model=folder / "building.json", epw=folder / "Zurich.epw",
          energyplus=Path(os.environ["BSA_TEST_ENERGYPLUS"]))
choice = {**e.baseline, "heating.priority": "warm"}
targeted = e.evaluate(choice, folder / "priority-room")
assert e.verify(choice, folder / "priority-room") == targeted
```

Each served zone belongs to exactly one group. The variables
`heating.priority` and `heating.others` reuse the original heating options and
baseline. Equipment and cooling can each be restricted to their baseline
option for a controls-only study. `source.json` records the zone-to-room map
and every setpoint. Only departures create an additional native thermostat.
Room duties and equipment selection use the same temperatures as the hourly
verification.

On the seven-room survey, the unchanged grouped baseline reproduced the
original IDF byte for byte. Raising only Z001 to 23 °C changed annual
electricity by +22.63 kWh and reduced primary outside-band room-hours by 36.
The lowest higher-speed fraction rose to 80.55%. Raising all rooms to 23 °C
required another 130.37 kWh relative to the targeted trial. Other room
setpoints were unchanged in the targeted trial. Small variations remained in
the simulated states, including one fewer passing primary hour in Z004.
Reducing only the other six rooms to 22 °C gave two primary comfort failures.

## Optional cooling groups

Use `cooling_groups` by itself or with `heating_groups`. Each partition
must cover every served zone exactly once. They may group the rooms
differently. A missing partition keeps the corresponding common variable.
Each zone needs a positive deadband for every choice.

For example, keep the heating groups above and allow a different cooling
setting in three rooms. Use the cooling option IDs in
[`roomair-config.json`](../../examples/optimization/roomair-config.json).

```python
config["cooling_groups"] = {
    "day": ["Z001", "Z003", "Z006"],
    "rest": ["Z002", "Z004", "Z005", "Z007"],
}
e = build(config, model=folder / "building.json", epw=folder / "Zurich.epw",
          energyplus=Path(os.environ["BSA_TEST_ENERGYPLUS"]))
selection = {**e.baseline, "cooling.day": "relaxed", "heating.priority": "warm"}
result = e.evaluate(selection, folder / "mixed-control")
assert e.verify(selection, folder / "mixed-control") == result
```

Each room that departs from either baseline gets one combined thermostat.
The grouped quantity in `source.json` retains its base value in `cool_c`
or `heat_c`. Read `cooling_c_by_zone` or `heating_c_by_zone` for the
effective setting, including unchanged rooms. The same settings determine
sensible design load, device selection, native controls, both room schedules
and [drawing books](ROOMAIR_DELIVERY.md). BSA checks each room's
hourly thermostat readings against the chosen values. A cooling
choice changes the sensible design term. The assumed latent load and
manufacturer ratings retain their separate bases.

A separate check used the seven-room [low static case](LOW_STATIC.md),
keeping the heating choices in the original annual comparison. With
all cooling groups at 24.5 °C, the new controls reproduced the design,
IDFs and room CSV byte for byte. Changing Z001, Z003 and Z006 alone to
25.5 °C reduced facility electricity from 13,535.31 to 13,373.54 kWh.
Outside-band or unavailable awake time increased from 2,158 to 2,997
room-hours. These are simulated trade-offs under the test assumptions.
Both 28-page drawing routes retained the same controls. A separate query
of the 122,640 hourly setpoint values agreed with the room tables.

## Restrict commands by thermostat group

After defining the heating and cooling partitions, you can give a
particular controller fewer choices. For example, keep the `rest` group
from the preceding example at its reference cooling setting while leaving
the two options for `day` available.

```python
config["group_options"] = {"cooling.rest": ["base"]}
e = build(config, model=folder / "building.json", epw=folder / "Zurich.epw",
          energyplus=Path(os.environ["BSA_TEST_ENERGYPLUS"]))
assert e.variables["cooling.rest"] == ["base"]
```

Use only explicit `heating.<group>` and `cooling.<group>` keys. Each
nonempty list must include the common baseline and contain distinct
option IDs from that mode's catalogue. Omitting a group preserves all
its choices. List order does not change the original catalogue order.
The option limits apply before optimization, sizing, annual evaluation
and replay, including single-candidate delivery. A new group definition
needs its own run. To filter commands on an existing study use
[`allowed_choices`](../optimization/STUDIES.md) during reselection.

See the [worked controller comparison](../../benchmarks/optimization/README.md#controller-resolution-and-hourly-speed)
for a seven-room example. Available commands and controller grouping
are design assumptions unless confirmed by the project.

## Reuse and replay

The evaluator calls the existing [room survey](../../src/bsa/roomair/survey.py),
[layout and duty calculations](../../src/bsa/roomair/design.py), rated capacity
checks and [annual reconciliation](../../src/bsa/roomair/annual.py). The existing
MIT-licensed [pythermalcomfort kernel](https://github.com/pythermalcomfort/pythermalcomfort/blob/d5aab373285c0c65ff3495378036986360354067/pythermalcomfort/models/_pmv_ppd_optimized.py)
and [revision ledger](../../src/bsa/roomair/upstream.json) remain in place.
EnergyPlus is a maintained external engine. This adapter adds no new vendored code.

Each trial retains the source identities, `plan.json`, `zones.csv`, `annual.json`,
`result.json`, and a `base` directory containing the generated templates, final
IDF, weather, SQL and completion diagnostics. `verify` checks the manifest,
rebuilds geometry, equipment and controls and reruns the simulation in a fresh
job. It independently reads the original SQL and compares the input decks,
native series, zone table and objectives. It never runs a saved input deck.
See [completion verification](ENERGY_COMPLETION.md) for the known release-specific
SQL flags. A replayed calculation does not approve a design or an installation.
