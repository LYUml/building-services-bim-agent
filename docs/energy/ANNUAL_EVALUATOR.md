# Annual multizone design choices

The [evaluator](../../src/bsa/_energy/annual_evaluator) accepts one declared
choice per variable. Each run produces an OpenStudio model, translated IDF, the
weather file, native diagnostics and SQL, geometry checks and hourly results.
The same evaluator can run alone or behind an optimizer. Selection and ranking
stay outside the simulator.

## Reproduce a candidate

Use the [annual energy setup](ANNUAL_ENERGY.md) and a matching 25.2.0 engine.
Set `BSA_TEST_ENERGYPLUS` to the absolute path to the host executable. From
the repository root, run this with the project Python environment.

```python
import os
from pathlib import Path
from bsa.annual_evaluator import build
from bsa.readback.codec import load_json

demo = Path("examples/optimization")
cfg = load_json(demo / "annual-config.json")
cfg["binding"] = load_json(demo / "annual-rooms.json")
e = build(
    cfg,
    epw=Path("examples/annual-energy/USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw.gz"),
    energyplus=Path(os.environ["BSA_TEST_ENERGYPLUS"]),
    model=demo / "annual-spaces.json",
)
choice = dict(e.baseline, lighting="efficient")
out = Path("runs/annual-efficient")
result = e.evaluate(choice, out)
assert e.verify(choice, out) == result
print(result["metrics"], result["failures"])
```

Each output needs a new directory. The same configuration accepts a converted
model in the same frame. For instance, the following command makes an IFC4
model, a standalone SketchUp model and a Blender scene on a provisioned host.

```powershell
bsa convert examples/optimization/annual-spaces.json --frame three-room-local --to ifc sketchup blender --out runs/annual-models
```

Set `model` to the selected target from `conversion.json`, for example
`Path("runs/annual-models/sketchup/model.skp")`. Check the target status first.
See [model exchange](../bim/MODEL_EXCHANGE.md) for host requirements.

## Geometry contracts

| Input | What establishes the thermal spaces |
| --- | --- |
| No model and no binding | The declared boxes and north axis in the project |
| IFC and [GUID map](../../examples/thermal-ifc/binding.json) | World-coordinate solids from every saved IfcSpace through the [IFC thermal binding](THERMAL_BINDING.md) |
| Saved model and [observation map](../../examples/optimization/annual-rooms.json) | A one-to-one map of all observed room UIDs to thermal IDs, with a named frame, explicit north axis and sources |

The observation map works only for complete, horizontal, axis-aligned rectangular
rooms of known uniform height. Missing data, area conflicts, holes, sloping or
rotated boundaries, overlap and partial shared faces halt the calculation.
Coordinate noise is rounded to nine decimal places in metres. If supplied,
declared boxes must agree within 1 µm and the north axis must match.
The map covers the rooms returned by the adapter. Inspect the retained reader
limitations for objects outside its scope. A Revit capture still needs measured
heights, valid boundaries and its original receipt. No raw RVT is opened.

The model supplies room geometry only. The project specifies opaque layers,
window geometry and properties, PTAC ratings, weekly gains, infiltration, intake
flow and weather. These are independent assumptions requiring review.

## Reading the result

- `electricity_kwh` comes from the hourly facility meter. Each hour reconciles the
  lights, plug loads, PTAC and separate outdoor-air fan. The PTAC includes its own
  fan. The coincident peak is the largest hourly average, in kW.
- `heating_thermal_kwh` and `cooling_thermal_kwh` describe delivered thermal
  energy. They remain separate from the electric balance.
- `occupied_discomfort_kh` sums hourly mean **air** temperature departures from a
  fixed band in every zone with a positive recorded occupant count. It counts
  zone degree-hours, with no weighting by population. It cannot establish PMV,
  humidity control, local comfort or regulatory compliance.
