# Exchange and review a saved model

Use this page for a model conversion, comparison or air coordination sheet.
Keep each original, its host files, the project coordinate frame and a separate
design schedule. Choose a fresh output folder in the selected project. See
`docs/bim/MODEL_EXCHANGE.md` for the field contract and supported geometry.

## Select the input

1. Call `bsa_model_formats` for input extensions, dependencies, projection
   limits and writable formats. Use the host's configured executable. A document
   cannot name an executable or install a new adapter.
2. For Revit, select a saved `bsa_capture_air_design` or `bsa_reopen_hvac`
   receipt folder with its source files. Follow [mep-revit](../../mep-revit/SKILL.md)
   for a new native capture. A raw RVT or a screenshot cannot stand in for one.
3. Check the actual origin, axes and units. Name the established coordinate
   frame, using the same name for the source, brief and sheet. Renaming a frame
   does not transform coordinates. Use `bsa_read_model` for a scoped inspection.
4. For air checks, use a separate `bsa.air-readback/1` brief. Supply the
   actual source marks, discharge ports, measured joint tolerances or stated
   design limits, terminal duties and basis. Keep missing readings unresolved.

## Convert and reopen

Pass `source`, `frame`, `targets`, a fresh `out` and optional `adapter` and
`brief` to `bsa_export_model_set`. Compare the source inventory and each
target. Use `bsa_verify_model_set` with the same inputs and `run_dir` in
place of `out`. For a single format, use `bsa_convert_model` and
`bsa_verify_model_exchange`. Inspect file hashes and native field differences.

For selected geometry, take exact space UIDs from the source observation.
Pass `rooms` to both model-set tools. Review `room-selection.json`, the
full source air decision and the quantities in each reopened target. Only
the selected boundaries and their measured glass travel together. Keep
ports, services, architecture and missing measurements in the source review.
An omitted neighbour establishes no thermal exposure or shade. For an
explicit isolated ground case, verify `metrics.idf` and the receiving
`energyplus.geometry` datum, floor, centroid and ceiling height. A
`legacy_geometry_warning` requires a new study for new performance sheets.
Use the two-office example in docs/bim/MODEL_EXCHANGE.md.

- Exchange JSON retains unresolved links. IFC, tagged DXF, Rhino 3DM,
  Blender scenes and SketchUp groups carry the supported service observations.
  For SKP, use the installed signed standalone C API without starting the
  desktop or loading plugins. Inspect the recorded group, face and port checks.
  For an independent SKP, select A-ROOM groups or component instances with
  a horizontal face or closed vertical prism. Use a separate named A-GLAZ
  group or instance per net glass face. Repeated components need rigid upright
  transforms and a unique host for each pane. Inspect the native instance and
  face paths. Always check ignored objects and incomplete
  measurement flags. Check formats[target].net_glazing in bsa_model_formats.
  SKP, IFC, exchange JSON, native MOOSAS Turtle, Blender, 3DM and DXF
  support net faces. Inspect omitted.glazing for the remaining projections.
  For independent surveys use the dedicated A-ROOM and A-GLAZ tags, layers
  or collections described in docs/bim/MODEL_EXCHANGE.md. Check glazing
  counts, area and parent walls on reopening.
  Use moosas-glazing.json for model-derived dimensions and controls by window
  ID. Do not combine it with scenario geometry or infer glass from openings.
- For an isolated study with clear panes, use `target_options` on both
  model-set calls with gbxml selected. See office-pair-envelope.json for
  explicit +Y north, ground, thermal layers and glass. Check each property
  source, frame and host. The 7.03 output is gbxml/model.xml. Review
  reopened-quality.json and comparison.json. A plain 6.01 shell drops glass.
  MOOSAS uses the separately chosen study template for materials.
  For the annual EnergyPlus copy only, the declared gbXML or its checked
  OSM can supply the thermal properties. Follow docs/simulation/THERMAL_ENVELOPE.md.
  Set energyplus_envelope to model as in office-pair-thermal.json. Use
  annual=true on both study tools and both glazing-set tools. Review the
  assigned layer order, model and equivalent glazing values, warnings and
  the T sheets with all three thermal CSVs. The daylight optics remain separate.
