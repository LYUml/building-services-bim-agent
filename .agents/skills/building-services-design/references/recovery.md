# Pump and fan catalogue recovery

## Read the ready tasks and inspect the controller

For ready pump and circular-fan selection failures with explicit sourced catalogues, use
bsa_run_recovery / bsa_verify_recovery per docs/workflow/RECOVERY_CONTROLLER.md. Declare
original electrical consumers where applicable. Inspect final diagnosis and
engineering actions. No-feasible/unknown candidates stop and review stays open.
Fan actions retain catalogue mechanical gates and cannot use pump electrical_task.
Inspect the actual final revised run even when fan selection fails.
The controller does not invent candidates or repair arbitrary tasks.

For MCP pump iteration, inspect actual recovery_schedule.ready_tasks and original
task kinds, then use bsa_recover_pump_catalogue / bsa_verify_pump_recovery per
bsa://recovery-guide / docs/workflow/MCP_PUMP_RECOVERY.md. Supply sourced candidates and,
when required, the exact original electrical consumer. Keep original targets,
hardware, sources and failed evidence. No feasible candidate means no new plan.

## Pump replacements

For a ready failed pump with several explicitly supplied sourced curves, use
bsa.pump_catalogue_iteration per docs/water/PUMP_CATALOGUE_ITERATION.md. It compares on
the unchanged hydraulic network/targets and replays the preferred passing curve
through the full original plan. No feasible candidate means no new plan/replay.
Preserve actual manufacturer/motor/NPSH/regulatory applicability gaps. Hydraulic
preference ranking is not product approval or electrical-aware optimization.
When original downstream steady electrical constraints must affect selection,
explicitly pass --electrical-task with that original pump_electrical task ID,
per docs/power/PUMP_ELECTRICAL_CATALOGUE.md. Keep motor/NPSH/protection/full-code gaps.
Preferred missing efficiency blocks fallback. Never invent an efficiency or
relax original electrical ratings. Verify source-replayed screening and final run.

For a ready failed pump_operating_point with an explicit sourced replacement
curve, reuse bsa.catalogue_iteration --curve per docs/water/PUMP_CURVE_ITERATION.md.
Preserve all original inputs, requirements, electrical baseline and targets. Verify the fresh full-plan run. This is not autonomous catalogue discovery or
motor/NPSH/product acceptance. Inadequate replacements retain blocked consumers.

## Fan replacements

For a ready failed circular_fan_selection with no selected candidate and an
explicit host-supplied revised source catalogue, use bsa.catalogue_iteration
and bsa.catalogue_iteration_verify per docs/workflow/CATALOGUE_ITERATION.md. Keep the
catalogue inside the original plan input tree and use a fresh sibling plan/run.
This reproduces the old failure, changes only catalogue identity and rebuilds
requirements before full execution. Do not invent product curves, relax targets
or accept manual review. Other recovery task kinds require their own adapters.
