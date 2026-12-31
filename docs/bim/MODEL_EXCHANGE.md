# Model exchange and replay

Use the same model observations with an independent design schedule in every application.
Each conversion writes a new file, reads the saved result through the target adapter and
runs the same checks again. An adapter preserves a limited engineering view of a model.
Always keep the original files.

## File converter

For this source tree install the [exchange profile](../workflow/INSTALL.md#file-conversion-and-coordination-plans).
In Codex, the [model exchange task](../../.agents/skills/mep-ifc-authoring/references/model-exchange.md)
links input selection, scoped checks and drawing replay. For CLI commands,
activate the installed environment or use `.\.bsa\venv\Scripts\bsa.exe`.

```powershell
bsa readback formats
bsa convert examples/model-readback/model.json --to ifc dxf rhino gbxml moosas --frame office-local --brief examples/model-readback/duties.json --context examples/model-readback/floor-context.json --out runs/exports
bsa convert examples/model-readback/model.json --to ifc dxf rhino gbxml moosas --frame office-local --brief examples/model-readback/duties.json --context examples/model-readback/floor-context.json --verify runs/exports
```

Put all desired formats after `--to`. Add `blender` or `sketchup` for installed hosts.
Shared `.xml` inputs are distinguished by their root element and namespace.
The converter selects other sources by the longest registered file suffix or by
a single Revit receipt in a folder. Override it with `--from` when needed. The
selected reader validates content. Only use trusted files. Name the actual
project frame and retain the original model and any separate duty schedule.

```text
exports/
├── observation.json        One set of source fields for all writers
├── quality.json            Inventory and optional source air checks
├── floor-context.json      Bound architecture when supplied or captured
├── ifc/model.ifc           IFC4 exchange
├── dxf/model.dxf           3D CAD model
├── rhino/model.3dm         Rhino 8 model with native points, curves and extrusions
├── gbxml/model.gbxml       Room shells, areas and volumes
├── moosas/
│   ├── model.moosas.json   Room manifest
│   └── rooms/              Associated geometry and recognized pairs
└── conversion.json         Per-format outcomes and file hashes
```

Each output directory also has `reopened.json`, `reopened-quality.json` and
`comparison.json` after a successful read. The converter keeps independent
results if a target cannot run. A failed or changed target sets `complete` to
`false` and the CLI exits with code 2. Fix the problem and use a fresh directory.
Verify a complete set with the same original arguments. For room projections, inspect the omissions and geometry checks before analysis.
The inventory reports whether dependencies were found. Only a real read or
write can test a particular file and host.

The corresponding Codex tools are `bsa_model_formats`, `bsa_export_model_set`
and `bsa_verify_model_set`. The CLI and MCP obtain format choices from the same
registry. An input document cannot install a reader or select an executable.

## Select rooms before conversion

Use `--rooms` to keep one or more exact space UIDs and their measured
net glass. The same operation works with each reader, including saved
Revit inspections. For a new building, first use `bsa readback inspect`
with the matching adapter. Copy UIDs from `observation.json`. Two rooms can
share a name or a number. Room order in the output follows the source.

The [sample SKP](../../examples/model-readback/office-pair.skp) places two
copies of a component under a rotated parent. Both occurrences have the
same local faces. Their world positions and glass hosts differ. The matching
[exchange JSON](../../examples/model-readback/office-pair.json) works
without SketchUp. Use the following PowerShell commands to keep the first
office, convert it and check the saved models.

```powershell
$demo = 'examples/model-readback'
$source = "$demo/office-pair.json"
$room = 'skp-room-74.75.72'
bsa convert $source --frame office-local --rooms $room --to ifc exchange --out runs/one
bsa convert $source --frame office-local --rooms $room --to ifc exchange --verify runs/one
```

To use the original assembly on a [SketchUp host](#sketchup), set
`$source = "$demo/office-pair.skp"` and choose a fresh output directory.
Use the second UID `skp-room-74.76.72` to select the other copy, or pass both
after `--rooms`. The supplied study describes the **first** office only.

| Evidence | What to check |
| --- | --- |
| `observation.json`, `quality.json` | Full source, original quantities, air checks and any native conflicts |
| `floor-context.json` when present | Architecture tied to the source only |
| `rooms.json` | Measured selected boundaries, heights and panes in the original coordinate frame |
| `room-selection.json` | Retained hosts, missing measurements, excluded UIDs, element and port pairs, source and selection digests |
| `conversion.json` | Counts for the selection, original results under `room_selection.source`, per-format omissions and replay evidence |

This is a geometry extract. Service networks and architectural objects stay
with the source. The original duty check, including a failed check, remains
visible. A target's `complete` flag covers its declared conversion scope.
An omitted room does not turn a shared wall into an exterior wall.
Review unresolved quantities, doors, unmeasured windows, skylights,
adjacency and shade before analysis. An unknown room height stays unknown.

### Continue from the saved IFC

The first office measures 6 by 8 m, with a 3 m ceiling and 3.84 m² of
net glass. The parent rotates the original local east and west marks onto
north and south walls. The [test scenario](../../examples/model-readback/office-pair-study.json)
assumes an isolated ground-contact room at project Z = +3 m. It deliberately
excludes the other copy. Do not transfer those assumptions to an upper floor.

With the [MOOSAS runtime and optional Ubuntu engine](../simulation/MOOSAS_STUDY.md)
installed, continue from the IFC. Omit `--annual` throughout if using only
the MOOSAS engine. Use fresh directories for each configuration.

```powershell
$model = 'runs/one/ifc/model.ifc'
$case = "$demo/office-pair-study.json"
$sheet = "$demo/office-pair-sheet.json"
bsa moosas study $model --frame office-local --scenario $case --annual --out runs/one-study
bsa moosas study $model --frame office-local --scenario $case --annual --verify runs/one-study
bsa readback glazing $model --frame office-local --sheet $sheet --scenario $case --study runs/one-study --annual --out runs/one-sheets
bsa readback glazing $model --frame office-local --sheet $sheet --scenario $case --study runs/one-study --annual --verify runs/one-sheets
```

For [colour-coded workplanes](../simulation/DAYLIGHT_MAPS.md), add
`--map-to ifc blender sketchup` or a subset to both calls of
`bsa moosas daylight` or `bsa moosas daylight-year`. These files carry
one room and its glazing. Reuse the original building for coordination.

Check the linked plan, two elevations, daylight and airflow sheet, and
monthly energy sheet in `runs/one-sheets/drawings.pdf`. Review the warnings
in `analysis.json`. Use the measured glass retained by IFC, SketchUp, Blender,
3DM, DXF, MOOSAS RDF or exchange JSON. The optional gbXML envelope
also carries the selected panes. The default gbXML and MOOSAS XML/GEO files
omit glass and fail a study that requires measured windows.

In Codex, supply `rooms` as a list to `bsa_export_model_set` and
`bsa_verify_model_set`. Use the same source and UIDs for replay. Omitting
the list preserves the full-model conversion.

## Try the example

From the repository root with BSA installed, use fresh output directories.

```powershell
bsa readback inspect examples/model-readback/model.json --adapter exchange --frame office-local --brief examples/model-readback/duties.json --out runs/inspection
bsa readback convert examples/model-readback/model.json --adapter exchange --target exchange --frame office-local --brief examples/model-readback/duties.json --out runs/converted
bsa readback verify examples/model-readback/model.json runs/converted --adapter exchange --target exchange --frame office-local --brief examples/model-readback/duties.json
```

The [synthetic office](../../examples/model-readback/) has seven elements, twelve ports,
six joints and one space. The terminals are scheduled at 45 and 55 L/s. Swapping those
duties leaves the 100 L/s sum unchanged and fails both terminal checks. The values and
tolerances are fixtures, never project defaults. Omit `--brief` for inventory only.
Omit `--target` on verification of an inspection.

In Codex use `bsa_read_model`, `bsa_convert_model` and `bsa_verify_model_exchange`.
Place inputs under the host-selected project and use project-relative paths. Use the
same source, adapter, frame, target and schedule for verification. Applications,
runtimes and adapter code are configured by the host.

## Source and target choices

| Adapter | Input | Output | Evidence boundary |
| --- | --- | --- | --- |
| `exchange` | [Model JSON](../../contracts/model-readback-v1.json) | `model.json` | External observations. A JSON file alone provides no native reopen evidence. |
| `revit` | Folder from `bsa_capture_air_design` or `bsa_reopen_hvac` | Read only | Checks the retained model, linked file where applicable, receipt and observation hashes. This replays a previous inspection. |
| `ifc` | IFC2X3 or IFC4 | IFC4 `model.ifc` | Distribution elements, explicit port relationships, linear axes and supported space bodies. |
| `sketchup` | Tagged SKP or groups and component instances on `A-ROOM` | `model.skp` | Native groups, measured geometry and persistent connector IDs. Requires the signed Windows C API. |
| `blender` | Tagged metric BSA scene or named survey collections | `model.blend` | A self-contained scene with real spatial transforms and paired Blender object references. Requires Blender. |
| `rhino` | Tagged 3DM, or linear profiles and vertical extrusions on `A-ROOM` | `model.3dm` | Native points, curves and solid extrusions. Only the tagged profile identifies services and peers. |
| `openstudio` | [OpenStudio `.osm`](OPENSTUDIO.md) | `bsa readback envelope` builds an OSM from declared gbXML | Uses site coordinates and measured shells. Ordinary openings stay in native evidence. |
| `gbxml` | Room shells in `.gbxml` or `.xml` | `model.gbxml` (6.01) or `model.xml` (7.03) | Uniform-height shell export. [Optional envelope](GBXML_ENVELOPE.md) adds exact window hosts and separate properties for one isolated room. |
| `moosas_rdf` | Native MOOSAS Turtle | `model.ttl` | Closed room geometry and BSA identity. Uses the [optional Windows runtime](MOOSAS.md). |
| `moosas` | Paired XML and GEO, or `model.moosas.json` | Room bundle and XML/GEO pairs | Closed vertical spaces. The host retains the original network separately. |
| `dxf` | BSA DXF, or linear `A-ROOM` outlines | `model.dxf` | Editable model coordinates in CAD world space. Only the tagged profile carries MEP identities and connections. |

For all rows, keep any [architectural reference](#architectural-reference)
separate. Revit records can supply one during import. No writer here produces a
native RVT or an accepted DWG.

Use the folder containing exactly one `capture.json` or `reopen.json` with the retained
files. A bare RVT requires a separate Revit capture. The adapter reads either the air
design inspection in millimetres and L/s or the standalone services inventory in
metres and m³/h. Revit element and connector IDs are retained separately from marks.
An explicitly selected frame names the project coordinates already in use. No automatic
alignment, axis swap or georeferencing is performed.

### Net glass

Use the [glazed office](../../examples/model-readback/glazed-office.json) to
check the route from survey geometry to a [single-room analysis](../simulation/MOOSAS_STUDY.md#measure-the-glass-in-the-model).
Use the exchange installation, which includes Shapely. The native MOOSAS and
SketchUp adapters also require their respective Windows runtimes.

```sh
bsa convert examples/model-readback/glazed-office.json --to sketchup ifc moosas_rdf --frame office-local --out runs/glass
bsa convert examples/model-readback/glazed-office.json --to sketchup ifc moosas_rdf --frame office-local --verify runs/glass
```

Each `glazing` entry carries a unique ID, room ID, sill midpoint in project
XYZ and clear glass width and height in metres. On each native read, the
[shared geometry check](../../src/bsa/_bim/readback/glazing.py) measures the
actual corners. The vertical rectangle must fit strictly inside one wall
of a uniform-height room. Leave a clear margin at all edges and between
panes. Split a mullioned window into separate net faces. A gross opening,
a pane with a hole and a sloping roof light cannot supply this measurement.

| Saved input | Geometry used for the check |
| --- | --- |
| SketchUp | A separate group or instance per pane, with a single four-corner face. The reader applies all parent transforms and converts inches to metres. |
| IFC4 | An `IfcAnnotation` contains a planar patch and belongs to an `IfcSpace`. Both the local placement and spatial relationship are checked for BSA exports. External survey files can use `ObjectType=A-GLAZ`, a distinct name and a single `IfcCurveBoundedPlane` in an annotation geometric set. An ordinary `IfcWindow` alone supplies no net glass measurement. |
| Blender | One quad per pane. A tagged pane is a child of the room. In an independent survey use the `A-GLAZ` and `A-ROOM` collections. |
| Rhino | One named quad mesh per pane on `A-GLAZ`. BSA associates the room extrusion by UUID. |
| DXF | One four-corner `3DFACE` per pane on `A-GLAZ`. BSA links the room by the first ring's native handle. |
| MOOSAS Turtle | Identified `MoosasGlazing` polygons, measured areas and parent walls. Unidentified openings stay in the native count. |
| OpenStudio | Surveyed unframed subsurfaces named `A-GLAZ/<mark>` or tagged pane identities from the gbXML import. |
| gbXML 7.03 | Absolute net polygons in tagged unframed openings. The declaration file supplies glazing properties and material layers. |
| Exchange JSON | Explicit observations. Retain the native file as the geometric source. |

Check `net_glazing` for each target in `bsa readback formats` or
`bsa_model_formats`. Review the `glazing` count, `net_glass_m2` and reported
differences. A target with `omitted.glazing` has dropped those panes. Room-only
exports identify omitted observations in `omitted`. A `spaces_only` result
can include glass in MOOSAS Turtle and the optional gbXML profile. For the latter, check
`formats.gbxml.target_options.net_glazing`. A room boundary or architectural
`window_opening` reference alone cannot establish clear area, operability,
air leakage or solar and thermal properties.

Use [`bsa readback glazing`](GLAZING_SET.md) to turn the measured faces into
room plans, dimensioned wall elevations and full-precision CSVs. The saved
DXF outlines are transformed back to 3D for comparison. The general air
plan also marks the projected spans at all heights on `A-NET-GLASS`.
For superimposed panes inspect the elevation and register.

### IFC

The default HVAC setup includes IfcOpenShell 0.8.5. The `bim` extra supports
the basic IFC reader and writer. Faceted room recognition also needs the pinned
NumPy, Manifold and Shapely packages in the full setup.

```powershell
bsa readback convert examples/model-readback/model.json --adapter exchange --target ifc --frame office-local --brief examples/model-readback/duties.json --out runs/office-ifc
bsa readback verify examples/model-readback/model.json runs/office-ifc --adapter exchange --target ifc --frame office-local --brief examples/model-readback/duties.json
bsa readback convert runs/office-ifc/model.ifc --adapter ifc --target exchange --frame office-local --out runs/office-json
```

The writer creates explicit nested distribution ports, connections, placements
and distribution systems. IDs in `BSA_ModelExchange` preserve application identity.
The report maps them to IFC GlobalIds. New IFC IDs derive from the selected frame
and source identity. Standard port flow and nominal size measurements are checked
against explicit exchange fields where both are present. An IFC system name alone
cannot identify a supply duct. Unknown quantities remain absent.

The geometry includes centreline polylines, supported vertical space extrusions
with inner rings and straight circular or rectangular swept envelopes when both
end sections and their orientation support them. These envelopes have no implied
wall thickness. Flexible runs, equipment, accessories and fittings transfer their
known paths, positions and connectors. No part geometry is inferred from a mark.
An optional [coordination box](#equipment-and-terminal-allocations) can also
supply an explicit volume. An external room mesh must form one closed vertical
prism to recover its footprint.
Missing or ambiguous port ownership, contradictory references and unplaceable
room profiles require inspection before native conversion. Use JSON to retain
unresolved references. Pair counts treat two opposite declarations for the same
bidirectional or explicitly undefined pair as one connection. The source
inventory records the original relationships. Compare tolerances are 1e-8 in
each stored numeric unit. Model coordinates are already in the selected frame.

### Equipment and terminal allocations

A point-based equipment or terminal record can declare a `box`. Its parent
`origin_m` is the centre of the volume. `size_m` lists positive lengths in
its local X, Y and Z directions. `x_axis` is a horizontal unit vector in the
project frame. Local Z points up and local Y completes a right-handed frame.
Omit the field if the size or orientation is unknown. Earlier documents without
a box keep the same serialized observations. Update readers before using the
optional field.

```json
{
  "uid": "unit-a",
  "role": "equipment",
  "mark": "U01",
  "origin_m": [2.5, 1.25, 2.4],
  "ports": [],
  "box": {
    "kind": "split_indoor",
    "reference": "EXAMPLE",
    "size_m": [0.9, 1.3, 0.44],
    "x_axis": [0.8, 0.6, 0.0]
  }
}
```

The allowed kinds are `equipment`, `split_indoor` and `terminal`. A reference
is optional. These are declared spatial allowances. Manufacturer shape,
access, service clearance, insulation and connector fit require separate
checks. The example has no airflow path.

IFC stores a swept rectangle and explicit properties. A split indoor unit
uses `IfcUnitaryEquipment`. Rhino uses a capped extrusion, Blender a mesh,
SketchUp a closed group and DXF a closed elevated polyline with thickness
on `M-ENVELOPE`. Each reader checks the native geometry against the recorded
volume. The plan and enlarged views draw the outline at scale around the
location symbol. Space-only projections omit both the element and its box.

### Architectural parts

Use the optional `architecture` array for measured floor context that must
travel with the model. Each part has its own `uid`, a `source_uid` shared
by all pieces of a survey object, a `kind`, horizontal `loops_m` and a
positive extrusion `height_m`. Part IDs, element IDs and space IDs are
unique within one model. Do not duplicate the context with `--context` on
the same plan.

```json
{
  "uid": "W12-head",
  "source_uid": "W12",
  "kind": "wall",
  "loops_m": [[[1.0, 0.0, 2.1], [1.9, 0.0, 2.1], [1.9, 0.2, 2.1], [1.0, 0.2, 2.1]]],
  "height_m": 0.5
}
```

This example represents the wall above a door. The portable survey mapper
cuts wall prisms at each opening elevation with a 2 mm planar allowance for
cutting. It retains the measured door and window polygons separately.
`wall`, `column` and `railing` are physical coordination envelopes.
`window_opening`, `door_opening` and `stair_zone` describe reserved volumes.
They carry no frame section, door handing, stair flight or product claim.

| File | Stored geometry and scope |
| --- | --- |
| IFC4 | Swept solids in IfcWall, IfcColumn, IfcRailing and IfcVirtualElement. The opening is already cut in the wall geometry. |
| SKP | Closed groups with native volume checks, persistent IDs and separate reference tags. |
| BLEND | Extruded profile curves. Reference extents are excluded from rendering. |
| 3DM | Capped extrusions on separate building and reference layers. |
| DXF | Elevated closed polylines with thickness and source identity on each ring. |
| gbXML, MOOSAS XML/GEO and MOOSAS Turtle | Served rooms only. The comparison counts omitted architectural parts, elements and ports. |

A single-storey drawing cuts walls and columns at 1.20 m above its floor.
It shows nominal opening strokes and projects rails and stair reservations.
The schedule maps every visible part back to its source. With `--details`
and a suitable viewport, up to eight complete indoor circuits can share an
index. Each needs one unit, two terminals, two ducts, reciprocal links and
one enclosing room. Enlarged views retain individual component IDs. If a
circuit cannot be assigned unambiguously the normal labels remain active.

The [two-room survey](../../examples/optimization/dwelling.json) exercises
the mapping in `bsa.roomair.projection`. The same equipment allocations
feed the native writer and the neutral model. `bsa.readback.clearance`
checks horizontal round runs and upright boxes by plan projection and
elevation. A matching end face verifies a project collar. Service access,
fittings, insulation and the actual manufacturer's connection still need
their own dimensions.

### Blender

Use a trusted local Blender executable. The host checks the standard Blender 5.2
installation on Windows. Elsewhere set `BSA_BLENDER` to an absolute path or use
CLI `--blender`. The MCP server inherits the host setting. Neither a model nor an
MCP request can choose a program to run. Only open trusted local files. The worker
uses offline mode, factory settings, disabled automatic scripts and a private copy
in the BSA work area. Each save and reopen uses a separate background process.

```powershell
bsa readback convert runs/office-ifc/model.ifc --adapter ifc --target blender --frame office-local --brief examples/model-readback/duties.json --out runs/office-blend
bsa readback convert runs/office-blend/model.blend --adapter blender --target ifc --frame office-local --brief examples/model-readback/duties.json --out runs/office-return
```

The [writer](../../src/bsa/_bim/model_adapters/blender/writer.py) separates
components, centreline meshes, run envelopes, connectors, rooms and equipment
allocations into named collections. Each element is a parent empty with a stable `bsa_uid`. Its port
empties carry `bsa_id`, service, section and duty fields. `bsa_peer` points to
the other port object. World transforms determine actual positions and axes.
Straight envelopes are checked against their endpoints and section. Round
envelopes use 48 sides. Room curves contain closed polygon splines and native
extrusion heights, including inner rings. Move components with their children
and save a new file before review.

In a tagged file the reader checks one static metric scene with `bsa_profile`
and `bsa_frame`. For [glass](#net-glass) keep each quad parented to its room.
Untagged objects are counted and ignored. A general mesh supplies no port graph.
Linked libraries, animated or modified objects, nonrigid transforms and damaged
envelopes need a new export. The comparison allows 1e-5 m for stored positions
and heights and 2e-6 for unit direction vectors. Large coordinate offsets may
exceed that precision. Inspect the reported errors before further use.

For an independent metric survey, put each unparented room mesh in the
`A-ROOM` collection. Use a consistently oriented, closed, flat-floor prism
with a level ceiling. Name the object with its room UID. Optional glass
faces belong in `A-GLAZ`, one unparented quad per named object. Apply
transforms and remove extra vertices, modifiers and animation. Do not mix
this convention with tagged objects. The host runs the geometry checks
without installing Python packages in Blender.

### SketchUp

The [adapter](../../src/bsa/_bim/model_adapters/sketchup/) works directly with
the installed [SketchUp C API](https://extensions.sketchup.com/developers/sketchup_c_api/sketchup/index.html).
It runs each operation in a separate process without opening SketchUp, running
Ruby extensions or changing a user session. Use trusted local model files.
The Windows host looks for the 2023 through 2026 installation folders, newest
first. Set `BSA_SKETCHUP_API` to an absolute installed `SketchUpAPI.dll` to
select another location. The host checks Trimble signatures on the API and
its companion preferences library. The worker checks both hashes before
loading. API 11.0 was tested on Windows. Discovery alone cannot establish
support for a particular file version.

```sh
bsa convert examples/model-readback/model.json --to sketchup --frame office-local --brief examples/model-readback/duties.json --out runs/to-skp
bsa convert runs/to-skp/sketchup/model.skp --to ifc moosas gbxml --frame office-local --brief examples/model-readback/duties.json --out runs/from-skp
```

In a BSA file, use the SketchUp Tags panel to show rooms and hide centrelines
or connector profiles. Rooms default to hidden when services are present.
The exchange stores references to actual SketchUp groups. It measures edges,
native transforms, directions, section wires, room rings, height and volumes
again on reopen. View units are millimetres. The reader converts internal
inches to metres. Round profiles have 48 chords. Straight runs with conflicting
or incomplete end sections retain a centreline alone. Oval wires show only
two measured diameters. Unlocated or unoriented sections stay hidden and
missing measurements stay unknown. Check current joints before relying on
retained service names, role, connection labels, reported lengths or flows.

For an independent architectural SKP, put each room in a **group or
component instance** on tag `A-ROOM`. Name the occurrence. Use one horizontal
face, or one closed vertical prism with outward faces. Inner loops represent
voids. A face alone carries no height. Each marked object needs its own
geometry. For net glass, place one four-corner face in a
separate named group or instance on tag `A-GLAZ`. Draw just the clear
rectangle on its supporting wall and leave the room prism closed.
Leave gaps between panes. Glass on a shared wall needs an explicit
host in a tagged export.

You can put the room and its windows in a parent component and place
multiple copies. Tag the room and pane occurrences, leaving their assembly
containers unmarked. Translation and rotation are supported. Keep the
vertical axis upright. Mirroring, scaling or shearing a measured path will
stop the read. Room footprints may touch. Measured prisms may stack but
must not interpenetrate. Loose geometry, visibility and unrelated context
do not select rooms. Inspect ignored root counts in `quality.json`.

The room UID uses the persistent path to that occurrence. For repeated
pane marks, BSA appends parent IDs. Duplicate marks within one parent
need distinct names. The reader checks the full native path down to a
face against separately composed transforms. It rejects a pane that moved
from its own assembly onto a neighbouring copy. Inspect the identity and
world placement of each copy under `quality.json` → `native`.

See the [two-office example](#select-rooms-before-conversion).
Use `BSA_TEST_SKETCHUP=1` for the [native regression tests](../../tests/test_readback_sketchup.py)
and [component checks](../../tests/test_sketchup_assemblies.py).

```sh
bsa readback inspect office.skp --adapter sketchup --frame office-local --out runs/inspect-office
```

BSA-authored groups retain pane and room IDs. Use the `12 BSA Net glazing`
tag to inspect the measured faces. Avoid mixing independent survey groups
with BSA-authored roots in one model.

### Rhino 3DM

Use `rhino` for a version 8 3DM. The pinned `rhino` extra uses OpenNURBS
through rhino3dm. It works without running the Rhino application.

```powershell
bsa convert runs/exports/rhino/model.3dm --to ifc dxf --frame office-local --brief examples/model-readback/duties.json --out runs/rhino-return
```

The adapter reads component and port positions from points, run axes from
polylines and space boundaries from profiles. Supported straight runs and
rooms with measured heights have solid extrusions. Unknown locations stay
on a hidden layer. User strings carry identifiers, duties and connector axes.
Update these fields after rotating equipment. Moving a point alone does
not change its recorded flow. Connector links use reciprocal object UUIDs.
Both end profiles of each duct or pipe solid are checked against its ports.

For an untagged file, use a model-space layer named `A-ROOM` with closed
linear polylines or capped, vertical linear extrusions. Use inner extrusion
profiles for shafts. A polyline provides no ceiling height. Accepted model
units are metres, millimetres, centimetres, feet and inches. Inspect ignored
object counts before reuse. Block definitions, curved rooms and arbitrary
equipment solids do not provide service connectivity. Inspect 3DM document
author metadata before sharing. File replay does not certify a desktop session.
For glass, place a single named four-vertex mesh per pane on
`A-GLAZ` at its full height on the room extrusion. Use metre-scale local
coordinates or double-precision vertices to avoid single-precision offsets.

### gbXML

```powershell
bsa convert runs/exports/gbxml/model.gbxml --to ifc moosas --frame office-local --out runs/room-return
```

The `gbxml` adapter reads `.gbxml` and standard namespace `.xml` files.
Use the `rooms` extra. Each Space needs one ShellGeometry and ClosedShell,
with a flat floor, vertical sides and planar, horizontal ceiling patches.
Bring the actual coordinate frame. DTDs are rejected and schema locations
are ignored. Files using surfaces alone require another export.

The reader measures every patch. It checks each wall in its own plane,
including split faces and shaft walls. Look under `native` in `quality.json`
for the reported quantities, measured areas and volumes, discrepancies,
and the ceiling area at each elevation. The local comparison tolerances are
0.02 m2 and 0.02 m3. These are file checks only. Differences do not establish
which volume to use in a load calculation. With stepped ceilings the common
space retains the footprint, leaving uniform height unset. Keep the native
source for the shape and the evidence for the measured volume.

Writing requires one measured height per room. Default files declare gbXML 6.01
and use SI units. `Area` on the container sums the selected room footprints.
The writer splits caps around shafts and preserves the room UID in
`CADObjectId`. The [upstream checks](../REUSE_SURVEY.md#gbxml-room-shells)
cover two official sample files and two published schemas. The result is
`spaces_only`. No interzone surfaces, constructions, openings, zone loads,
schedules, HVAC networks or simulation results are created by this default.

Use the 7.03 envelope workflow for one isolated room
with measured glass, outdoor walls, roof, slab and declared thermal properties.
Keep the project frame and the selected assumptions with the native file.

### MOOSAS

The single-room XML/GEO writer retains short wall returns from the supplied
polygon. It skips the general coplanar line merger for this closed shell.
Saved boundaries, heights and levels still have to match within 1 mm, and
the symmetric footprint difference must stay within 0.02 square metres.

For a **single Turtle file**, use MOOSAS RDF. The commands
below use the built-in XML and GEO route. Neither route needs SketchUp
when starting from a neutral exchange model.

The HVAC setup and the `rooms` extra include the pinned geometry dependencies.
Use one of the supported input adapters with `--target moosas`. To import a
standalone MOOSAS model, select the XML and keep the GEO of the same name beside it.

```powershell
bsa readback convert examples/model-readback/model.json --adapter exchange --target moosas --frame office-local --brief examples/model-readback/duties.json --out runs/office-rooms
bsa readback verify examples/model-readback/model.json runs/office-rooms --adapter exchange --target moosas --frame office-local --brief examples/model-readback/duties.json
bsa readback convert runs/office-rooms/model.moosas.json --adapter moosas --target ifc --frame office-local --out runs/room-solids
bsa readback inspect runs/office-rooms/rooms/1/recognition/recognized.xml --adapter moosas --frame office-local --out runs/native-room
```

Keep `model.moosas.json` and its `rooms/` folder together. Each numbered folder
has a source `surfaces.geo` and a recognized `recognition/recognized.xml` and
`recognition/recognized.geo`. The manifest binds these files and the source IDs.
For a shaft, MOOSAS recognizes `outer-shell.geo`. BSA checks and restores closed
void boundaries from the full source surfaces. Opening only the XML of such a
room gives the gross enclosure. Use the bundle for the net area. Private
`probe.json` and worker logs are diagnostic files and are unnecessary for transfer.

The reader independently reopens the recognized pairs. `comparison.json` records
footprint symmetric difference, boundary distance, floor and height errors, net
areas, gross omissions and terminal point locations. The room adapter retains
the storey workflow's 0.001 m geometry and 0.02 m² area limits. Missing boundary
or height prevents export. If no native area was recorded, the report identifies
the value derived from geometry. Points in voids, outside the room, on shared
edges or in overlapping rooms are never silently assigned. A point location
alone cannot establish the served zone.

`spaces_only` means the room comparison met those limits. The target has no
MEP graph, so target air review is `not_applicable`. Each pair is a distinct
enclosure. Further work is needed to determine interzone surfaces, openings,
constructions, loads and simulation inputs. This command does not run a solver.

### DXF

```powershell
bsa readback convert examples/model-readback/model.json --adapter exchange --target dxf --frame office-local --brief examples/model-readback/duties.json --out runs/office-cad
bsa readback convert runs/office-cad/model.dxf --adapter dxf --target ifc --frame office-local --brief examples/model-readback/duties.json --out runs/cad-to-ifc
```

The R2018 exchange uses millimetres. Each object or port position is a native
POINT. An unobserved position uses a flagged record on the hidden
`BSA-UNPLACED` layer and reads back as unknown. Centreline vertices are stored
in 3D POLYLINE entities. Room and void rings use closed LWPOLYLINE entities
with native elevation and extrusion thickness. The `BSA_MODEL_1` extended
data carries IDs, unit-labelled measurements and peer handles. Keep those
fields when editing. Labels do not determine connectivity. This is a model-space
exchange. DWG acceptance requires separate native reopening and visual plot review.

An untagged DXF must declare metres or millimetres. With the `spatial` extra
installed the adapter can read closed horizontal straight-edged LWPOLYLINEs
on `A-ROOM`. Positive thickness is the extrusion height. The reader leaves
height unknown for zero thickness. For glass, draw one
four-corner `3DFACE` per pane on `A-GLAZ`. A plain DXF supplies IDs of the form
`W-Dxf` followed by the native hexadecimal handle. Inspect the file for its
exact IDs before entering controls. Other layers and text cannot define panes.
Open outlines, arcs, widths, unresolved `A-VOID` geometry and overlapping rings
at the same elevation are rejected. Check the reported space count before use.

## Architectural reference

A saved Revit air inspection can supply linked room boundaries, nominal door
and window widths, ceiling undersides and recorded terminal hosts. BSA retains
these in `floor-context.json`. Keep that JSON beside a conversion set. The
other model writers do not embed the underlay. A separate context cannot
override a native capture.

For other adapters pass an [independent reference](../../examples/model-readback/floor-context.json)
through `--context` or the MCP `context` argument. Use a caller-selected
project file and the same inputs when verifying. For example, after the file
converter example above, take the saved IFC and its context into a new plan.

```powershell
bsa readback plan runs/exports/ifc/model.ifc --adapter ifc --frame office-local --context runs/exports/floor-context.json --sheet examples/model-readback/sheet.json --brief examples/model-readback/duties.json --out runs/from-ifc
bsa readback verify-plan runs/exports/ifc/model.ifc runs/from-ifc --adapter ifc --frame office-local --context runs/exports/floor-context.json --sheet examples/model-readback/sheet.json --brief examples/model-readback/duties.json
```

The [schema](../../contracts/floor-context-v1.json) uses metres. Give the
source hash and basis for the surveyed or explicitly assumed geometry.
External provenance is caller-supplied. The original context file is hashed
at inspection. The room set, identifiers, numbers, frame, boundaries, holes
and floor elevations must match. The boundary tolerance is 1 mm. With a
matching context, every reopened target repeats the room check. Targets
that carry service data also repeat the terminal comparison.

Read `floor` in `quality.json` and each `reopened-quality.json`. Each
terminal insertion is compared with measured ceiling undersides within
0.5 mm, using the recorded ceiling host when available. Openings in a
ceiling face are excluded. A geometry-only match does not prove a native
host. Missing or ambiguous coverage stays pending. A different elevation
or host is a conflict. These are independent file checks and say nothing
about construction tolerances, clearance or service to a room.

## Coordination plan

Use the same adapter and schedule to produce an A3 air distribution sheet for
one storey. The sheet requires the drawing, reports and spatial dependencies.

```powershell
bsa readback plan examples/model-readback/model.json --adapter exchange --frame office-local --brief examples/model-readback/duties.json --context examples/model-readback/floor-context.json --sheet examples/model-readback/sheet.json --out runs/office-plan
bsa readback verify-plan examples/model-readback/model.json runs/office-plan --adapter exchange --frame office-local --brief examples/model-readback/duties.json --context examples/model-readback/floor-context.json --sheet examples/model-readback/sheet.json
```

![Synthetic office on the A3 coordination template](../evidence/model-readback/office-plan.png)

Codex can call `bsa_create_model_plan` and `bsa_verify_model_plan`. The workflow
rereads the original source and keeps its observation and findings under
`inspection/`. Use a separate fresh directory for each revision.

Supply a [drawing register](../../examples/model-readback/sheet.json) with the
same frame as the model. Its [schema](../../contracts/plan-sheet-v1.json) accepts
project and drawing identifiers, level, date, one revision entry and an optional
north direction clockwise from project +Y. North requires a stated basis. A
revision requires a date and description. No signature or approval input is
accepted. Without a register the sheet uses the example number M-01 and leaves
unknown fields blank. The original register is required for replay.

| Output | What to check |
| --- | --- |
| `plan.dxf` | 2D CAD entities in model millimetres, including native aligned dimensions, text and entity references. A locked viewport on the A3 paper layout shows the model at the recorded scale. For 3D interchange use `convert --target dxf`. |
| `plan.pdf` | A3 vector sheet, scale bar, room and terminal references, available duct sections, insertion elevations and air quantities. Print at actual size. |
| `schedule.json` | Full identifiers, measured routes, marks, label locations and explicit notes about omitted geometry, text and table rows. |
| `plan.json` | Declarative entities. Design target values reference the separate schedule digest. The observed values retain model references. |
| `plan-report.json` | File hashes, CAD and viewport readback, PDF size, scale reference and text checks. Replay regenerates the sheet and compares the saved evidence. |

The dimensions cover projected model points. Room boundaries describe observed
spaces. With a floor context, `A-DOOR` and `A-GLAZ`
ticks show nominal widths centred at recorded insertion points. They do
not locate the actual jambs or indicate door swing. Room outlines are never
cut by these symbols. Walls, fitting bodies and clearances require separate
evidence. Horizontal duct labels use a centreline Z value where space permits.
Symbols and interface links are schematic. A missing section or roll can leave a
centreline only. Only the scheduled branches are reviewed. Check open ports,
unplaced labels and the per-branch findings even when a printed duty reads OK.
The sheet uses printable ASCII and retains the full native marks in the index.
The bottom strip can show 16 terminals, six branch summaries and eight
equipment entries. For up to eight terminals the second table shows up to
eight ducts. Read the full schedule and inspection records for overflow.
With schedules enabled, follow the same duct number from the plan to the
inlet row and detail. On a standalone plan, only unique printable marks
identify ducts. The schedule records any references or levels that did
not fit beside the duct.
The open circle, triangle and cross locate open, unresolved and faulty
interfaces. These symbols have distinct shapes in a monochrome print.
PDF readback compares lines, circles, pen widths and dimension positions
with the drawing. It checks text against reserved areas and printed strokes.
Review symbol meaning and legibility at print size.
The DXF references `DWG to PDF.pc3` and `monochrome.ctb` on the CAD host.
Native DWG plotting, visual review and professional sign-off remain separate.
See the [template sources and checks](../REUSE_SURVEY.md#coordination-sheet-template).

## Drawing set and tables

Add `--schedules` to **both** plan commands above, using a fresh output path.
The corresponding Codex argument is `schedules=true`. This creates a drawing
set with a common register. Use a PDF viewer at actual size on A3 landscape.

![Synthetic office schedules in the same A3 register](../evidence/model-readback/office-schedule.png)

| Output | Purpose |
| --- | --- |
| `drawings.pdf` | Plan first, then the complete paginated tables with repeated headings. Check the 50 mm reference on the table pages. |
| `schedule-02.dxf`, `schedule-02.pdf`, `schedule-02.json`, … | Editable entities, vector proof and source references for each additional sheet. |
| `duct-inlets.csv` | Run and peer identities, section and axis data, unrounded flow, area, nominal velocity and any reason for withholding it. |
| `terminal-points.csv` | Terminal positions, unique room locations where known, ceiling evidence and comparison with independent design duties. |
| `plan-report.json` → `sheet_set` | Page count, row counts, cells referred to the index, CAD readback and printed dimensions. |

Only tables with observations are written. The plan grid runs from A to H
left to right and 1 to 5 top to bottom. Each row records an inlet, an insertion
or an interior room point. A terminal inside a single vertical room envelope
counts as a located point. Its service to that room still needs evidence.
Unknown heights prevent a complete volume and location review. Refer to
`schedule.json` for full marks, identifiers, less common characters and cells
marked INDEX. CSV export quotes text that could be read as a spreadsheet formula.

The shared [inlet check](../../src/bsa/_air/inlet_sections.py) takes one inlet
at a run endpoint within 0.01 mm. It requires a reciprocal outlet connection,
consistent recorded service, section and joint evidence, and a nonnegative
observed inlet flow. For a round or rectangular section, nominal mean speed
in m/s is `Q / (1000 × A)` using L/s and m². Rotation does not change nominal
area. A missing rectangular roll can still put a geometry check on hold.
The CSV retains the peer reading separately. The calculation makes no
allowance for lining, pressure loss, velocity limits or flow beyond a side
takeoff. An absent value is distinct from measured zero. The same calculations
run on reopened network files and are compared before reporting preservation.

Verification regenerates the tables, checks every drawing and compares the
bound PDF page by page. It uses the supplied source, brief, context and
register. A changed CSV, an edited DXF cell or a missing page invalidates replay.

## Duct detail sheets

Use `--details` on both plan commands, or `details=true` on both Codex
calls. This includes the schedules and adds the indexed views. Follow the
SHT. column on the duct table to an individual duct tag. The locator on
each detail uses the orientation of the floor plan. It has no printed scale.
The main diagram on that page keeps the project's XY coordinates in mm.

![Office duct detail and key plan](../evidence/model-readback/office-detail.png)

Only reciprocal links with a common air service join owners in a view.
This display grouping does not establish airflow through equipment.
Large groups are split spatially, with each duct assigned to one page.
Only observed room edges are clipped to the view. Symbols are schematic.
The terminal dimensions are projected X and Y centre distances. They do
not represent path lengths or clearances. Intervals too short for text
remain in the coordinate tables. A run without an axis has no detail.

Read `detail-04-index.json` alongside the corresponding editable DXF
and PDF, substituting the actual sheet number. The index records label
extents, projected dimension endpoints, unplaced references and notes.
The sheet proofs, including unplaced tags, appear in `sheet_set.details`.

## Read the evidence

- `observation.json` is the source projection in metres and L/s. It can be reused as an exchange input.
- `quality.json` holds source hashes, native IDs, missing fields, duplicate marks,
  open ports, rejected references, connection gaps and optional air findings.
- A conversion also produces a model file, `reopened.json`, `reopened-quality.json`
  and `comparison.json`. Read the field differences and maximum errors. Serialization
  tolerances only affect the comparison. The air checks retain the project tolerances.
- `report.json` is written last and binds the results to the selected schedule and
  files. Verification rereads the sources, reopens the converted file, recomputes
  the reports and compares hashes. It detects changes against the supplied inputs
  and retained records. It supplies no independent proof of who created those inputs.
- `preserved` concerns the recorded fields and checked decisions. A failed design
  may be preserved exactly. Check `air`, `conversion.air`, evidence gaps and adapter
  limitations separately. A successful CLI exit indicates completed processing.
  No result approves engineering delivery.
- `air_checks` separates `duties`, `geometry` and `connectivity`. Each is limited
  to declared supplies and observed components. The overall result remains pending
  when the quantities match but a joint lacks its section orientation. A failed
  connection can leave a downstream run outside the observed component. Always
  check connectivity before interpreting the geometry result.

## Checks and extension points

[Air inputs](../../contracts/air-readback-v1.json) bind a supply mark and port to
its complete downstream terminal schedule. Keep measured data separate from design
duties. A missing reading is pending even when an assigned flow exists. Traversal
requires reciprocal owner and port identities. A spatial coincidence cannot supply a
missing relationship. Through equipment and accessories require explicit inlet and
outlet pairs. The review checks branch connectivity, direction, joint position,
section dimensions, individual duties, the sum and discharge. The Revit reader
uses captured connector bases where available. Older captures may establish
the width axis from a uniquely matching straight duct box. Rectangular and oval
joints with missing roll evidence remain pending. Side taps on a straight duct use an interior
station and the appropriate face offset. Missing axes or unsupported takeoff geometry
are reported. Run checks independently match each end of a recorded axis to
one port within the project joint tolerance. A measured length shorter than
the end chord by more than the two endpoint allowances fails. For a straight
rigid run the same upper bound applies. A flexible run may exceed its chord.
These checks do not establish available pressure, complete physical
geometry, clearances, installed performance or drawing quality.

For another application, first export the [example format](../../examples/model-readback/model.json).
Use stable `uid` and port `id`, preserve unknowns, express peer IDs in both directions
and provide the actual frame and units. Alternatively add a trusted adapter implementing
[Reader and Writer](../../src/bsa/_bim/model_adapters/base.py), register the supported
directions and dependencies in [ADAPTERS](../../src/bsa/_bim/model_adapters/__init__.py)
and test the native reopen. Keep host imports out of
[readback](../../src/bsa/_bim/readback/) and [air checks](../../src/bsa/_air/observed_air.py).
The workflow owns output paths, records and replay.