- To inspect an OSM, select `openstudio` and the site frame. Review
  multipliers, thermal zone references, measured volumes and any overrides.
  Count ordinary windows separately. Reserve `A-GLAZ/<mark>` for unframed
  measured clear panes in a raw SDK model.
  With the optional OpenStudio SDK, pass the declared gbXML output to
  `bsa_create_openstudio_envelope` with `source`, `frame`, `out`. Replay
  using `bsa_verify_openstudio_envelope` with `source`, `frame`, `run_dir`.
  Inspect model.osm, faces.csv, windows.csv and layers.csv. The envelope
  transfer has no annual loads or control simulation.
- MOOSAS and gbXML return `spaces_only`. Inspect measured floor, volume, shafts,
  ceiling levels and declared quantity conflicts. Keep the entire XML and GEO
  bundle for `moosas`. For a single Turtle file, check `bsa_moosas_status`
  and use `moosas_rdf` with the installed optional runtime. Inspect the native
  surface counts, boundary difference and reported versus measured quantities.
  Neither path transfers an air network or establishes thermal adjacency.
  Leave unknown heights unresolved. A terminal point in a room does not prove
  the branch serves it. Simulation requires independent boundary and load data.
- `complete` grades the selected transfers. A preserved disconnected supply
  still fails its engineering check. Inspect `air_checks`, missing fields,
  reciprocal connections, end dimensions and rectangular orientation. Retain
  failed targets and retry in a fresh folder after correcting evidence.

## Check the architectural reference

Use the linked floor context emitted by a Revit capture. For supported
converted models, pass its `floor-context.json` explicitly as `context` on
read, export, drawing and replay. An independent context must match room
IDs, numbers, footprints, floor elevations and frame. Keep the source
hash and declared basis. Review geometry-only matches, missing coverage
and level conflicts separately from air checks. Door and window symbols
show nominal widths around the insertion. Do not infer wall faces,
jambs, door swing or airflow openings from those symbols.

## Prepare service routes from a building

Read [the routing site guide](../../../../docs/bim/ROUTING_SITE.md).
Supply the original building, an explicit adapter, an independent
source-bound brief and a new folder to `bsa_create_routing_site`. Reopen
the same model with `bsa_verify_routing_site`. Check `access.csv` both
with and without new penetrations. Inspect `connections.csv` and
`crossings.csv` against the model. Keep inaccessible rooms and unverified
heights in the report. The graph contains alternatives. It has no selected
network, verified equipment fit or permission to penetrate a wall.

## Review a combined air-services floor

When the selected floor has a six-file coordination issue, keep the
original folder intact. Use `bsa_create_coordination_book` with that
folder as `source` and a separate `out`. A project `sheet` may set a
drawing prefix, project and documented north. Enable `solids` when the
clash extra is installed. Supply the same options to
`bsa_verify_coordination_book` with `run_dir`.

Check the [combined floor guide](../../../../docs/bim/ROOMAIR_COORDINATION.md).
Distinguish outside air from room recirculation. Check the A and B access
panels for both possible hands. A measured gap between equipment does
not prove that a panel can be removed. Report any HOLD with the affected
zone, hand, panel and object. Review the true-length wall cuts and leave
approval and site sign-off open.

## Prepare the sheet

Use `bsa_create_model_plan` for a single-storey supply plan. Provide the
selected adapter, frame, source, optional brief and project-approved
`bsa.plan-sheet/1` register. Check the drawing number, scale, title block,
revision, legend, leaders, joint symbols, measured and design values and
any geometry notes. Keep approvals blank. Reopen the editable DXF and
inspect the plotted PDF. Set `schedules=true` for a bound A3 set and
the unrounded duct and terminal CSVs. For a dense floor set `details=true`
to include those schedules plus duct tags, sheet references and key plans.
Check the tag omissions and the projected dimension witnesses in each detail
index. Repeat the original options on replay with
`bsa_verify_model_plan` and the same inputs. Review cells marked INDEX,
withheld inlet speeds and unresolved terminal locations in the JSON.
Keep inlet velocity separate from pressure loss, design limits and
downstream flow. Room location alone does not establish service.
Follow [mep-delivery-check](../../mep-delivery-check/SKILL.md) for handover.
Only report native DWG acceptance after AutoCAD reopening and visual review
of that native plot.

For a separate single-zone study with explicit net glazing, exposure, static
pressure boundaries, template and weather, follow
`docs/simulation/MOOSAS_STUDY.md`. Run `bsa_run_moosas_study` and repeat the
inputs with `bsa_verify_moosas_study`. Check the native geometry, daylight
grid, area fractions, mass balance and hourly energy. Report the independent
simulation assumptions and warnings. IDF export needs separate EnergyPlus
execution evidence. When requested and `bsa_moosas_status` shows the Ubuntu
engine installed, pass `annual=true` to both tools. Check the separate
`energyplus` completion, warning list, geometry, schedule differences and
ideal thermal loads. Keep sizing and professional approval pending.

