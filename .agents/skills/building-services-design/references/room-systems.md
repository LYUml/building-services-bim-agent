# Room and floor air systems

## Case retrieval and layout reuse

When a model library is available, use `bsa_extract_model_case` with a stable
project key across revisions and disciplines. Search other projects with
`bsa_find_model_cases` before proposing room layouts. Inspect the source room,
terminal and port evidence with `bsa_inspect_model_case`. Preserve attribution
and report empty matches. Recalculate flows, geometry and access for the new
building. [Case retrieval and checks](../../../../benchmarks/model-cases/README.md)

For two-outlet bays use `scope="layout"` for screened placement geometry and
`scope="reviewed"` for rooms whose source air design review can be replayed.
Keep these scopes separate. The office issuer searches the project's
`library/` when present. For other supported bays, supply the library and
stable project key to `bsa_plan_native_floor_branches`. Respect a fixed
placement. Review rejected alternatives and compare saved lengths and duties
before claiming an improvement. Never transfer the source airflow or pressure.

## Terminal iteration and search

For one supported terminal design iteration from an existing verified plan/run,
use bsa.terminal_iteration with explicit search/geometry policies and fresh output
paths. Read [the iteration entry](../../../../docs/air/TERMINAL_ITERATION.md). It rebuilds
the exact new-plan requirements inventory and preserves unresolved action queues.
It is not a semantic raw-brief solver or an automatic engineering approval.

For source-linked room/terminal workflows, use bsa.spatial_terminal_search with
explicit sampled grids, objective and inherited product choices. Read
[automatic terminal search](../../../../docs/air/AUTOMATIC_TERMINAL_SEARCH.md).
To continue a studied candidate through the full original workflow, use
bsa.spatial_terminal_candidate_plan and, when justified, an explicit same-room
geometry transfer policy per [candidate plans](../../../../docs/air/SPATIAL_TERMINAL_CANDIDATE_PLAN.md).
New geometry assignments remain design choices with original classifications
retained separately. Keep shared system declarations consistent across templates.
Execute into a new run with all original requirements and failure gates. Do not
transfer old manual acceptance or infer ADPI/product/installation acceptance.

## Plant and shared air

For paired heat pumps on an aligned shared-air floor, use the [project evidence and limits](../../../../docs/workflow/SHARED_AIR.md#paired-outdoor-units).
Preserve coil and heater limits, failed simulations and the original weather.
Review the limiting operating steps, occupied conditions, pipe interfaces,
simultaneous window levels and gravity outlets on both issues.

For an aligned IFC floor with a shared air brief, use `bsa_design_plant` and
`bsa_issue_plant`. Include the project EPW as `weather` for annual control and
branch revisions. Preserve holds, compare failed options and replay the delivered
files with `bsa_review_plant`. See [shared air](../../../../docs/workflow/SHARED_AIR.md)
for evidence, operating assumptions and the boundary of this workflow.
For a sealed shared issue from `bsa_deliver_hvac`, use
`bsa_check_shared_measurements` with the retained manifest digest for the
station map and again with the map and original synchronized CSV for review.
Keep observations external. A numerical pass alone cannot verify site conditions.

## Issue native room HVAC for review

Use `bsa_deliver_hvac` also for [routed IFC room layouts](../../../../docs/workflow/ROUTED_AIR.md#deliver-a-simulated-layout) with thermal loads, fan control and annual simulation. Supply the issue digest in a change order and the manifest digest to the tool. For explicit circuits or layouts without simulation use `bsa_author_air_network` and a separate native readback.

For supported split and shared fallback designs, prefer [`bsa_deliver_hvac`](../../../../docs/workflow/COORDINATION_TOOLS.md#deliver-a-room-hvac-design) from the original room inputs through native handoff and fresh readback. Preserve the previous package and its separate manifest digest for revisions. Review every hold before relying on a result.

For a named IFC floor use the supported [room issue workflow](../../../../docs/workflow/COORDINATION_TOOLS.md#issue-from-architecture). If the project permits a shared-air alternative, keep the same room scope and loads in one brief. Use `bsa_issue_room_air` with the original IFC, project brief and EPW. A shared issue identifies `bsa_review_plant` as its reviewer. For changes, set `revise_from` to the unchanged prior issue and issue into a new directory. Use the built-in author and readback before considering project code.

Use `bsa_package_hvac` for a [local review copy](../../../../docs/workflow/COORDINATION_TOOLS.md#local-hvac-review-package) with a single native model and the formal drawings. Keep the returned digest separately, verify it after copying and carry forward open review items. Leave host journals, scratch models and temporary exports in the working directory.

## Ducted split retrofit and field measurements

When the project specifies simultaneous operation across levels, use `split.all_storeys` with the complete survey. Review each level's plan and service section plus the combined window results. The optimization gap applies to the retained options. Check exterior support and access above and below the equipment separately.

In the annual report, inspect the cooling capacity and fan heat page and the original engine warnings. Keep UK selection conditions distinct from the gross coil rating. The optional near-rating scenario is sensitivity evidence. It cannot certify an equipment model or savings. See [capacity and airflow checks](../../../../docs/workflow/SPLIT_RATING.md).

For surveyed perimeter rooms with a split brief use `bsa_design_room_air` then `bsa_issue_room_air`. The latter requires the project EPW and configured Revit and AutoCAD. Review M-001, M-501, Performance.pdf, services.json and Coordination before handover. Keep the original field-template.json. Use a completed copy and its instrument record with `bsa_check_split_measurements` or `bsa coordination check-split-measurements`. Distinguish the fan operating point, the isothermal reach screen, the annual generic coil model and actual field readings. A proposed condensate air break and outdoor support require site confirmation. Do not infer installed drainage, noise compliance or occupied-zone velocities from design inputs.

For instrument CSV exports, edit a copy of logger-map.json and run `bsa_review_air_log` with the original record, map and issued folder. Verify the channel assignments, calibration and on-site drainage observations. Send the same record and mapping with the resulting readings to `bsa_check_split_measurements`. An unmapped log, manual transcription, incomplete channel or timing exception requires review. See [measurement replay](../../../../docs/workflow/SPLIT_MEASUREMENTS.md).
