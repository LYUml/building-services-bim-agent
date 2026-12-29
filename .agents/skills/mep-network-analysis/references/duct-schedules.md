# Air allocation, layout, duct schedules and revisions

## Allocate flows and size sections

For load-to-duct iteration use `docs/air/AIR_ALLOCATION.md`. Classified
allowance/heat-balance inputs plus a hash-bound interpreted metre polygon produce
conserved terminal demands. Nearest-centre service cells are a stated design assumption,
not room sensible loads or ADPI lengths. Use inherited `terminal_throw` and
`duct_schedule` inputs rather than manually copied flows. A tree grouping must assign
every terminal exactly once to a leaf. `duct_schedule` candidate sizing retains all
supplied options and chooses by area/perimeter within limits. A design grid is not
manufacturer stock or a coordinated physical envelope. Failed or empty selections block
downstream work. Candidate dimensions, local losses, fan selection and installed
geometry have separate evidence requirements.

For standalone common-interface airflow allocation, use provider
`bsa.classified-air-allocation` with `analysis.air.classified-allocation` and an
existing source-backed allocation project. See `docs/air/MODULAR_AIR_ALLOCATION.md`. It
retains thermal units and source replay. For an existing `air_allocation` task, host
`--module-provider TASK_ID=bsa.classified-air-allocation` selects it without editing the
plan. Disabled/failed results gate downstream consumers. Room loads, ADPI and
physical/native acceptance remain separate and unfinished.

For duct schedules, supply actual rectangular dimensions, explicit air properties and
section-specific velocity/friction/aspect limits. `duct_schedule` recalculates supplied
dimensions. Use `duct_equivalent.select_sizes` only when a reviewed candidate set is
available and retain rejected sizes. Source traceability, network flow conservation,
geometry and native schedule reconciliation remain separate checks. Preserve course
preferences separately from binding regulatory limits. Distinguish straight plan flex
distance from installed length.

## Compare terminal layouts and revise the plan

For explicit diffuser-position alternatives, use `bsa.air_layout_study` and
`docs/air/AIR_LAYOUT_STUDY.md`. Reuse source-classified loads and the reviewed
catalogue. Compare full terminal inventories, flow conservation, panel envelopes and
cardinal polygon/aligned-midpoint rays. Off-axis neighbours are not automatically
opposing jets, and allocation cells are not physical jet boundaries. Keep diagnostic
ratios distinct from ADPI applicability. Candidate geometry does not select a design or
update CAD. Rebuild source-bound connections, sizing and native plots after actual
position changes, and preserve original studies.

For an explicit planar layout change, use `bsa delivery revise-terminal-layout` when the
original drawing matches the full allocation/tree and ID-label bindings. Read
`docs/air/TERMINAL_LAYOUT_REVISION.md`. Preserve rigid/VAV geometry and unrelated
entities, then rerun actual allocation, lookup, section sizing, sheet/native plotting
and connection review in a new plan/package. A translated panel and straight flex
endpoint do not verify installed length, physical ports or ADPI. Retain original
requirements, unrelated gaps and the previous accepted/reviewed baseline.

## Bind a schedule and review the saved sheet

For existing single-line drawings use `docs/cad/DUCT_SHEET.md` only when fixed
centrelines are appropriate. Bind every section to actual source LINE geometry and five
distinct prior TEXT cells, pin the exact passing schedule, then update into a new file.
The command does not place new routes or produce native acceptance. Verify the freshly
saved DWG, exact schedule and actual PDF, correcting observed label/line conflicts
before recording scoped visual acceptance. Re-run physical coordination when selected
dimensions change even if single-line centrelines do not move.

After native sheet execution, audit the saved schedule using `bsa.duct_schedule_check`
with the exact plan, workflow, native task and a new output directory. Read
`docs/air/DUCT_SCHEDULE_CHECK.md`. It checks geometry/flow identities, all source
candidate calculations, stored Colebrook residuals and declared ranking without another
friction solver. Keep scanned-chart readings, physical source applicability and full
acceptance pending. Residual tolerance is not an engineering acceptance band. Keep
actual and equivalent-round velocities separate.

For project output, `duct_schedule_check` and `duct_junction_review` both support an
explicit host `BSA_PROJECT_ROOT`. Retain the chart edition and air-property assumptions
with the audit. Follow `docs/air/DUCT_SCHEDULE_CHECK.md` for the required evidence.

## Reconcile VAV changes

For a verified four-corner VAV single-line layout, `bsa.vav_recenter run/verify` per
`docs/air/VAV_RECENTER.md` can relocate groups/taps without moving terminals or adding
bends, then restrict lengthened-section friction through the inherited finite candidate
grid. Verify actual native geometry, selected sizes, all outlet straight-friction paths
and the actual plot. Keep original IFC/report/pressure scenarios separate. Do not infer
installed length, full fan duty or ADPI approval.

After a verified VAV recenter revision, an old connection schedule is a different
scenario. See `docs/air/RECENTERED_VAV_SCHEDULE.md` for actual
native-plan/binding/allocation composition with existing table engines. Require native
reopening, raw line/cell reconciliation and actual plot review before delivery.

## Replay nominal source paths

For whole source supply-tree review after native-sheet execution, use
`bsa.duct_system_paths` and `docs/air/DUCT_SYSTEM_PATHS.md`. It replays the selected
friction method against saved-native centreline/node/source correspondence and
enumerates all original leaf paths. Keep its untrimmed nominal baseline separate from
trimmed physical straight/fitting studies. It cannot establish a pressure bound, fan
critical path, downstream terminal route or accepted whole design.

For `duct_system_paths` with host `BSA_PROJECT_ROOT`, reuse the exact passing
source-native workflow. Preserve all requirements and pending pressure and fan checks.
See `docs/air/DUCT_SYSTEM_PATHS.md` for the output contract.
