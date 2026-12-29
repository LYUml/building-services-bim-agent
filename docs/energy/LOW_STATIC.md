# Low static pressure study for a dwelling

**Coordination review only.** This independent case addresses an impossible
indoor unit height in the [original survey study](ROOMAIR_DELIVERY.md#installation-review).
It preserves the earlier FDXM files, seven installation holds and replay.
The name of the product does not establish its suitability for this building.

## Reproduce a comparison

Use the [same normalized dwelling survey and weather](ROOMAIR_OPTIMIZATION.md)
in a new project folder. Retain attribution to the Swiss Dwellings data
provider. Do not change the saved FDXM options or copy an old plan.
Install the RoomAir dependencies and select an intact EnergyPlus 25.2
Windows installation on the host. Copy
[roomair-low-static.json](../../examples/optimization/roomair-low-static.json)
to the selected project. Each of the seven named rooms can use 22.8 or
23 °C heating. Cooling stays at 24.5 °C. Changing to another dwelling
requires re-binding the groups to its room keys or omitting the groups
for a common control.

With `BSA_PROJECT_ROOT` set to that project and a fresh output directory,
the following Python uses the same evaluator as the optimizer. Supply
the engine through the host environment.

```python
import os
from pathlib import Path
from bsa.readback.codec import load_json
from bsa.roomair.optimization import build

root = Path(os.environ["BSA_PROJECT_ROOT"])
config = load_json(root / "roomair-low-static.json")
evaluator = build(config, model=root / "building.json", epw=root / "Zurich.epw",
                  energyplus=Path(os.environ["ENERGYPLUS_EXE"]))
settings = evaluator.baseline
for zone in ("Z001", "Z002", "Z004", "Z005", "Z007"):
    settings["heating." + zone] = "warm"
candidate = root / "slim-control"
saved = evaluator.evaluate(settings, candidate)
assert evaluator.verify(settings, candidate) == saved
print(saved["metrics"], saved["failures"], saved["details"]["sensitivity_review"])
```

Use [readback dwelling](ROOMAIR_DELIVERY.md) with the **same** configuration,
model, weather, engine and candidate directory. Review `plan.json` for
placement and thermal capacity, `zones.csv` for the occupied-hour result
and `installation.json` for the remeasured case. A zero count of
simulation failures leaves all field checks open.

### Read the plotted evidence

Add `--book` to both the issue and the verification command. In the
installation schedule M-002, select a section number to see the air axis
and base. Select the M-A reference to see the plan at 1:10. An access plan
shows the control panel on the left looking from return to supply. The
side table also checks the mirrored arrangement. The two alternative
clearances are recorded in `book/rooms.csv`. The DXF has separate
dimensions for both measured duct lengths and the three opening sizes.
Use the access-page number in the CSV to locate each plan without
relying on the PDF viewer's navigation support.

```text
bsa readback dwelling slim-control --config roomair-low-static.json --model building.json --epw Zurich.epw --energyplus ABSOLUTE_PATH_TO_ENERGYPLUS_EXE --to ifc sketchup blender --draw-from sketchup --book --date YYYY-MM-DD --out slim-drawings
```

Use an actual issue date, select installed adapters and give the CLI
the same engine as the evaluator. For replay change `--out` to
`--verify`. The MCP equivalents are `bsa_issue_dwelling_model` and
`bsa_verify_dwelling_model`, both with `book=true` on an energy-enabled
host. Keep the engine path in host configuration.

## Evidence and limits

| Evidence | Used in this case |
| --- | --- |
| [Samsung UK Slim Ducted p. 2](https://samsung-climatesolutions.com/content/dam/dtnl-aem-samsung-seace/gb/en-gb/pi-sheets/cac/CAC%20-%20Slim%20Ducted%20%28DPM%29.pdf#page=2) | AC026BNLDKG/EU paired with AC026RXADKG/EU. UK total 2,400 W, sensible 1,900 W and nominal heat 3,300 W. High flow 133 L/s. Standard external static pressure 25 Pa. |
| [Samsung installation manual DB68-08131A-03 pp. 6–7](https://wellair.dk/wp-content/uploads/2024/04/cac-slim-duct-installationsmanual.pdf#page=7) and [p. 10](https://wellair.dk/wp-content/uploads/2024/04/cac-slim-duct-installationsmanual.pdf#page=10) | Ceiling installation, access and guard conditions. Use a 900 × 440 × 199 mm body in width, depth and height order. The installation manual is hosted by a distributor. |
| [Samsung Europe technical data book 4.1, PDF p. 108](https://www.climamarket.bg/wp-content/uploads/TDB-Single-for-Europe-R32-HP-ver.4.1_240221.pdf#page=108), [p. 112](https://www.climamarket.bg/wp-content/uploads/TDB-Single-for-Europe-R32-HP-ver.4.1_240221.pdf#page=112) and [p. 118](https://www.climamarket.bg/wp-content/uploads/TDB-Single-for-Europe-R32-HP-ver.4.1_240221.pdf#page=118) | Paired performance samples, flange comparison and available static pressure bands from the distributor copy. |
| [Titus TMRA F69 p. 1](https://www.titus-hvac.com/file/827/TMRAperf_diffusers_2017.pdf#page=1) and [submittal](https://www.titus-hvac.com/file/264/TMRA-SUB.pdf#page=1) | Project 254 mm round duct, isothermal horizontal throw, pressure, face and opening. |

[Source records and hashes](../../src/bsa/roomair/products/samsung_data.py)
bind this case to the named pair, duties and selected terminal data.
The UK cooling condition is 23/16 °C indoor dry/wet bulb and 30 °C
outdoors. Keep the 2.6 kW nominal rating separate. The heating rating
uses 20 °C inside and 7/6 °C outside. For a second check, four cooling
samples at 22/16 and 25/18 °C indoors and 21 and 35 °C outdoors, and
four heating samples at 22 and 24 °C inside and −15 and −5 °C outside,
are compared individually against the room demands including margin.
No curve fit, assumed design wet bulb or extrapolation enters those
comparisons. The model still uses generic PTHP curves and assumed COPs
of 3.0 and 2.75. Actual part-load, defrost, latent and seasonal
performance remain unverified.

## Installation logic

- Check the underside against 2,200 mm. From 2,200 through 2,500 mm
  apply the 300 mm duct condition conservatively to **each** clear
  straight leg. Count no plenum, transition or casing towards this length.
- Assume a centred casing and at least 20 mm above and below it.
  For a 440 mm assumed plasterboard void, project inspection openings
  A (1,000 × 440 mm) and B (500 × 440 mm). Screen both mirror arrangements
  against room boundaries, building solids and other MEP allocations. These
  are alternative hands. Confirm the actual hand, access to the control board,
  ceiling construction, filter extraction and clear approach on site.
- Allow only 230 mm longitudinally per transition inside the coordination
  box. The project 254 mm round port belongs to the allocation. The two
  manufacturer drawings show 742 and 745 mm at the rectangular discharge
  flange. Obtain an agreed fabrication detail before sizing the adapters.
- Keep the brief loss coefficient, return allowance and friction factor.
  Use the available pressure bands only to locate the calculation.
  Recalculate at assumed additional losses of 2, 5 and 10 Pa.
  Check the tap, filters and fittings with the supplier. The low setting
  of 92 L/s falls below the 218 cfm lower end of the selected TMRA table.
  Keep the low-speed throw open and check heating separately.
- Confirm room height, structure, suspension, humidity protection, condensate,
  power, outdoor siting, line length, total installed R32 charge, minimum
  room area and applicable local requirements. No site release is implied.

## Matched control result

EnergyPlus 25.2 on the same seven rooms and the Zurich comparison weather
gave the following independently replayed values. The occupied sample
covers 22,995 awake room-hours. Counts outside the comfort limits include
unavailable hours.

| Measure | FDXM case | AC026 study |
| --- | ---: | ---: |
| Facility electricity, kWh | 13,546.59 | 13,535.31 |
| HVAC electricity included above, kWh | 7,626.04 | 7,614.76 |
| Peak hourly electric demand, kW | 5.087 | 5.102 |
| Outside comfort, room-hours | 2,126 | 2,158 |
| Maximum unmet time in a room, h | 20 | 20 |
| Installed cooling at selected duty, thermal kW | 16.45 | 16.80 |

The 11.28 kWh difference is small and the comfort penalty is 32 room-hours.
The comparison does not establish a manufacturer efficiency advantage.
At the high setting the new path requires about 20.63 Pa. The 4.37 Pa
remaining at the standard target is exhausted by 5 Pa of additional
loss. The maximum specified pressure is a separate limit. Field
performance requires supplier duty data and commissioning.

The independent nine-target issue had 180 files including 12 floor sheets.
IFC, SKP, Blender, 3DM, DXF and the exchange document agreed on seven
review decisions, with no height holds. The other three targets carry
spaces only. The centred underside is 2,280.5 mm at the model axis.
Both clear runs measured 310 mm to drawing precision. Z007 has the
smallest distance from a proposed access opening to the room boundary
across the two orientations, about 70 mm. Confirm dimensions before
cutting any ceiling.

The optional book replayed 231 files. Its 28 sheets include two schedules,
12 floor sheets, seven 1:20 or 1:25 sections, and seven 1:10 inspection
plans. An independent read checked 105 PDF destinations and 77 dimension
measurements, graphics and printed labels on the sections and access
plans. The measurement model uses the standalone SketchUp C API. No
interactive host step, native DWG or construction approval was involved.
