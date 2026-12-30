# One room from SketchUp, IFC or another model

Use this workflow for **an isolated ground-floor zone** with one level floor,
one level ceiling and all walls and the roof exposed. It checks the model
interface and runs three independent studies. It does not establish exposure
for a room inside a floor, extract installed HVAC, validate a climate selection
or size plant.

To test the effect of actual opaque layers and glazing properties on the
EnergyPlus run, see the [model envelope study](THERMAL_ENVELOPE.md).
The option requires a verified set of material declarations from the
selected room and keeps the separate MOOSAS calculations unchanged.

## Run the synthetic example

Use the [exchange setup and standalone runtime](../bim/MOOSAS.md). Select a
fresh output directory. The second command reads the original inputs again,
runs the engines in a separate folder and compares the saved products.

```sh
bsa moosas study examples/model-readback/model.json --scenario examples/model-readback/moosas-study.json --frame office-local --out runs/office-study
bsa moosas study examples/model-readback/model.json --scenario examples/model-readback/moosas-study.json --frame office-local --verify runs/office-study
```

To test the same case through SketchUp, first run the following export. Replace
the first input after `study` in both commands with
`runs/office-skp/sketchup/model.skp` and select another output directory.

```sh
bsa convert examples/model-readback/model.json --to sketchup --frame office-local --out runs/office-skp
```

In Codex, check `bsa_moosas_status`. Use `bsa_run_moosas_study` with project
paths for `source`, `scenario` and `out`, and the actual `frame`. Pass the same
inputs and `run_dir` to `bsa_verify_moosas_study`. A successful replay confirms
reproduction of the computations. Review the warnings in `study.json`.
Use the [separate daylight review](DAYLIGHT_REVIEW.md) to test grid and ray
sensitivity before comparing window positions or reporting a lighting gain.

## Measure the glass in the model

