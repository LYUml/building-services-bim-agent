# From a saved model to a net glazing set

Open [the five-sheet example](../evidence/model-readback/glazing.pdf)
or your own `drawings.pdf`. Select a pane mark to go to its elevation, then
select the small key plan to return. Check the model ID in the table before
using the dimensions. Each elevation looks **toward the room**. Left and
right follow the view, so the same positive shift along project Y produces
opposite changes to the left offset on east and west walls.

## Draw without a simulation

Use the [exchange setup](MODEL_EXCHANGE.md) and a supported
[net glass input](MODEL_EXCHANGE.md#net-glass). This example needs neither
SketchUp nor a solver.

```sh
bsa readback glazing examples/model-readback/glazed-office.json --frame office-local --sheet examples/model-readback/glazing-sheet.json --out runs/panes
bsa readback glazing examples/model-readback/glazed-office.json --frame office-local --sheet examples/model-readback/glazing-sheet.json --verify runs/panes
```

Replace the JSON with a measured SKP, IFC, BLEND, 3DM, DXF or MOOSAS
Turtle input to use its reader. Check the adapter requirements first.
For a SketchUp survey, keep each closed room and single-face pane in its
own [named group](MODEL_EXCHANGE.md#sketchup). Opening a file does not
confirm that all building objects have been classified. Inspect the
source evidence and the list of unmeasured rooms. A count of windows,
a nominal opening or a general-purpose mesh cannot supply a clear pane.

The optional [register](../../examples/model-readback/glazing-sheet.json)
provides a project name, level, drawing number prefix and declared north.
Without a basis the geometry-only set has no north arrow. No register can
approve the drawings. Use a new output folder each time. Verification
requires the original inputs and leaves the saved set untouched.

In Codex use `bsa_create_glazing_set` with `source`, `frame`, `out` and
optionally `sheet`. Verify with `bsa_verify_glazing_set` and `run_dir`
instead of `out`. File arguments are relative to the selected project.
A request to the host can select the project. A model cannot.

## Include a checked study

The [MOOSAS workflow](../simulation/MOOSAS_STUDY.md) uses one isolated,
ground-contact room. Use the same model, weather and scenario for every
command. The study supplies controls and assumptions. The room and pane
dimensions still come from the saved model.

```sh
bsa moosas study examples/model-readback/glazed-office.json --scenario examples/model-readback/moosas-glazing.json --frame office-local --out runs/pane-study
bsa readback glazing examples/model-readback/glazed-office.json --frame office-local --sheet examples/model-readback/glazing-sheet.json --study runs/pane-study --scenario examples/model-readback/moosas-glazing.json --out runs/pane-review
bsa readback glazing examples/model-readback/glazed-office.json --frame office-local --sheet examples/model-readback/glazing-sheet.json --study runs/pane-study --scenario examples/model-readback/moosas-glazing.json --verify runs/pane-review
```

For a separate [EnergyPlus run](../simulation/MOOSAS_STUDY.md#optional-ubuntu-simulation)
append `--annual` to **all three** commands and choose fresh study and
review directories. Use the same `--epw` whenever a project weather file
is specified. The equivalent Codex arguments are `study`, `scenario`,
`annual` and `epw`. Each drawing call replays the original computations.
A mismatched model, incomplete run, edited result or different north stops
the set. The study assumes +Y north. Do not apply a second rotation.

## What to review

| Sheet | Read it with | Checks and limits |
| --- | --- | --- |
| P   Room plan | `walls.csv` | View arrows and marked spans use all pane heights. Endpoints are in project metres. Overall dimensions follow X and Y. |
| E   Wall elevation | `glazing.csv` | Floor is locally zero. Left offset, clear width and right offset add to wall length. Sill, clear height and space above add to the room height. Head is measured above the same floor. |
| D   Daylight and airflow | `daylight.csv`, `airflow.csv` | Crosses locate actual Radiance sensors. Use the [daylight review](../simulation/DAYLIGHT_REVIEW.md) before comparing alternatives. The separate steady CONTAM test uses assumed pressure and opening fraction. The free area is from the written flow path. Zone totals include leakage. |
| A   Monthly energy | `monthly.csv`, `analysis.json` | MOOSAS uses explicit heating and cooling COPs. EnergyPlus ideal loads, where present, are thermal kWh. Never add them to electricity. The separate sky and pressure cases do not change the annual schedules. |
| T   Thermal envelope | `thermal-assemblies.csv`, `thermal-layers.csv`, `thermal-windows.csv` | Only for [model-based EnergyPlus constructions](../simulation/THERMAL_ENVELOPE.md). Read layer numbers from outdoors or ground to the room. Compare declared glazing with the equivalent solver values. Select an elevation number to locate that pane. |

The geometric set can cover several rooms. Its plans show the boundaries
of the rooms with measured glass. An omitted room has unknown glazing.
Look up tightly spaced panes and stacked panes in the elevation register.
A single projected span can represent multiple heights. Continuation sheets
include adjoining page references. Unprintable or very long IDs stay in the
full schedules. CSVs preserve numerical precision and escape formula-like
names. Use `schedule.json` for exact strings.

```text
review/
|-- drawings.pdf           Linked A3 pages and bookmarks
|-- sheet-NN.dxf           Editable model space and locked scale viewport
|-- sheet-NN.pdf           Single-page vector proof
|-- sheet-NN.json          Drawing primitives with source references
|-- observation.json       Original neutral model
|-- quality.json           Measured inventory and source evidence
|-- schedule.json          Wall directions, world corners and pane marks
|-- walls.csv
|-- glazing.csv
|-- analysis.json          Optional checked results, assumptions and warnings
|-- daylight.csv
|-- airflow.csv
|-- monthly.csv
`-- report.json            Hashes, omissions, geometry and print checks
```

Use the drawings for coordination. Confirm site levels, wall build-up,
rough openings, framing, thermal and optical properties, shading and
operation independently. A 2D elevation uses a local wall plane in mm.
For 3D exchange use the original model or the [model converter](MODEL_EXCHANGE.md).
Review the vector PDF and perform a native plot before release. There is no
DWG, fabrication, construction or code approval.

## How the checks are separated

- [Measurement](../../src/bsa/_bim/readback/glazing_schedule.py) assigns
  panes to wall stations and uses a stable boundary order. Raw geometry
  stays in the observation.
- [Study checks](../../src/bsa/_simulation/moosas_case/review.py) match
  pane corners, flow paths and workplane points. [Calendar checks](../../src/bsa/_simulation/moosas_case/periods.py)
  retotal the 8,760 hourly rows and check all twelve months. The two energy
  series have independent axes and separate column names.
- [Sheet templates](../../src/bsa/_cad/glazing_sheets/) handle plotting,
  links and continuation pages. [DXF inspection](../../src/bsa/_cad/glazing_sheets/audit.py)
  projects each saved closed glass outline back to the original wall. Check
  `sheet_set.dxf_net_glass_m2` and the per-pane `max_corner_error_m`.
- [Delivery](../../src/bsa/_workflow/glazing_review/) binds source files,
  checks editable dimensions and PDFs, and publishes a fresh set only after
  the checks pass. Generic air plans use the same span marks. The solver
  runs only when a study is requested.
