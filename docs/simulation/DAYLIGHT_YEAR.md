# Compare fixed-state daylight over a weather year

The sample asks whether moving an east window by 125 mm helps an
8 m by 6 m office. The result is **HOLD**. A small change in the
fraction of floor receiving the target illuminance disappears at
higher sampling. Local changes remain important.

Add [interactive maps](DAYLIGHT_MAPS.md) to inspect each sensor's daylight
autonomy and hours of direct exposure in a browser or in a reopened SKP.

## Start with the saved model

Use the [exchange installation](../bim/MODEL_EXCHANGE.md) and the
[verified Windows MOOSAS host](../bim/MOOSAS.md). A SketchUp desktop
session, EnergyPlus and WSL are unnecessary for this calculation.
Start with the two portable models and the short [screening settings](../../examples/model-readback/daylight-year.json).

```sh
bsa moosas daylight-year examples/model-readback/glazed-office.json --compare examples/model-readback/glazed-office-shift.json --frame office-local --scenario examples/model-readback/moosas-glazing.json --settings examples/model-readback/daylight-year.json --out runs/office-year
bsa moosas daylight-year examples/model-readback/glazed-office.json --compare examples/model-readback/glazed-office-shift.json --frame office-local --scenario examples/model-readback/moosas-glazing.json --settings examples/model-readback/daylight-year.json --verify runs/office-year
```

Omit `--compare` on both calls for one model. To check sensitivity to
solver sampling, use [the review settings](../../examples/model-readback/daylight-year-review.json)
on both calls and choose a new output folder. This example calculates
two options, two grids and two sampling profiles before the independent
replay. Expect a longer run and larger output. Files under `check/` are
the second computation. The original values remain available beside it.

In Codex use `bsa_run_moosas_annual_daylight` and
`bsa_verify_moosas_annual_daylight`. Supply the same project-relative
`source`, `scenario`, `settings`, `frame`, optional `compare` and optional
`epw`. Use `out` to create a new folder and `run_dir` to check it.
Verification reopens the original files, regenerates every hour in a
private folder and compares the saved records and array bytes. It can
confirm a HOLD. It never grants design approval.

## What the inputs mean

- Reuse the [single-room scenario](MOOSAS_STUDY.md) for the frame,
  room ID, weather choice, net panes and optical template. Both models
  in a comparison must carry measured net glazing, matching pane IDs,
  the same shell and the same optical properties. Check the actual
  [glass extents](../bim/GLAZING_SET.md). A single model can instead use
  a declared glazing design. The output identifies the source.
- The room is isolated with north along +Y. Frames, furniture, neighbouring
  buildings and service obstructions are outside the optical model. Verify
  the three material scenes and the opaque and glazed triangles in
  `optics.json`. Template reflectances and visible transmittance are
  assumptions. Air opening fractions have no optical control function.
- The [single-sky run](DAYLIGHT_REVIEW.md) uses the scenario's sky and
  timestamp. This annual run uses EPW direct normal and diffuse horizontal
  radiation for all 8,760 hours. It does not run the thermal or pressure
  models. For an external file set `weather` to `project_epw` and supply
  `--epw`. The included regression example uses `bundled_beijing`.
- The weather must contain one contiguous non-leap year, with one record
  per hour. The supported minute fields are consistently 0, 30 or 60.
  Each interval is placed at its midpoint in local standard time. Coordinates
  and fractional time zones are preserved when writing WEA. The geographic
  longitude is east positive in the EPW and west positive in WEA.
- The reference calendar starts on Monday 1 January 2001. Each of
  `mon` through `sun` has 24 flags from midnight. A `1` includes that
  hour in the assessment. No daylight saving or holiday calendar is
  applied. The sample uses 08:00 to 18:00 every day, or 3,650 hours.
- Supply a workplane elevation above the measured floor. Clip world-aligned
  cells to the boundary, retain their distinct pieces and halve the cell
  spacing for the second grid. The limit is 1,024 tiles and 1,024 sensors
  per grid. Increase the initial spacing if necessary. The supported
  interval for `coarse_spacing_m` is 0.1 to 2.0 m.

## Interpret the outputs

Read `daylight-year.json` first. Each case has its own `assessment.json`,
converted `weather.wea`, observed model, native and reopened analysis RDF,
optical scenes and solar sources. The matrices use one row per sensor and
one column per hour. Use `numpy.load(path, allow_pickle=False)` on
`illuminance_total.npy` and `illuminance_direct.npy`. Both contain
little-endian float32 lux. Direct light is part of the total.

