# Duct layouts and drawing revisions

## Read the product and drawing sources

Use `bsa coordination terminal-product` for saved GRD selections, `lighting-sheet` for a two-page English DIALux room summary, and `fan-curves` for the TCF M300 native vector chart. The installed source also provides view packing, callout placement and CAD schedule editing. Match the page, unit and calculation surface before carrying any value into a project issue.

For current AutoCAD-first real source intake, use bsa.autocad_source per
docs/cad/AUTOCAD_SOURCE_PROVIDER.md with explicit host BSA_PROJECT_ROOT and
AutoCAD executable. Reuse the exact clean upstream backend and verify the
result. Header units are not physical scale. Keep block/viewport/visual and
engineering gaps. The blocked dcc framework is not the selected native route.

## Trace each label to the correct section

For a supply-duct plan or revision, trace flow from the source to each specified
outlet before placing airflow labels. Split the run at each takeoff. For a
single-source tree with specified terminal duties and no other flow paths,
the section flow is the sum of the downstream duties. Put the source total
at the equipment outlet or identify it explicitly in the schedule. Attach a
section label to the intended run with a clear leader or unambiguous placement.
When duties or topology change, recompute the affected sections. Preserve
missing flow inputs and review the saved drawing using mep-delivery-check.

For a straight single-source supply tree, run
`bsa delivery verify-duct-flow-labels SAVED.dxf SOURCE.json BINDING.json`
or call MCP `bsa_verify_duct_flow_labels` using the final native readback,
the adopted topology and the saved handles.
See docs/cad/DUCT_SHEET.md for the input format. Review each failed or pending
label before issuing the sheet. After a correction, reopen the new DWG and
check its new export. Keep the earlier receipt with the earlier drawing.

## Revise terminals or VAV groups

For a specified move, keep the requested position fixed. Preserve the original
plan and run, recalculate the allocation and use a fresh output directory.
See [terminal layout revision](../../../../docs/air/TERMINAL_LAYOUT_REVISION.md).
The schedule update leaves independent flow callouts untouched. Check them
against the revised demands before issuing. Omitting `flow_labels` records
`not_requested` and leaves those labels unverified.

When moving an outlet on a bound planar single-line supply drawing, use
`bsa delivery revise-terminal-layout` if the original and revised allocations,
duct project, entity bindings and native sheet settings are available.
It carries the edit through schedule recalculation, DWG reopening and scaled
plotting. For a legacy drawing, first check whether its symbols, connections
and schedule cells match the supported representation in
docs/air/TERMINAL_LAYOUT_REVISION.md. When handles are missing but the
independent endpoints, layers and table semantics are known, use the same
command's `--prepare-bindings` mode. Inspect ambiguous candidates before
using its generated bindings.

For a verified four-corner VAV single-line layout, bsa.vav_recenter run/verify
per docs/air/VAV_RECENTER.md can relocate groups/taps without moving terminals or
adding bends, then restrict lengthened-section friction through the inherited
finite candidate grid. Verify actual native geometry, selected sizes, all outlet
straight-friction paths and the actual plot. Keep original IFC/report/pressure
scenarios separate. Do not infer installed length, full fan duty or ADPI approval.

For an existing verified native HVAC workflow, use bsa.vav_schedule run/verify
per docs/air/VAV_SCHEDULE.md to deliver a bounded group connection table. Reconstruct
native membership/endpoints and inherited maximum/minimum flows. Require actual
DWG reopen and actual PDF inspection. Straight XY lengths remain lower bounds,
not installed flex length or product/ADPI/regulatory acceptance.

## Save, reopen and verify schedules

For an existing duct_schedule -> duct_sheet -> duct_sheet_native plan, select
writer=uc4n on the sheet task per docs/cad/AUTOCAD_WORKFLOW_PROVIDER.md. Preserve all
requirements/gaps and original producers. Verify full workflow and separately
inspect native plot. Pending rules/manual tasks remain pending.

Use shared `bsa autocad-source run/verify` and `bsa autocad-sheet run/verify`
per docs/workflow/PROJECT_CLI.md for host CLI access to the proven AutoCAD adapters.
The standalone module commands remain available. This adds no new design engine.

For source-bound duct table/flow-arrow writing, use bsa.autocad_schedule per
docs/cad/AUTOCAD_SCHEDULE_PROVIDER.md. Supply reviewed bindings and fresh outputs. Verify numeric/source replay, native reopening and separate actual plot inspection.
Do not treat the scoped writer comparison as general layout or full engineering approval.

Before recording scoped numerical acceptance for a saved-native duct schedule,
use bsa.duct_schedule_check as described in docs/air/DUCT_SCHEDULE_CHECK.md when its
source contract matches the project. Reuse the exact native/sheet/schedule ancestry. Retain original requirements and physical/source/chart-reading gaps. Algebra and
candidate-ranking success may support only the examined numerical subrequirement,
not original complete sizing or drawing acceptance.