- `max_zone_unmet_h` is the largest heating or cooling setpoint unmet time for
  any one zone. Its threshold is independent of the occupied band. Each excess
  appears in `failures`. Invalid data, solver failures and failed accounting
  raise errors. No candidate carries engineering acceptance.

## Executed checks

The synthetic 102 m², three-room example uses the bundled Chicago TMY3 weather
and a 20–24 °C assessment band. All eight combinations completed. The four
rows below show why the lowest electric total alone cannot select a design.

| Lighting W/m² | Heating / cooling °C | Annual kWh electric | Peak kW | Occupied K·h |
| ---: | ---: | ---: | ---: | ---: |
| 12 | 20 / 24 | 12,569.215 | 7.67 | 0.0023 |
| 6 | 20 / 24 | 11,384.487 | 7.40 | 0.0021 |
| 12 | 18 / 26 | 11,245.106 | 7.29 | 13,676.33 |
| 6 | 18 / 26 | 10,025.061 | 7.02 | 13,767.85 |

No illuminance target is tested by these four rows. Reducing Office heat
capacity to 900 W separately produced 883.75 unmet hours against the 20 h
example limit. The failed candidate remained available for review.

Baseline runs from the same three rooms in exchange JSON, DXF, 3DM, SKP,
BLEND, IFC, gbXML, MOOSAS XML/GEO and MOOSAS Turtle produced identical metrics.
Each format was independently re-read and simulated again. This test exercises
the corresponding adapter profiles on one shared fixture.

The separate GUID-bound IFC produced the same baseline. Raising the intake
pressure from 150 to 275 Pa at 60% efficiency increased fan use from 34.6035 to
63.43975 kWh. The modelled facility increased by 21.282 kWh, including changed
PTAC demand. [EnergyPlus adds the intake fan heat to the air](https://github.com/NatLabRockies/EnergyPlus/blob/cf7368216c73c43181e057fa33b479c4e0c86df0/src/EnergyPlus/ZoneEquipmentManager.cc#L5887-L5926).
Supply the selected pressure to the simulation once.

## Separate intake commands by room

A scheduled `Intake` can replace the two common fields `fan_pressure_rise_pa`
and `fan_total_efficiency` with one `fans_by_zone` object. Supply exactly
one pressure and total efficiency pair for every thermal space ID. Keep the
common area-based flow rate and weekly fractions. For example, apply this
edit to the original `annual-config.json` before building the evaluator.

```python
v = cfg["project"]["building"]["operation"]["ventilation"]
del v["fan_pressure_rise_pa"], v["fan_total_efficiency"]
v["fans_by_zone"] = {
    "Office": {"fan_pressure_rise_pa": 120, "fan_total_efficiency": 0.6},
    "East": {"fan_pressure_rise_pa": 127, "fan_total_efficiency": 0.6},
    "Annex": {"fan_pressure_rise_pa": 135, "fan_total_efficiency": 0.72},
}
v["source"] += " Test commands for independent branch groups."
```

Use one command for all outlets served by a given fan. A shared fan is
represented by its allocated flow in each zone. The sum of these shares
is the full duty, with no extra upstream fan charge. This simple representation
assumes a common operating schedule and balanced flows.

The Chicago example assigns 24, 15 and 12 L/s at design conditions. With
2,714 equivalent hours the example gives 27.75065 kWh of fan electricity and
12,564.165 kWh on the facility meter, including that electricity. The
[regression](../../tests/test_thermal_fans.py) checks each saved OSM command,
8,760 SQL values per zone and a full native replay. Swapping two zone labels
keeps every hourly building total intact and fails the per-zone check.

## Independent replay

`verify` rebuilds from current sources in a fresh host job. It checks the saved
inventory, relative weather link, model geometry, IDF, OSM reference graph,
[process completion](ENERGY_COMPLETION.md), native time series and regenerated CSV.
The checks preserve the two raw completion flags even on the documented build
that leaves their defaults. The saved IDF is never executed. Replay assumes the
same deterministic solver, operating environment and source inputs. The manifest
checks integrity without authenticating the author.
