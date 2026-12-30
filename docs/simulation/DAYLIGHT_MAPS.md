# Inspect a saved workplane

Inspect a clipped cell in the offline viewer, SketchUp, Blender or IFC.
Every path starts from the same measured room and the same
refined calculation. A map keeps the study's status, including **HOLD**.

![Annual direct exposure in a saved test room](../evidence/model-readback/daylight-map.png)

## Run a comparison

Follow [exchange setup](../bim/MODEL_EXCHANGE.md) and
[MOOSAS installation](../bim/MOOSAS.md). These commands run on the verified
Windows host. With `exchange` as the output, a saved JSON model requires
no SketchUp installation. The issued folder is portable. The browser needs
no network, Python, server or extension.

```sh
bsa moosas daylight-year examples/model-readback/glazed-office.json --compare examples/model-readback/glazed-office-shift.json --frame office-local --scenario examples/model-readback/moosas-glazing.json --settings examples/model-readback/daylight-year.json --map-to exchange --out runs/office-maps
bsa moosas daylight-year examples/model-readback/glazed-office.json --compare examples/model-readback/glazed-office-shift.json --frame office-local --scenario examples/model-readback/moosas-glazing.json --settings examples/model-readback/daylight-year.json --map-to exchange --verify runs/office-maps
```

