# Use model materials in an annual study

[Open the six-sheet A3 example](../evidence/model-readback/thermal.pdf).
Start at G-T01. The three diagrams show the layer order. Select the elevation
number beside a window to find it in the surveyed wall. G-A01 gives the
monthly thermal loads and the separate MOOSAS input series.

An isolated room can take its **EnergyPlus** constructions from a verified
[gbXML 7.03 envelope](../bim/GBXML_ENVELOPE.md) or the resulting
[OpenStudio model](../bim/OPENSTUDIO.md). The study must explicitly request
`"energyplus_envelope": "model"` and `"glazing_source": "model"`.
The default [five-sheet case](../bim/MODEL_EXCHANGE.md#continue-from-the-saved-ifc)
keeps the template. An ordinary opening, a bare space or a thermal zone
name cannot supply material evidence.

## Run the example

Set up the [exchange profile](../bim/MODEL_EXCHANGE.md) and the
[MOOSAS and Ubuntu engines](MOOSAS_STUDY.md#optional-ubuntu-simulation)
first. This example uses the portable two-office model. Substitute
`office-pair.skp` on a host with the verified [SketchUp API](../bim/MODEL_EXCHANGE.md#sketchup).
Choose fresh output folders.

```powershell
$example = "examples/model-readback"
$room = "skp-room-74.75.72"
$frame = "office-local"
$case = "$example/office-pair-thermal.json"
$sheet = "$example/office-pair-sheet.json"

bsa convert "$example/office-pair.json" --frame $frame --rooms $room --to gbxml --target-options "$example/office-pair-envelope.json" --out runs/wall
bsa convert "$example/office-pair.json" --frame $frame --rooms $room --to gbxml --target-options "$example/office-pair-envelope.json" --verify runs/wall

$model = "runs/wall/gbxml/model.xml"
bsa moosas study $model --frame $frame --scenario $case --annual --out runs/loads
bsa moosas study $model --frame $frame --scenario $case --annual --verify runs/loads
bsa readback glazing $model --frame $frame --scenario $case --annual --study runs/loads --sheet $sheet --out runs/review
bsa readback glazing $model --frame $frame --scenario $case --annual --study runs/loads --sheet $sheet --verify runs/review
```

For the OSM path use `--openstudio` at setup. Insert the following after
conversion and before the study. Choose new study and drawing folders when
running both examples. Verification requires the source used for that run.

```powershell
bsa readback envelope $model --frame $frame --out runs/editable
bsa readback envelope $model --frame $frame --verify runs/editable
$model = "runs/editable/model.osm"
```

From Codex use `bsa_run_moosas_study` and `bsa_verify_moosas_study`, followed
by `bsa_create_glazing_set` and `bsa_verify_glazing_set`. Pass the same
`source`, `scenario`, `frame`, `annual=true` and optional weather to all four.
The drawing pair also needs the original `study` and the same `sheet`.

## Review the handoff

- Confirm the room UID, assumed grade, exposed faces and +Y north in the
  [model declaration](../../examples/model-readback/office-pair-envelope.json).
  The [study](../../examples/model-readback/office-pair-thermal.json)
  sets the operations, weather and monthly ground temperatures. Keep the
  open fraction at zero for a fixed window. For simple glazing, SHGC and
  visible transmittance must each be strictly between zero and one.
- Check `inputs.json` and the generated `annual.idf`. The annual copy assigns
  outside-to-inside layers for the wall, roof and slab. Each pane has a
  separate construction. Model labels stay in the records. The writer
  generates short solver names, reopens the file and checks every property
  and assignment. The original `upstream.idf` remains available.
- In `study.json`, open `energyplus` and check `envelope`, `geometry`,
  `warnings` and `maximum_schedule_gap_kwh`. Each SQL surface must resolve
  to its intended construction and layer records. The checks include layer
  order, thickness, conductivity, heat capacity, roughness and the outside
  and inside absorptances. The glass report must agree with its parent,
  construction, area and SQL U-factor to the precision of the table.
  Replay regenerates the results from disk and runs the solvers again.
- In the drawing folder, `thermal-assemblies.csv` lists net area and
  conductance. For opaque layers, R is the sum of thickness divided by
  conductivity and 1/R excludes surface films. `thermal-layers.csv` retains
  the material names, sources and order, including labels too long for the
  sheet. `thermal-windows.csv` joins the mark, host, elevation, azimuth and
  both sets of ratings. The declared glazing U-factor includes films.
  EnergyPlus builds an [equivalent simple layer](https://bigladdersoftware.com/epx/docs/26-1/engineering-reference/window-calculation-module.html).
  For example U = 2.400 W/(m² K), SHGC = 0.600 and VT = 0.744 gave 2.402,
  0.601 and 0.746 at the printed precision.

## What changed in the test room

The synthetic office has 48 m² of floor, 80.16 m² of net outdoor wall and
two 1.92 m² panes. Its SKP component is rotated. **W01** is the south pane
(`W-West_74_75`) and **W02** faces north. Project elevation +3 m is the
assumed local grade. The other office and any adjacent shade are excluded.

The table gives **annual ideal thermal energy in kWh** for the bundled
Beijing weather. Each change is relative to the first row. The reference
uses synthetic properties, including a generic 100 mm layer in each of
the wall and roof. These are transfer tests, without a product selection.

| Case | Heating | Cooling |
| --- | ---: | ---: |
| Reference | 2,831.03 | 1,548.33 |
| South SHGC 0.60 → 0.35 | 2,998.62 | 1,478.11 |
| North SHGC 0.60 → 0.35 | 2,851.94 | 1,507.72 |
| Wall layer 100 → 150 mm | 2,562.48 | 1,503.06 |
| Roof layer 100 → 150 mm | 2,607.39 | 1,504.26 |
| Slab insulation 50 → 80 mm | 2,900.58 | 1,711.55 |
| Reverse the two slab layers | 2,486.03 | 1,638.40 |
| South U 2.4 → 1.6 W/(m² K) | 2,798.74 | 1,554.82 |
| South VT 0.744 → 0.52 | 2,831.03 | 1,548.33 |
| Thicker wall and roof with south SHGC 0.35 | 2,502.95 | 1,381.89 |

Switching only the slab layer order preserves resistance and total heat
capacity, yet changes both loads. Keep the order when transferring thermal
mass. The ground boundary is fixed at 18 °C for this exercise. There is no
soil model or basis here for selecting a slab assembly.

The MOOSAS energy and daylight template remains independent. There is no
daylight dimming schedule in this study. A change to VT alone left the
thermal series unchanged. Check the actual optical assumptions before making
a daylight or lighting-energy claim. Do not sum MOOSAS inputs with the
ideal loads or infer HVAC power or capacity from these totals.

All ten gbXML studies and three OSM repeats passed read-only replay.
For the reference, south SHGC and combined cases the saved IDF and all
seven hourly series agreed exactly between the two sources. Every case
retained a wet-bulb convergence warning on 25 February at 17:30 local time.
Check the diagnostics before using the result. The drawings are a model
review with editable DXF sheets, subject to site and engineering checks.
See [sources and checks](../REUSE_SURVEY.md#thermal-envelope-transfer).