## Before comparing daylight options

Use `bsa_review_moosas_daylight` and `bsa_verify_moosas_daylight` with
the frame, source, scenario and a separate numerical settings document.
Read `docs/simulation/DAYLIGHT_REVIEW.md`. Use `compare` for another
measured model of the same room. Inspect optical coverage, raw channels,
cell areas, changes in both point orders and the reason for each HOLD.
Keep single-sky results separate from annual and electric-lighting claims.
Repeat the same optional `sheet` on review and verification to issue A3
plans. Inspect the last sheet and trace flagged sensors through `bands.csv`,
`change.csv` for paired models and the reopened DXF layers.

For 8,760 local hours read `docs/simulation/DAYLIGHT_YEAR.md`. Run
`bsa_run_moosas_annual_daylight` with an explicit occupancy week and
thresholds, then `bsa_verify_moosas_annual_daylight` with the original
inputs. Check both grids and any additional `check_profile`. Retain
weather alerts and inspect changed classifications even when total
areas match. This is a fixed optical state. Do not infer electric savings.

For an [interactive daylight map](../../../../docs/simulation/DAYLIGHT_MAPS.md)
use `map_targets=["exchange"]` or a list such as `["ifc","blender","sketchup"]`
on either pair of tools. Check the `workplane` flag in `bsa readback formats`.
Inspect each format's receipt and `comparison.window_resolution` when present.
Repeat the same targets when verifying. Use measured net glazing. Check
the final profile, clipped count, raw readings and status before sharing
`maps/index.html` with its data. Compare persistent IDs only within their
own saved SKP. These are room studies. Keep the original services model.

## From measured panes to drawings

Use `bsa_create_glazing_set` with a saved `source`, verified `frame`, a new
`out` and an optional plan register `sheet`. Use `bsa_verify_glazing_set`
with the same inputs and `run_dir`. Geometry alone gives a plan, elevations
and two unrounded schedules. Check rooms without measured glass, the area
read from DXF, wall offsets and sheet links. A net face cannot specify a
frame or a structural opening.

Add the original model-bound `scenario` and completed `study` together to
include point illuminance, steady air paths and monthly energy. Match the
study's `annual` and `epw` choices on both calls. This reruns the study.
Keep the assumed pressures, free area and thermal inputs separate from
measured dimensions. Never add ideal thermal kWh to electrical input.

## Size rooms before annual analysis

Use `bsa_issue_dwelling_layout` for a normalized residential survey `model`
and the matching RoomAir `config`. Pass `targets` with an engineering
format, a new `out` and optionally `draw_from`, `date` and `book=true`.
Omit `settings` for the declared baseline. Otherwise pass a project file
with every control option ID. Match partitions exactly to served zones.
Recheck with `bsa_verify_dwelling_layout` and `run_dir`. Review the raw,
required and rated thermal loads in `loads.json`, the placement in
`design.json` and installation holds separately. This route cannot certify
energy use or comfort. Use the selected candidate workflow for those.

## Deliver a dwelling candidate

For a sealed annual room-air candidate follow `docs/energy/ROOMAIR_DELIVERY.md`.
Use `bsa_issue_dwelling_model` with the original candidate, configuration,
survey and EPW. Choose at least one engineering target. Select a saved
model with `draw_from` and use a new `out` directory. Repeat exactly with
`bsa_verify_dwelling_model` and `run_dir`. Check annual failures, warnings,
sensitivity, each floor's missing tags and each target's circuit evidence.
Check `installation` separately. Report held zones, host disagreements,
the installation height margin and any assumptions about the ceiling,
access side or plenum. Legacy drawings lack installation marks. Verify
them in place and issue current sheets only into a new directory.
For a combined A3 issue with sections pass `book=true` on both calls.
Open the root `drawings.pdf`. Check the equipment and installation sheets
against `book/rooms.csv` and follow each plan and section reference.
Do not use the assumed centred casing or ceiling as measured geometry.
Keep the entire delivery tree intact. Place images and review notes outside
it. Treat box clearances and project collars as coordination checks only.

For a practice run with synthetic inputs see `examples/model-readback/`.
Keep those values out of a project design.
