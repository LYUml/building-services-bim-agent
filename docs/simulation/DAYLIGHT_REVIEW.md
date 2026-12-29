# Check whether changing a window changes daylight

A single overcast calculation can miss a large local change or even
reverse the apparent change in the mean. Reopen the model, check what
reached Radiance, repeat the native sensors with more rays, then compare
two clipped grids over the same measured floor. All readings refer to
horizontal illuminance in lux.

## Run and repeat

Use the [exchange setup](../bim/MODEL_EXCHANGE.md) and the
[optional standalone MOOSAS runtime](../bim/MOOSAS.md). The command
requires the verified Windows installation. It uses its own private
scene, without opening a SketchUp desktop session, loading plugins,
starting EnergyPlus or changing existing [studies](MOOSAS_STUDY.md).

```sh
bsa moosas daylight examples/model-readback/glazed-office.json --compare examples/model-readback/glazed-office-shift.json --frame office-local --scenario examples/model-readback/moosas-glazing.json --settings examples/model-readback/daylight-review.json --out runs/office-daylight
bsa moosas daylight examples/model-readback/glazed-office.json --compare examples/model-readback/glazed-office-shift.json --frame office-local --scenario examples/model-readback/moosas-glazing.json --settings examples/model-readback/daylight-review.json --verify runs/office-daylight
```

Omit `--compare` on both commands to check a single source.
In Codex, call `bsa_review_moosas_daylight` with the project-relative
`source`, `scenario`, `settings`, optional `compare`, `frame` and new
`out`. Call `bsa_verify_moosas_daylight` with the same inputs and
`run_dir` in place of `out`. A successful replay can still return
`status="hold"`. Use `--epw` or `epw` for a `project_epw` scenario.

Use the [room and window contract](../bim/MODEL_EXCHANGE.md#net-glass).
A pair requires measured glass in both files, the same room ID, normalized
footprint, floor, height, axes and window IDs. Both runs use the same
weather, optical template and sky. A single model may also use explicit
[scenario windows](../../examples/model-readback/moosas-study.json) if
it has no recorded glazing. The study supports one horizontal floor with
a single perimeter, vertical walls, net rectangular panes and no internal
obstructions. Inspect omitted services and original model limitations.

## What the audit measures

1. The common reader measures the room and the net pane locations.
   The MOOSAS adapter reopens the shell and the templated geometry.
   Every triangle of the actual optical scene is projected to its own
   wall or horizontal face. The clear polygons and the opaque remainder
   are checked for gaps, overlaps, height, location and area.
2. The material check recovers normal visible transmittance from the
   Radiance glass coefficient. The [Radiance reference](https://radsite.lbl.gov/radiance/refer/refman.pdf#page=9)
   describes the difference. The example's 0.70 comes from the office
   template. Actual glazing, frames, shading, dirt and surface finishes
   require project evidence.
3. The [overcast sky](https://radsite.lbl.gov/radiance/man_html/gensky.1.html)
   is checked against the study time, EPW location, reference level and
   zenith coefficient. A separate upward reading one metre above the
   roof checks unobstructed horizontal illuminance to 0.5% in this test.
   The target comes from the scenario. No hourly sky history is used.
4. Each native point is checked against its actual coordinates and three
   raw irradiance channels. Recalculation uses
   `179 * (0.265 R + 0.670 G + 0.065 B)`. The matched pass changes
   ray settings only. The native set has no assigned support areas.
5. Divide the plan bounding box into equal tiles at most the selected
   spacing, then split each into four. Clip to the actual room and
   sample inside every positive-area component, using a point on the
   surface if its centroid falls outside. The weights sum to the measured
   floor area. Both grids stay at the original workplane height.
   Each may contain up to 4,096 points.
6. Trace the coarse grid twice with different ray settings. Trace the
   finer grid in both point orders, then restore the original order
   for comparison. This checks sensitivity to sampling and discretization.
   The two passes do not establish a statistical confidence interval.

## Read the results

The [example settings](../../examples/model-readback/daylight-review.json)
choose a 0.50 m coarse spacing and illustrative 1% mean and 5% point
tolerances. A relative change uses the larger of both magnitudes and 1 lx
as the denominator. Change the basis and tolerances only with justification.
Report failures at the requested tolerances.

| Pass profile | Initial divisions / bounces | Checked divisions / bounces |
| --- | ---: | ---: |
| `screen` | 512 / 3 | 4,096 / 4 |
| `review` | 4,096 / 4 | 16,384 / 6 |
| `extended` | 16,384 / 6 | 32,768 / 8 |

Each checked trace runs in a fresh process with ambient interpolation
disabled. See [rtrace](https://radsite.lbl.gov/radiance/man_html/rtrace.1.html)
and the exact arguments in `traces.json`. The native arguments remain
in `native.json`. Choose only a fixed profile. Project documents cannot
supply executables, scene language or flags.

| Record | What to inspect |
| --- | --- |
| `daylight.json` | Inputs, source and engine identity, warnings, status and file hashes |
| `baseline/optics.json` | Sky, visible properties, face and opening coverage |
| `baseline/assessment.json` | Per-pass means, extrema, ratios, numerical changes and violations |
| `baseline/cells.csv` | Sensor IDs, coordinates, areas and clipped polygons in metres |
| `baseline/readings.csv` | One row per pass and sensor, including both point orders |
| `alternative/` | The same checks for the second source when supplied |
| `comparison.json` | Alternative minus baseline by pass, changed panes and reasons for a hold |
| `change.csv` | Paired fine-grid differences and observed local variation from reversing the order |

The paired result holds when either case exceeds tolerance, signs disagree,
a difference is zero, or the fine-grid mean difference falls inside the
sum of the observed ranges of area-weighted means for both cases.
The spread is a conservative screening rule for these runs. It cannot
bound untested errors. `consistent_in_tests` describes only the tested
direction. No output selects a design or approves a lighting installation.

## Reproduced example

In the [fixture](../../tests/fixtures/sketchup_glazing.py), the east pane
moves 125 mm toward +Y. Both net panes stay 1.60 m by 1.20 m. Under the
assumed 15,000 lx overcast sky, the workplane is 0.78 m above the floor.
At the `review` profile the observed means were as follows.

| Sample | Original lx | Moved lx | Change lx |
| --- | ---: | ---: | ---: |
| Native 12 | 270.47 | 289.82 | +19.35 |
| Same 12, checked rays | 294.20 | 293.53 | −0.67 |
| 192 area-weighted, checked rays | 340.59 | 339.58 | −1.01 |
| 768 area-weighted | 332.54 | 332.17 | −0.37 |
| Same 768, reversed | 332.61 | 332.48 | −0.14 |

The decision is **HOLD**. Two positions at x = 7.625 m had opposite local
changes of about −254 lx at y = 2.375 m and +267 lx at y = 3.875 m.
Check those coordinates against actual tasks and furniture. These synthetic
results establish neither an annual benefit nor a glare, comfort, power,
code or energy outcome. Keep the original [glazing sheets](../bim/GLAZING_SET.md)
as the geometry reference and their native point grid as the original run.