| File in each grid | How to use it |
| --- | --- |
| `points.csv` | Link the point, actual cell polygon, area and height to its annual result |
| `hourly.csv` | Review all local hours, including unoccupied hours, with the occupancy flag |
| `monthly.csv` | Compare occupied-hour averages. Weight by occupied hours to recover the annual average |
| `sensors.csv`, `time_axis.csv`, `metrics_points.csv`, `metrics_spaces.csv` | Check the original MOOSAS rows |
| `native.json` | Inspect portable tool identities, numerical options, arguments and warnings |
| `reconstruction.json` | Review matrix hashes, missing luminous sources, residuals and threshold events |

For each occupied hour at each point the example applies these explicit
study assumptions. Adapt the thresholds to evidence for the actual project.

| Field | Calculation in the example |
| --- | --- |
| `da` | Fraction of occupied hours at or above 300 lx |
| `cda` | Mean of total illuminance divided by 300 lx and capped at one |
| `udi_low`, `udi_useful`, `udi_high` | Fractions below 100 lx, from 100 through 2,000 lx and above 2,000 lx |
| `sda` | Floor-area fraction whose point DA reaches at least 50% |
| `ase` | Floor-area fraction with direct illuminance strictly above 1,000 lx for more than 250 occupied hours |

The lower-case field names follow the pinned runner. These are fixed-state
diagnostics. No shading-operation assessment, glare analysis, electric
lighting savings or statutory compliance is inferred. Reconcile task
locations and any shading or control assumptions separately.

## Precision and decision rules

| Profile | Sky subdivision | Rows including ground | Ambient divisions | Ambient bounces |
| --- | ---: | ---: | ---: | ---: |
| screen | 1 | 146 | 1,024 | 4 |
| review | 2 | 578 | 4,096 | 5 |
| extended | 2 | 578 | 16,384 | 7 |

The pinned worker uses [Radiance float sky matrices](https://radsite.lbl.gov/radiance/man_html/gendaymtx.1.html)
and a single process with `rfluxmtx -u-`. Independent reconstruction uses
paired neutral optical channels for full and direct-only transport.
It subtracts the coarse sun from the sky, adds the reflected sun once
and adds the exact direct contribution at each solar midpoint. The
double-precision calculation checks every value against the native
float32 arrays. The residual limits are 0.0002 lx plus 0.000005 times the
recomputed total and 0.00002 lx plus 0.0000005 times the recomputed direct
value. These tolerances check arithmetic agreement only.

- The record retains counts of hourly threshold disagreements, the first 16
  examples and all changed annual classifications. A changed annual class
  or a recognized unusually bright sky warning triggers HOLD. Check
  `weather_warnings` for the local hour, occupancy and radiation. Invalid
  weather, unexpected diagnostics or a failed reconstruction stop the run.
- The example's `max_grid_difference` of 0.02 is an absolute change of
  two percentage points in an area or time fraction. The test includes the
  DA, continuous DA and UDI averages as well as the spatial fractions.
- `comparison.json` and `change-refined.csv` use alternative minus baseline.
  A nonzero change must retain its direction across grids and exceed the
  observed difference between the two estimates on the finer grid.
  The estimates give no statistical confidence interval.
- Optional `check_profile` must be more resolved than `profile`. It
  repeats both grids with the same observations, optical scene, sun,
  direct arrays and occupancy. `precision.json` reports changes between
  profiles, including the area of cells that switch annual class even
  when totals cancel. `check/<case>/<grid>/precision.csv` uses the check
  value minus the primary value. The root status preserves all holds.

## Measured regression results

These runs used [synthetic SketchUp geometry](../../tests/fixtures/sketchup_glazing.py),
a 0.78 m workplane and assumed visible transmittance of 0.70 on two
1.60 m by 1.20 m panes. Only the east pane moves, by 125 mm along +Y.

| Sampling | Sensors | Original sDA | Moved sDA | Original ASE | Moved ASE |
| --- | ---: | ---: | ---: | ---: | ---: |
| screen | 48 | 95.83% | 97.92% | 22.92% | 20.83% |
| screen | 192 | 94.79% | 93.23% | 19.27% | 18.75% |
| review | 192 | 96.88% | 96.35% | 19.27% | 18.75% |
| review | 768 | 96.22% | 95.83% | 19.01% | 19.01% |
| extended | 192 | 97.40% | 97.40% | 19.27% | 18.75% |
| extended | 768 | 97.53% | 97.53% | 19.01% | 19.01% |

At 768 points, 10 original and 13 alternative cells changed DA class
between review and extended. The two affected areas were 0.625 m² and
0.8125 m² respectively. The measured difference in sDA between the designs
went from −0.39 percentage points to zero. This study gives no basis to
choose a window position.