To save editable models use `--map-to ifc blender sketchup` or a subset
on **both** commands and choose a fresh output. Each target includes the
portable data. Run `bsa readback formats` and look for `workplane`.
[SKP](../bim/MODEL_EXCHANGE.md#sketchup) needs the standalone API.
Blender needs the host executable. Use `--blender` for an explicit path.
IFC uses IfcOpenShell in the exchange profile. The same flag works for an
[overcast study with a drawing register](DAYLIGHT_REVIEW.md).

```sh
bsa moosas daylight examples/model-readback/glazed-office.json --compare examples/model-readback/glazed-office-shift.json --frame office-local --scenario examples/model-readback/moosas-glazing.json --settings examples/model-readback/daylight-review.json --sheet examples/model-readback/daylight-sheet.json --map-to sketchup --out runs/office-overcast-map
bsa moosas daylight examples/model-readback/glazed-office.json --compare examples/model-readback/glazed-office-shift.json --frame office-local --scenario examples/model-readback/moosas-glazing.json --settings examples/model-readback/daylight-review.json --sheet examples/model-readback/daylight-sheet.json --map-to sketchup --verify runs/office-overcast-map
```

Keep `--compare` only for paired models. Omit `--map-to` when replaying
older studies issued without maps. The four MCP tools accept the same
optional `map_targets` list. For instance, supply `["ifc","blender","sketchup"]` to
`bsa_review_moosas_daylight` and `bsa_verify_moosas_daylight`, or to
`bsa_run_moosas_annual_daylight` and `bsa_verify_moosas_annual_daylight`.
They use the current project root and the host's verified runtime.

## Read a value

1. Open `maps/index.html`. Switch between English and Chinese, choose a case
   and choose a metric. The north arrow follows positive Y. Short blue lines
   show net panes. The same scale applies to both cases.
2. Point to a cell or select a minimum or maximum. Click to pin it. Use
   arrow keys to move to another actual sensor and Escape to unpin. The
   difference is always alternative minus baseline, even on the baseline
   page. Percentages change in percentage points.
3. Check the workplane height above the floor, the sensor's X, Y and Z
   in project metres, its clipped area and its secondary reading. Only the
   inspected number is rounded. The area-weighted mean uses each cell's
   actual support, including cut edges and holes.
4. Use the CSV link for raw readings and JSON for full precision, cell
   polygons and the model and analysis hashes. The optional PDF link opens
   the linked drawing set. Print the selected view in A3 landscape for
   a review copy. Keep the drawing register for formal issue.
5. Move the whole study together. The viewer embeds the inspected values
   but its file links are relative. Run verification from the original
   inputs and the relocated folder before relying on a copy.

| Map | Recorded value | Display upper limit |
| --- | --- | --- |
| Daylight factor | 100 times the overcast illuminance in lx divided by the scenario's diffuse horizontal reference in lx | 15% |
| Daylight autonomy | Percentage of occupied hours at or above the configured total illuminance | 100% |
| Direct exposure | Occupied hours above the configured direct illuminance | Twice the duration criterion, capped at occupied hours. A zero criterion uses all occupied hours. |

Only colours saturate. The viewer reports how many cells exceed the scale.
The annual CSV also retains each point's original autonomy fraction,
continuous autonomy, useful illuminance fractions and classifications.
The percentage of area meeting a time target differs from the mean time
fraction. With `check_profile`, the maps use the higher sampling result
under `check/`. Both original calculations and their sensitivity checks
remain in the study. See [annual definitions and limits](DAYLIGHT_YEAR.md).

## Follow a value into the model

The selected point's SketchUp ID is a persistent group identifier **in the
linked file**. The group name includes the sensor, value and unit. The
`BSA.Analysis` attribute dictionary retains the numeric reading and its
basis. An adjacent receipt indexes sensor keys to group IDs.

```text
maps/
|-- index.html
|-- baseline/
|   |-- daylight-autonomy.json
|   |-- direct-hours.json
|   |-- ifc/                 IFC4 and receipt per metric
|   |-- blender/             BLEND and receipt per metric
|   `-- sketchup/
|       |-- daylight-autonomy.skp
|       |-- daylight-autonomy.json
|       |-- direct-hours.skp
|       `-- direct-hours.json
`-- alternative/              Same metrics for the changed window
```

The overcast path uses `daylight-factor` in place of the two annual
metrics. Each SKP contains the room shell on a hidden tag, the original
net panes and three separate visible tags for cells, key and projected
glass. Panes in the projection are markers. Keep the original source model
for all services, architectural context, assemblies and design edits.
The study records how many service elements and architectural parts were
omitted from the room view. Reopening the SKP as another study input reads
the room and actual glass only. It never treats analysis tiles as walls.

Verification checks the native polygons, front and back materials,
visibility, labels, key, window projections and orthographic camera. It
compares the original room, glazing and all sensor records. Each workplane
must cover the room once and the saved vertices must agree within
0.0000001 m. The native model, receipt, portable data and offline page are
checked again after a fresh calculation. Editing a copy is fine. Keep the
issued files unchanged for verification.

### IFC and Blender

In IFC4 select an `IfcAnnotation` by sensor key or GlobalId. Inspect the
`BSA_Reading` properties and its assigned `BSA_WORKPLANE` group's
`BSA_Workplane` properties. The annotation belongs to its space.
Enable annotation surfaces if the viewer hides them. The check measures
the actual surface triangles and colours with IfcOpenShell. Where a cell
surrounds a void, simple patches keep the void open in the saved geometry.

In Blender select a mesh in `13 BSA Workplane` and open its custom
properties. The saved plan camera shows the projection and key. Each
vertex must match the expected single-precision coordinate. Reopening also
checks triangulation, material colour, visibility and metre units. A cell
that collapses on conversion fails the issue. For both formats the receipt
maps sensor keys to native IDs. Independent readers check the edges,
area and coverage of the workplane before the viewer is written.

When comparing different hosts, a pane on the same wall with a maximum
corner displacement of 0.000001 m or less is within the geometric
resolution. Nonzero differences in this range appear separately in
`comparison.window_resolution`. Calculations retain actual coordinates.
If an earlier comparison counted one of these differences as a move,
keep its original evidence and issue the current comparison in a new folder.

## What was exercised

The test office is a **synthetic** 48 m² room. It has two measured panes
totalling 3.84 m², a 0.78 m workplane and an assumed optical specification.
The comparison moves the east pane by 125 mm. Direct input from the
exchange model and a round trip through an overcast result SKP agreed
exactly on 48 coarse and 192 refined sensors for 8,760 hours, with separate
total and direct readings. Another run read an IFC baseline and a Blender
alternative, then used a Blender baseline and an SKP alternative for the
annual calculation. All 8,409,600 illuminance values matched the original
JSON study exactly. Only the east pane moved beyond the tolerance.
A second test measured 45.91 m² around an
internal hole with a trimmed corner. The tests also altered placement,
reading, rear material, visibility, label and camera on separate copies.

The example remains **HOLD**. Numerical sensitivity matters even when the
model transfer is exact. Assumed glazing optics, fixed window states and
a study occupancy schedule cannot establish compliance, glare, energy
savings or suitability for construction. Desktop extension loading and GUI
appearance are outside the standalone file check.