To keep geometry and operating assumptions separate, use the
[glazed office](../../examples/model-readback/glazed-office.json) and
[matching controls](../../examples/model-readback/moosas-glazing.json).
After the [native export](../bim/MODEL_EXCHANGE.md#net-glass), any of
the exported SKP, IFC and native Turtle files can replace the JSON source.
The same check supports Blender, 3DM and DXF with measured net glass.
For these add `blender rhino dxf` to the target list. Use a new
output folder for each source. Include `--annual` on both invocations if
the [Ubuntu solver](#optional-ubuntu-simulation) is provisioned.

```sh
bsa moosas study runs/glass/sketchup/model.skp --scenario examples/model-readback/moosas-glazing.json --frame office-local --out runs/measure
bsa moosas study runs/glass/sketchup/model.skp --scenario examples/model-readback/moosas-glazing.json --frame office-local --verify runs/measure
```

For an independent SKP, inspect the `A-ROOM` and `A-GLAZ` groups first.
Set the actual `space_uid` and verify floor area, height and north. Use
`bsa.moosas-study/2` and `"glazing_source": "model"`. Give each pane one
control with its exact `uid`, `open_area_fraction` and `pressure_pa`.
Use `W-` followed by a letter and up to 29 letters, digits or underscores.
The model supplies every rectangle. Missing or extra controls, unmeasured
openings and duplicate dimensions stop the run. The `/1` example is for
models without measured glass and requires explicit window dimensions.

Inspect `inputs.json` for the measured polygons and supporting wall indices.
The workflow orders the room ring and the surfaces of the annual solver copy
consistently across hosts. The original `upstream.idf` is retained. Replay
requires an identical `annual.idf` for studies using measured glass.

To put these results on [linked A3 drawings](../bim/GLAZING_SET.md), use
`bsa readback glazing` with the matching model, frame, `--study runs/measure`
and original `--scenario`. Pass the same `--annual` and `--epw` options as
the study. Issuing and verifying the set each rerun the analysis.

## Inputs and limits

- Use the measured room UID, frame, net footprint area and uniform height.
  The scenario must explicitly adopt +Y as north. Read the model independently
  before selecting the scope. A model with multiple rooms, a shaft, conflicting
  quantities or unidentified openings requires additional preparation.
- Copy the [scenario](../../examples/model-readback/moosas-study.json) only
  for a controlled comparison. Cite the actual sources of assumptions in
  `basis` for any other study. Review unrecognized objects in the source model.
  The room adapters differ in what they can observe. A shell by itself carries
  no evidence of the number or type of openings.
- Each window is a separate **net glass** rectangle. For scenario geometry supply a distinct name
  such as `W-East`, sill midpoint XYZ, width and height in metres. Absolute
  coordinates must match the selected frame. Keep each rectangle inside one
  measured wall without overlap or touching. The native IDF writer requires
  both dimensions above 0.2 m so its temporary inset polygon survives.
- The example explicitly selects the bundled `CN/GB55015-2021/3A/Office`
  template and Beijing Nanyuan weather. This combination is an interface test.
  Project weather requires `"weather": "project_epw"` and an explicit local
  `--epw PATH` on both invocations. Only complete non-leap, 8,760-hour files
  with monthly ground temperatures are supported. Check the station and SHA-256
  in `inputs.json`. Weather and schedule suitability require separate review.
- State each external static pressure in Pa, including the leakage boundary.
  Temperatures are isothermal. The area fraction is relative to the net glass
  rectangle. The test assumes a smaller opening of the same aspect ratio.
  Coefficients and leakage use the native defaults. Preserve `airflow.prj`
  for inspection and review the [pressure controls](../REUSE_SURVEY.md#moosas-study-controls).
- Supply overcast diffuse horizontal illuminance in lux and a local standard
  time. Inspect the actual sensor coordinates. This is a single sky case.
- The annual IDF needs twelve explicit ground-contact temperatures in degrees
  Celsius. The constant 18 °C is a synthetic example. A ground-contact
  boundary and undisturbed EPW soil readings represent different conditions.

## Project elevation and thermal ground

The only supported thermal scope here is an explicitly isolated room
with its floor on the ground. A room at a project elevation of +3 m
may use that scope only if +3 m is the assumed ground datum. A storey
above another room needs a different boundary model. Extracting a room
does not establish that exposure.

Keep all model vertices in the project frame. BSA passes the measured floor
elevation to the MOOSAS energy request. Its gbXML converter always inserts a
zero storey. On the private thermal copy, BSA removes that entry only when
it lies below the declared ground and the generated graph shows exactly the
unused datum with no faces, openings or spaces. Otherwise an unresolved datum
stops the study. The adapter keeps the original `geometry.ttl`.

The annual IDF uses relative geometry. Each zone Z origin cancels its project
floor elevation so the solver sees the ground at 0 m. Ceiling height comes
from the measured prism. Check `metrics.idf` for the raw template height,
corrected height, datum and offset. The annual copy reopens with matching
room vertices, outward normals, exposure conditions and windows. For
`--annual`, inspect `energyplus.geometry` for the solver's floor, roof,
centroid and ceiling heights. This matters because [outdoor conditions depend
on height above ground](https://bigladdersoftware.com/epx/docs/26-1/input-output-reference/group-location-climate-weather-file-access.html#siteheightvariation).

New studies use `bsa.moosas-results/2`. Verification can reproduce previous
zero-datum studies and their drawings, returning `legacy_geometry_warning`.
Use a fresh study directory to issue new performance sheets. An old template
may have declared a 4 m ceiling over a 3 m room even with correct area and
volume. A successful historical replay confirms reproducibility only.

## What to inspect

| Files | Evidence |
| --- | --- |
| `observation.json`, `inputs.json` | Source observation, measured room, omitted services, selected assumptions, aperture coordinates, weather and station |
| `geometry.ttl`, `analysis.ttl` | Project-tagged geometry with the scenario windows, then the templated one-zone native model |
| `hourly.csv`, `monthly.csv` | Zone temperature and four energy channels by hour, then monthly energies |
| `daylight.csv` | Radiance point positions and lux, without interpolating between points |
| `airflow.json`, `airflow.prj` | Applied network, opening dimensions and fixed pressures |
| `airflow.lfr`, `airflow.nfr` | CONTAM path mass flows, node temperature and pressure |
| `upstream.idf`, `annual.idf` | Original MOOSAS export and a separate EnergyPlus 26.1 annual case |
| `results.json`, `study.json` | Native results, balance checks, warnings, input and product hashes |
| `energyplus/` with `--annual` | Independent run, SQL, diagnostics, completion checks, hourly data, results and file hashes |

The native annual model uses the first EPW ground series and unshaded weather
projection. Heat and cooling input energies include the template COP. Preserve
lighting and equipment separately. The energy model uses its scheduled air
exchange. The fixed-pressure calculation and point illuminances do not control
that schedule. Report steady airflow at the recorded reference density.

The separate annual IDF restores the requested glass coordinates, reads the
site from the EPW and omits the unrelated design days and sizing requests of
the original template. It translates the actual 8,760 values for lighting,
equipment, sensible occupant gains, bulk outdoor air and thermostat control
to embedded schedules on the exporter’s non-leap calendar. The model uses
ideal loads. Total and sensible thermal outputs are distinct from the
COP-adjusted native inputs. The two engines also differ in construction,
ground treatment, solar gains and moisture. Check their results separately.

## Optional Ubuntu simulation

Use an existing x86-64 Ubuntu 24.04 WSL distribution named `Ubuntu-24.04`.
The Windows MOOSAS worker and the separate Linux engine share the host work
area. Use a local drive mounted at its standard `/mnt/<letter>` path.
Install once from the host. This optional step leaves the existing Windows
25.2 installation in place.

```powershell
bsa moosas install-annual
bsa moosas annual-status
bsa moosas study runs/office-skp/sketchup/model.skp --scenario examples/model-readback/moosas-study.json --frame office-local --annual --out runs/office-annual
bsa moosas study runs/office-skp/sketchup/model.skp --scenario examples/model-readback/moosas-study.json --frame office-local --annual --verify runs/office-annual
```

For offline setup pass `--archive` and the full path to the official
[Ubuntu 24.04 x86-64 tarball](https://github.com/NatLabRockies/EnergyPlus/releases/tag/v26.1.0).
The installer checks the archive, extracts only the pinned libraries,
executable, schema, dictionary and licence files, and tests the engine
version. Status checks integrity without launching a process. The installer
does not change WSL settings. In Codex, check `bsa_moosas_status` for
`annual_engine.ready` and pass `annual=true` to **both** study tools.
The tools cannot install the engine or run a user-provided input deck.

With this option the worker generates a new annual deck in its private job.
The result under `study.json` → `energyplus` records the extra simulation.
The original `results.json` describes the MOOSAS export step alone. Use the
combined `study.json` for `metrics.idf.solver_executed` and the separate
`energyplus.completion_verified` field. Inspect `energyplus.warnings` even
when completion passes.
Without the option, both execution and replay end after the MOOSAS products.

Replay reconstructs the source model and checks the retained IDF before
running a newly generated one. The original SQL must regenerate its table
exactly. The independent simulation must agree at every hour within an
absolute 0.000001 °C or kWh or a relative 1e-8, whichever is larger.
Annual ideal loads use 0.0001 kWh absolute tolerance and the same relative
tolerance. This permits roundoff from native surface ordering. Lighting and
equipment are also reconciled with the original MOOSAS schedules.

In the synthetic example the engine read a 48 m² floor, 144 m³ of space and
80.16 m² of net walls. Two 1.92 m² windows faced 90° and 270°. Each of the
8,760 hourly records included room air temperature, both electric loads and
sensible and total heating and cooling. The engine reported one wet-bulb
iteration warning on 25 February, 17:30–17:45, and zero severe errors.
Review the [source and execution record](../REUSE_SURVEY.md#ubuntu-annual-cross-check)
before interpreting the results.

## Module boundaries

```text
src/bsa/
├── _workflow/moosas_study.py       Select a saved source and issue a checked study
├── _bim/readback/glazing.py        Measure net rectangles and check supporting walls
├── _bim/model_adapters/moosas_rdf/ Convert the closed shell with optional apertures
├── _platform/ubuntu_energyplus/    Verify and invoke the optional Linux executable
├── _energy/ubuntu_completion.py    Check process, logs and native SQL flags
├── _simulation/moosas_annual/      Reconcile geometry, schedules and repeated runs
└── _simulation/moosas_case/
    ├── inputs.py                   Bind the separate assumptions to the measured zone
    ├── weather.py                  Inspect station, ground series and hourly calendar
    ├── job.py, products.py         Stage private inputs and compare regenerated files
    ├── engine.py                   Enter the verified embedded environment
    └── native/
        ├── geometry.py             Reopen and measure the native zone and glazing
        ├── datum.py                Check the isolated ground-contact reference
        ├── envelope.py             Bind IDF height and check every outward vertex loop
        ├── thermal.py              Reconcile hourly input energy and envelope areas
        ├── daylight.py             Inspect the actual Radiance grid
        ├── airflow.py, contam.py   Run and check the written steady flow network
        └── idf.py, loads.py, schedules.py
                                    Bind geometry, gains and controls for EnergyPlus
```
