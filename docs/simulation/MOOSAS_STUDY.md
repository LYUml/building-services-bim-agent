# One room from SketchUp, IFC or another model

Use this workflow for **an isolated ground-floor zone** with one level floor,
one level ceiling and all walls and the roof exposed. It checks the model
interface and runs three independent studies. It does not establish exposure
for a room inside a floor, extract installed HVAC, validate a climate selection
or size plant.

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

## Inputs and limits

- Use the measured room UID, frame, net footprint area and uniform height.
  The scenario must explicitly adopt +Y as north. Read the model independently
  before selecting the scope. A model with multiple rooms, a shaft, conflicting
  quantities or recognized native glazing requires additional preparation.
- Copy the [scenario](../../examples/model-readback/moosas-study.json) only
  for a controlled comparison. Cite the actual sources of assumptions in
  `basis` for any other study. Review unrecognized objects in the source model.
  The room adapters differ in what they can observe. A shell by itself carries
  no evidence of the number or type of openings.
- Each window is a separate **net glass** rectangle. Supply a distinct name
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
A study replay does not execute EnergyPlus.

## Module boundaries

```text
src/bsa/
├── _workflow/moosas_study.py       Select a saved source and issue a checked study
├── _bim/model_adapters/moosas_rdf/ Convert the closed shell with optional apertures
└── _simulation/moosas_case/
    ├── inputs.py, openings.py      Bind the separate assumptions to the measured zone
    ├── weather.py                  Inspect station, ground series and hourly calendar
    ├── job.py, products.py         Stage private inputs and compare regenerated files
    ├── engine.py                   Enter the verified embedded environment
    └── native/
        ├── geometry.py             Reopen and measure the native zone and glazing
        ├── thermal.py              Reconcile hourly input energy and envelope areas
        ├── daylight.py             Inspect the actual Radiance grid
        ├── airflow.py, contam.py   Run and check the written steady flow network
        └── idf.py, loads.py, schedules.py
                                    Bind geometry, gains and controls for EnergyPlus
```
