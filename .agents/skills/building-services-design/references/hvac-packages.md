# HVAC package execution and replay

## Bind allocation and criteria

For HVAC coursework, use `mep-network-analysis` to build a source-classified `air_allocation` producer, then `terminal_throw` and `duct_schedule` consumers with `depends_on` on that producer. Omit duplicate consumer flow/turndown inputs. Explicit terminal membership binds the supply tree. Duct sections may screen sourced candidate dimensions, retaining failures. Read docs/air/AIR_ALLOCATION.md and docs/air/DUCT_SCHEDULE.md for the actual contracts. For an existing single-line sheet, docs/cad/DUCT_SHEET.md provides source/centreline/TEXT-bound schedule updates. Chain `duct_sheet_native` to that producer for fresh AutoCAD save/reopen/scaled plotting. Actual plotted-page review remains separate from machine execution. Keep requirements for original sources, ADPI, routing, jurisdiction rules and final CAD/report acceptance alongside calculations. Successful numerical tasks do not accept those requirements.

When classroom material supplies a historical handbook table, retain its cited edition, load range, diffuser category and installation conditions together. Do not silently substitute a newer table. Distinguish rule-of-thumb total cooling times approximate SHF from verified room sensible load. For L, distinguish an actual wall or aligned opposing jet from a Voronoi boundary toward an offset terminal. Unresolved interactions remain pending. An alignment change requires fresh allocation, maximum/minimum lookup in every affected direction, containment and downstream connection/sizing checks. Retain unselected trials rather than moving terminals merely to clear an interval.

For reviewed diffuser pressure tables, include --terminal-performance with the
source-pinned settings in hvac_package or hvac_project create. The optional stage
inherits the current single terminal lookup and places separate pressure/NC
evidence in the package index. Read docs/air/TERMINAL_PERFORMANCE.md. Preserve source
and acoustic conditions. Static and total pressures are separate,NC is not
interpolated, and neither this stage nor its successful execution completes fan
duty or room-noise acceptance. Omitted stages remain omitted.

For source-native TCF graph research, workflow tcf_fan_research inherits a rectangular native producer and takes pdf/extraction/basis. The Setup profile supplies the vector reader and calibration. Require sourced inlet pressure/speed, native source speed order and all artifact checks. Numerical endpoint success cannot clear this research-only pending task or downstream acceptance. Use diagnosis actions to preserve unresolved source/manufacturer/installation/hardware requirements. Read docs/air/RECTANGULAR_FAN.md.

## Select and run the package

For full interpreted HVAC execution through MCP, use bsa_prepare_hvac_project,
bsa_run_hvac_project and bsa_inspect_hvac_project per docs/workflow/MCP_HVAC_PROJECT.md.
Host startup fixes report font/AutoCAD/Poppler. Inspect stage_errors, pending
tasks and inventoried PDF hashes before actual page review. Never infer approval.

For the complete interpreted HVAC package using the upstream writer, follow
docs/air/INTEGRATED_HVAC_REPLAY.md. Regenerate the exact-plan requirements inventory,
preserve original review settings and inspect every stage/error. Source-centreline
friction is not installed pressure or fan duty. `review_required` remains incomplete.

For a reviewed single-system HVAC plan, use `python -m bsa.hvac_package <plan.json> --out runs/<new-package> --font <installed-font.ttf> --autocad <accoreconsole.exe>` as described in docs/air/HVAC_PACKAGE.md. It composes calculation/drawing execution, dependency diagnosis, a pending delivery review, and numerical HTML/PDF reporting. Read package.json and diagnosis.json to resolve failures. Exit 2 and design_accepted=false retain outstanding acceptance. This command needs an interpreted plan, not just a raw brief. Render and inspect the actual generated PDFs, and complete source/ADPI/physical/regulatory review before presenting submission-ready work. Do not reuse private coursework assumptions for another assignment.

For nominal-width planar obstacle screening in an HVAC package, use --plan-clearance with the inherited native-task/obstacle/coverage settings in docs/air/DUCT_PLAN_CLEARANCE.md. This reviews the same saved native sheet and sizing result. Replacement geometry is forbidden. Keep open outlines, missing walls, outer-envelope/fitting dimensions and elevations in coverage. A clear tested projection stays review_required and cannot replace finite 3D clash, installation, code or full delivery acceptance.

For repeated HVAC studies, use the independent public example at examples/hvac-package/README.md to understand the input contracts, then derive each real project from its own sources. `hvac_package` accepts `--terminal-review` for inherited saved-native connection checks and `--adpi-settings` for a pinned criterion document and applicability facts. Configuring these stages retains their results and errors in the package index. Generating a report does not clear pending/inapplicable ADPI. Read docs/air/HVAC_PACKAGE.md and docs/air/ADPI_BASIS.md before selecting criteria. Allocation `references` binds actual source-document bytes to the workflow. A source string alone cannot detect document changes.

## Repeat a study or handle changed methods

For repeat runs of a reviewed HVAC project, use bsa.hvac_project create to pin
the verified requirements inventory with --requirements-result when available.
The package reuses exact-plan binding before execution. Omission does not
establish requirements coverage. Also pin
the configuration in the explicitly host-selected project workspace. Keep the
same BSA_PROJECT_ROOT during creation and replay. Absent selection rejects an
external configuration. General method files remain pinned in the tool repository.
Use this wrapper to pin
the plan, discovered sources and selected package reviews, then run the saved
configuration with explicit host font/AutoCAD arguments. Read docs/air/HVAC_PROJECT.md.
Changed or omitted source inputs reject. Do not edit hashes merely to accept an
unreviewed change. Reuse hvac_package evidence and preserve every original
engineering requirement. One-command settings replay is not raw-brief design
automation or delivery acceptance.

hvac_project configurations also pin the complete own-package/fixed-Python-worker/
JSON-contract source set. Old partial inventories or software changes require a
reviewed new configuration. Do not silently repair old hashes or receipts. The
post-run set/byte check suppresses a receipt on mid-run method additions as well
as changes. This is not a third-party environment lock or proof all methods execute.

When an interpreted HVAC project's pinned configuration is stale after tool
changes, use bsa.hvac_refresh per docs/air/HVAC_REFRESH.md. Inspect drift first. Changed project data require source review, while unchanged project inputs may
prepare a new requirements inventory and configuration. Keep the same explicit
host BSA_PROJECT_ROOT, old configs/runs and all input gaps. Verify preparation,
then execute the full package and inspect actual outputs. Never patch old hashes
or transfer old engineering/visual acceptance just to make a replay pass.
