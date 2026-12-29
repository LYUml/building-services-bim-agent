# Equipment identities, calculated properties and sheets

## Match PTAC units to simulation and drawings

For saved PTAC equipment identity and property-only simulation results read
`docs/air/HVAC_DEVICES.md` and `examples/hvac-equipment-plan.json`. Require explicit
device/system/space GUID mappings, complete selected unitary-equipment coverage, native
body containment and matching saved thermal/flow/efficiency properties. Reopen OSM to
verify linked GUIDs. Preserve every original IFC entity and source bytes when appending
result properties to `analysis.ifc`. Simulated annual/peak electricity is not nameplate
or feeder design power. Preserve failed calculated checks and false design acceptance.
Device bounds are not product/clash/port/routing/visual acceptance.

For source-bound HVAC envelope plans/schedules, use `docs/cad/HVAC_DRAWINGS.md` and
`examples/hvac-drawing-plan.json`. Require the checked analysis IFC and full producer
artifact bundle, exact device callouts and strict rectangular native shapes. Generate
GUID-linked `equipment.dxf`/CSV, then use `ifc_native` with equipment reference
layer/name and a sourced sheet window/scale. Reject clipped extents, reopen the actual
DWG and inspect the actual plotted PDF separately. Short reference edges do not prove
label/table quality. Simulated electrical peaks are not nameplate/feeder ratings.
Omitted elements, detailed products/ports/ducts and installation/engineering acceptance
stay explicit.

## Write a circular fan operating scenario

For a passing source-bound circular fan operation, use `circular_fan_metadata` depending
on `circular_fan_operating_point`. See the calculated airflow state in
`docs/air/CIRCULAR_FAN_METADATA.md`. It replays pressure/curve/selection sources and
writes a new IFC copy with typed m3/s and Pa scenario properties on exact body/port
GUIDs. Preserve original design values and units. Calculated properties are not measured
operation or native fan equipment. Saved schema and unchanged geometry/relationships
remain required. Do not pass hand-copied flows or overwrite an existing scenario
namespace.

## Carry a screened circulation pump into IFC

For selected circulation-pump curve properties, use `docs/water/SELECTED_PUMP_IFC.md`
and workflow kind `selected_pump_ifc` depending on inherited `circulation_pump_design`.
Reuse the bound source model. Preserve original files and stable pump/port GUIDs. Reopen
and rebind the new `selected-model.ifc` against its `selected-template.json`. The
resulting physical hydraulic input must match the screened selection. This revision
updates properties only. Manufacturer geometry stays unchanged. Route combined checks
and IDS to this new producer, not the pre-selection model. Any geometry or installation
drawing still needs the actual saved-model clash/clearance and native/visual gates.

## Coordinate a pump and electrical scenario

For pump/electrical scenario properties read `docs/workflow/COUPLED_HANDOFF_UNITS.md`.
Use the source-replayed `pump_electrical` adapter and its typed explicit-unit native
checks. Never write copied operating kW/current onto a merely nearby element or change
global project units to reinterpret existing properties. Preserve original STEP entities
and the distinct baseline. Property coupling is not electrical system topology, real
equipment or installation approval.

For the optional native sheet after the shared water/pump/electrical handoff, read
`docs/workflow/COUPLED_NATIVE_HANDOFF.md`. Use the existing `ifc_native` consumer after
the exact passing drawing, with explicit host AutoCAD and source sheet settings. Missing
runtime or failed identity must block output. Require actual DWG reopen, GUID/entity
reconciliation, physical print-scale check and inspection of every actual PDF page.
Record visual review separately. Never clear full installation or engineering acceptance
from the two-segment schematic.
