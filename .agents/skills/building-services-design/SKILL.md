---
name: building-services-design
description: Orchestrate building services assignments from a brief and source drawings to editable CAD/BIM, calculations, simulation and verified deliverables. Use for MEP project execution across electrical, HVAC, lighting and plumbing.
---

# building-services-design

Use typed BSA MCP tools for repeatable engineering work. Use the equivalent CLI or the installed
host's documented API when a connector lacks an operation. For a recurring gap, add a scoped
BSA module with a typed MCP entry and a native readback test. Reserve computer use for a
visual check or a host step that requires a person. Record any such step in acceptance evidence.

Use `bsa coordination list` to find the task, project inputs, CLI and MCP entry.
Use `bsa coordination providers` for the installed analysis and exchange providers.
The [coordination guide](../../../docs/workflow/COORDINATION_TOOLS.md) includes
source-backed examples, native file checks and the supported scope of each task.

For paired heat pumps on an aligned shared-air floor, use the [project evidence and limits](../../../docs/workflow/SHARED_AIR.md#paired-outdoor-units).
Preserve coil and heater limits, failed simulations and the original weather.
Review the limiting operating steps, occupied conditions, pipe interfaces,
simultaneous window levels and gravity outlets on both issues.

For an aligned IFC floor with a shared air brief, use `bsa_design_plant` and
`bsa_issue_plant`. Include the project EPW as `weather` for annual control and
branch revisions. Preserve holds, compare failed options and replay the delivered
files with `bsa_review_plant`. See [shared air](../../../docs/workflow/SHARED_AIR.md)
for evidence, operating assumptions and the boundary of this workflow.
For a sealed shared issue from `bsa_deliver_hvac`, use
`bsa_check_shared_measurements` with the retained manifest digest for the
station map and again with the map and original synchronized CSV for review.
Keep observations external. A numerical pass alone cannot verify site conditions.

When a model library is available, use `bsa_extract_model_case` with a stable
project key across revisions and disciplines. Search other projects with
`bsa_find_model_cases` before proposing room layouts. Inspect the source room,
terminal and port evidence with `bsa_inspect_model_case`. Preserve attribution
and report empty matches. Recalculate flows, geometry and access for the new
building. [Case retrieval and checks](../../../benchmarks/model-cases/README.md)

For two-outlet bays use `scope="layout"` for screened placement geometry and
`scope="reviewed"` for rooms whose source air design review can be replayed.
Keep these scopes separate. The office issuer searches the project's
`library/` when present. For other supported bays, supply the library and
stable project key to `bsa_plan_native_floor_branches`. Respect a fixed
placement. Review rejected alternatives and compare saved lengths and duties
before claiming an improvement. Never transfer the source airflow or pressure.

Use `bsa coordination terminal-product` for saved GRD selections, `lighting-sheet` for a two-page English DIALux room summary, and `fan-curves` for the TCF M300 native vector chart. The installed source also provides view packing, callout placement and CAD schedule editing. Match the page, unit and calculation surface before carrying any value into a project issue.

For a supply-duct plan or revision, trace flow from the source to each specified
outlet before placing airflow labels. Split the run at each takeoff. For a
single-source tree with specified terminal duties and no other flow paths,
the section flow is the sum of the downstream duties. Put the source total
at the equipment outlet or identify it explicitly in the schedule. Attach a
section label to the intended run with a clear leader or unambiguous placement.
When duties or topology change, recompute the affected sections. Preserve
missing flow inputs and review the saved drawing using mep-delivery-check.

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
scenarios separate; do not infer installed length, full fan duty or ADPI approval.

For an existing verified native HVAC workflow, use bsa.vav_schedule run/verify
per docs/air/VAV_SCHEDULE.md to deliver a bounded group connection table. Reconstruct
native membership/endpoints and inherited maximum/minimum flows; require actual
DWG reopen and actual PDF inspection. Straight XY lengths remain lower bounds,
not installed flex length or product/ADPI/regulatory acceptance.

For a straight single-source supply tree, run
`bsa delivery verify-duct-flow-labels SAVED.dxf SOURCE.json BINDING.json`
or call MCP `bsa_verify_duct_flow_labels` using the final native readback,
the adopted topology and the saved handles.
See docs/cad/DUCT_SHEET.md for the input format. Review each failed or pending
label before issuing the sheet; after a correction, reopen the new DWG and
check its new export. Keep the earlier receipt with the earlier drawing.

After a fresh HVAC execution, use docs/workflow/COURSEWORK_SCOPE.md to review the actual
preliminary load and per-terminal turndown independently. Record examined
subrequirements in a separate source-bound delivery review, identifying the host
AI reviewer and assumptions. Preserve every original quote and other obligations;
do not leave verified arithmetic perpetually pending merely because ADPI or
installation requires different evidence. A scoped manual review never rewrites
workflow execution or clears downstream prerequisites.

For local Codex startup use docs/platform/CODEX_LOCAL_SETUP.md. Keep development data
in repository runs and coursework in the explicitly selected host project.
Use explicit --refresh for changed host runtime paths; preserve user controls
and unspecified runtimes, then repeat actual startup/task checks. Do not edit
old backups or rehash engineering receipts for a changed engine.
A configured/listed tool is not an accepted engineering capability. Do not
change global trust/approval settings or restart user applications for setup.

For tagged source-native delivery with an existing verified schedule, use
bsa_run_tagged_network_delivery then bsa_inspect_tagged_network_delivery per
docs/workflow/MCP_TAGGED_NETWORK_DELIVERY.md. Render and inspect the exact returned PDF;
source/native/tag consistency never clears full engineering acceptance.

For per-outlet pressure gaps use the run/inspect pressure-ledger tools then
bounded gap/outlet reads per docs/workflow/MCP_PRESSURE_LEDGER.md. Bind inspected hashes,
retain signed/null values and global gaps, and never rank hydraulic criticality
from affected-outlet coverage. No complete fan duty follows from partial sums.

For composed source-native delivery through an AI client, use
bsa_run_native_network_delivery then bsa_inspect_native_network_delivery per
docs/workflow/MCP_SOURCE_NETWORK_DELIVERY.md. AutoCAD comes only from host startup.
Use the returned PDF project_path with existing source-page rendering, bind
its SHA and actually inspect the page; preserve engineering pending states.

For already verified source-native network analysis, source_network_delivery
composes projection, automatic review layout and real native DWG/PDF delivery
per docs/air/SOURCE_NETWORK_DELIVERY.md. Use the explicit host project/runtime,
independently verify original native contours and saved PDF scale, then inspect
the actual page. Preserve separate visual and complete engineering acceptance.

For fitting details after inspection, use bsa_list_native_fitting_requests and
bsa_read_native_fitting_request per docs/workflow/MCP_FITTING_REQUESTS.md. Bind the exact
record SHA and full directed path; these saved-byte reads do not refresh source
or native/physical verification. Preserve null coefficients and missing evidence.

For an already source-bound native network, use the four native-network MCP
run/inspect tools per docs/workflow/MCP_NATIVE_NETWORK.md. Inspect source/native ancestry
and the actual saved record; retain all missing losses, construction assumptions
and incomplete fan/design acceptance. This does not interpret arbitrary briefs.

For unequal source tees after a verified elbow selection, use source_tee_candidates
per docs/air/SOURCE_TEE_CANDIDATES.md with explicit construction/method choices. Keep
both-end blocked nodes and unattempted multi-branch obligations. Local native
assemblies do not repair/trim/accept the original network until a verified merge.

For a selected source elbow backbone with failed native clash evidence, use
bsa.duct_coordination_diagnosis per docs/bim/DUCT_COORDINATION_DIAGNOSIS.md. Inspect
unique pairs and unresolved source-node actions; linked contacts and source
adjacency never automatically waive raw failures or prove installation fit.

For source-backed equal-section elbows with explicit alternative radii, use
bsa.elbow_radius_selection per docs/air/ELBOW_RADIUS_SELECTION.md. Preserve original
candidates/source constraints, verify native outputs and run separate coordination.
No feasible radius combination means no authoring; geometric fit is not installation approval.

For full interpreted HVAC execution through MCP, use bsa_prepare_hvac_project,
bsa_run_hvac_project and bsa_inspect_hvac_project per docs/workflow/MCP_HVAC_PROJECT.md.
Host startup fixes report font/AutoCAD/Poppler. Inspect stage_errors, pending
tasks and inventoried PDF hashes before actual page review; never infer approval.


For the complete interpreted HVAC package using the upstream writer, follow
docs/air/INTEGRATED_HVAC_REPLAY.md. Regenerate the exact-plan requirements inventory,
preserve original review settings and inspect every stage/error. Source-centreline
friction is not installed pressure or fan duty; review_required remains incomplete.


For a broad source requirement with related existing calculations, explicitly
declare supporting_tasks per docs/workflow/SUPPORTING_REQUIREMENT_EVIDENCE.md. Retain its
full original quote, primary task and review gates; inspect each supporting scope.
Supporting evidence never clears primary/manual/engineering acceptance.


Preserve source_plan path/hash in new workflow receipts. The original declared
writer chooses verification; changing recorded writer/status must not skip it.
Do not patch historical receipts to satisfy this newer check.

For an existing duct_schedule -> duct_sheet -> duct_sheet_native plan, select
writer=uc4n on the sheet task per docs/cad/AUTOCAD_WORKFLOW_PROVIDER.md. Preserve all
requirements/gaps and original producers; verify full workflow and separately
inspect native plot. Pending rules/manual tasks remain pending.


Use shared `bsa autocad-source run/verify` and `bsa autocad-sheet run/verify`
per docs/workflow/PROJECT_CLI.md for host CLI access to the proven AutoCAD adapters.
The standalone module commands remain available; this adds no new design engine.

For source-bound duct table/flow-arrow writing, use bsa.autocad_schedule per
docs/cad/AUTOCAD_SCHEDULE_PROVIDER.md. Supply reviewed bindings and fresh outputs;
verify numeric/source replay, native reopening and separate actual plot inspection.
Do not treat the scoped writer comparison as general layout or full engineering approval.


For current AutoCAD-first real source intake, use bsa.autocad_source per
docs/cad/AUTOCAD_SOURCE_PROVIDER.md with explicit host BSA_PROJECT_ROOT and
AutoCAD executable. Reuse the exact clean upstream backend and verify the
result. Header units are not physical scale; keep block/viewport/visual and
engineering gaps. The blocked dcc framework is not the selected native route.

For long host validation, retain bsa.check_runner receipts per docs/workflow/DURABLE_CHECKS.md.
Inspect actual process/session for live state; verify terminal evidence after
completion. Test success is separate from engineering acceptance, skipped checks
and domain runtime/source verification. Never rehash old receipts to clear drift.

For ready pump and circular-fan selection failures with explicit sourced catalogues, use
bsa_run_recovery / bsa_verify_recovery per docs/workflow/RECOVERY_CONTROLLER.md. Declare
original electrical consumers where applicable. Inspect final diagnosis and
engineering actions; no-feasible/unknown candidates stop and review stays open.
Fan actions retain catalogue mechanical gates and cannot use pump electrical_task.
Inspect the actual final revised run even when fan selection fails.
The controller does not invent candidates or repair arbitrary tasks.

For recorded PDF output, use bsa_render_artifact_page after bsa_artifact_index
per docs/workflow/MCP_ARTIFACTS.md. Actually inspect every required page, retain
workflow/PDF/image hashes and separate scoped observations. A rendered image
does not establish native reopening, print scale or full design acceptance.


For MCP delivery review, use bsa_delivery_template and bsa_assess_delivery per
docs/workflow/MCP_DELIVERY.md. Read the artifact index requirement/evidence matrix and
actual saved artifacts first. Save explicit observations in a fresh review;
unexamined obligations stay pending. Never treat one Boolean flag or a reviewer
assertion as whole-requirement engineering approval.


Inspect saved results with bsa_artifact_index and bsa_read_artifact per
docs/workflow/MCP_ARTIFACTS.md. Bind reads to the returned workflow hash and exact recorded
path; interpret actual calculations/model content and preserve pending reviews.
Byte integrity does not establish native geometry or engineering acceptance.

For MCP pump iteration, inspect actual recovery_schedule.ready_tasks and original
task kinds, then use bsa_recover_pump_catalogue / bsa_verify_pump_recovery per
bsa://recovery-guide / docs/workflow/MCP_PUMP_RECOVERY.md. Supply sourced candidates and,
when required, the exact original electrical consumer. Keep original targets,
hardware, sources and failed evidence; no feasible candidate means no new plan.

For a filesystem-independent MCP client, use bsa_reference_catalogue and its
returned immutable resource URIs per bsa://reference-guide / docs/platform/REFERENCE_LIBRARY.md.
Retain commit/path/SHA citations. Read adapter scope and validate new project
inputs; synthetic reference values are never measured facts or code applicability.

For a local MCP-capable host, use the existing engineering tools exposed
by bsa.mcp_server per docs/platform/MCP_SERVER.md. Fix BSA_PROJECT_ROOT and native runtime
paths at process startup; calls cannot choose executables or change roots. Read
source issues, save fresh declarative JSON only, fill exact interpretation and
verify actual results. Protocol success and listed tools do not imply acceptance.
For PDF diagrams/tables through MCP, use bsa_render_source_page with a host-startup
--pdftoppm path per docs/workflow/MCP_SOURCE_PAGE.md. Actually inspect returned images;
page rendering does not clear extraction review or establish physical scale.
Request original/higher-detail evidence when dimensions are unreadable.
For explicit literal transcription after actual page inspection, use
bsa_prepare_visual_transcription and bsa_review_source_plan per
docs/workflow/VISUAL_TRANSCRIPTION.md. Account for every page with saved render receipts,
do not invent OCR confidence/physical dimensions, and supply actual inspection
notes for all issues. Unreviewed source cannot prepare an engineering template;
reviewed source still retains all interpretation gaps and engineering requirements.

For a ready failed pump with several explicitly supplied sourced curves, use
bsa.pump_catalogue_iteration per docs/water/PUMP_CATALOGUE_ITERATION.md. It compares on
the unchanged hydraulic network/targets and replays the preferred passing curve
through the full original plan. No feasible candidate means no new plan/replay.
Preserve actual manufacturer/motor/NPSH/regulatory applicability gaps; hydraulic
preference ranking is not product approval or electrical-aware optimization.
When original downstream steady electrical constraints must affect selection,
explicitly pass --electrical-task with that original pump_electrical task ID,
per docs/power/PUMP_ELECTRICAL_CATALOGUE.md. Keep motor/NPSH/protection/full-code gaps.
Preferred missing efficiency blocks fallback; never invent an efficiency or
relax original electrical ratings. Verify source-replayed screening and final run.

For a ready failed pump_operating_point with an explicit sourced replacement
curve, reuse bsa.catalogue_iteration --curve per docs/water/PUMP_CURVE_ITERATION.md.
Preserve all original inputs, requirements, electrical baseline and targets;
verify the fresh full-plan run. This is not autonomous catalogue discovery or
motor/NPSH/product acceptance. Inadequate replacements retain blocked consumers.

Use the shared bsa project-start/handoff/handoff-verify CLI in docs/workflow/PROJECT_CLI.md
for source intake and host-reviewed execution. Read effective_plan and inspect
all source/extraction issues before writing the exact engineering-handoff review;
the intake work-review template is a different contract. Keep pending status and
ordinary gaps; verification is evidence correspondence, not design approval.
Generate the exact review with bsa handoff-template EFFECTIVE_PLAN --out a fresh
sibling JSON; then explicitly fill every binding, acceptance and note from source
inspection. Blank templates cannot execute and do not clear ordinary input gaps.
For surface or IFC room recognition, use BSA's packaged MOOSAS provider. Select
the provider with --module-provider when replacing a workflow step. The default
HVAC Setup installs its geometry dependencies. Supply --moosas-upstream and
--moosas-deps together only for a comparison with a separate source checkout.
Do not infer annual performance from matching spatial/thermal inputs: current
annual attempts can fail OpenStudio import under host Application Control.

When an interpreted HVAC project's pinned configuration is stale after tool
changes, use bsa.hvac_refresh per docs/air/HVAC_REFRESH.md. Inspect drift first;
changed project data require source review, while unchanged project inputs may
prepare a new requirements inventory and configuration. Keep the same explicit
host BSA_PROJECT_ROOT, old configs/runs and all input gaps. Verify preparation,
then execute the full package and inspect actual outputs. Never patch old hashes
or transfer old engineering/visual acceptance just to make a replay pass.

For source-to-execution handoff after actual host interpretation, route through
mep-requirements and bsa.engineering_handoff (docs/workflow/ENGINEERING_HANDOFF.md). Supply
explicit existing-adapter tasks and complete source requirement bindings. It
pins parameters, rebuilds requirements, executes and diagnoses; ordinary input
gaps and manual review remain blocking. Verify the result. The authored public
cross-discipline case is not an arbitrary-brief interpreter or integrated design.

For a ready failed circular_fan_selection with no selected candidate and an
explicit host-supplied revised source catalogue, use bsa.catalogue_iteration
and bsa.catalogue_iteration_verify per docs/workflow/CATALOGUE_ITERATION.md. Keep the
catalogue inside the original plan input tree and use a fresh sibling plan/run.
This reproduces the old failure, changes only catalogue identity and rebuilds
requirements before full execution. Do not invent product curves, relax targets
or accept manual review. Other recovery task kinds require their own adapters.

Use workflow_status recovery_schedule for conditional cross-discipline recovery
waves (docs/workflow/RECOVERY_SCHEDULE.md). Only ready_tasks are current inspection/action
roots; later waves require fresh execution and diagnosis. Preserve the separate
engineering_actions queue even when execution passes or the schedule is empty.
The schedule does not authorise parameter changes or manual acceptance.

For one supported terminal design iteration from an existing verified plan/run,
use bsa.terminal_iteration with explicit search/geometry policies and fresh output
paths; read [the iteration entry](../../../docs/air/TERMINAL_ITERATION.md). It rebuilds
the exact new-plan requirements inventory and preserves unresolved action queues.
It is not a semantic raw-brief solver or an automatic engineering approval.

For source-linked room/terminal workflows, use bsa.spatial_terminal_search with
explicit sampled grids, objective and inherited product choices; read
[automatic terminal search](../../../docs/air/AUTOMATIC_TERMINAL_SEARCH.md).
To continue a studied candidate through the full original workflow, use
bsa.spatial_terminal_candidate_plan and, when justified, an explicit same-room
geometry transfer policy per [candidate plans](../../../docs/air/SPATIAL_TERMINAL_CANDIDATE_PLAN.md).
New geometry assignments remain design choices with original classifications
retained separately. Keep shared system declarations consistent across templates.
Execute into a new run with all original requirements and failure gates; do not
transfer old manual acceptance or infer ADPI/product/installation acceptance.

Keep general tool source/skills/tests in this repository and actual coursework data/runs/deliverables in the user-selected project directory. See docs/workflow/PROJECT_WORKSPACE.md. Use explicit host BSA_PROJECT_ROOT for supported external paths,never a document-selected root. Do not silently fall back to tool-repository coursework outputs when an adapter remains unmigrated. Preserve old runs and source originals.

Use bsa.source-requirements for the common requirements.source-inventory boundary (docs/workflow/REQUIREMENTS_MODULE.md). project_start now creates it only after source validation permits interpretation handoff. Preserve every indexed passage,context disposition,requirement and unresolved input;verify_result rereads source evidence. Inventory completion is not semantic completeness or engineering execution. Use workflow --requirements-result to bind an exact completed inventory before existing tasks execute;regenerate the inventory after plan revisions. Semantic design-input binding remains unfinished.

Host --module-provider TASK=PROVIDER can select bsa.electrical-path-rules or bsa.hvac-water-rules on the corresponding direct rule task without changing the plan. Read docs/power/ELECTRICAL_RULE_PROVIDER.md or docs/networks/RULE_PROVIDER.md. Preserve exact inherited producer/source and host disable checks;cross-domain choices reject. This does not establish a second jurisdiction or interchangeable engine.

Use examples/modular/README.md for the source-only public native-IFC to spatial
exchange to thermal-preparation workflow. module_exchange may inherit an earlier
supported saved-IFC producer via depends_on and a binding-only request template;
replacement IFC sources are forbidden. Actual saved source hashes enter the
materialized request and producer evidence remains pinned. This prepares inputs,
not a completed engineering design or simulation.

For the first executed modular boundary,use bsa.modules with versioned request/
result and common box-space contracts in docs/platform/MODULES.md. Select the trusted
MOOSAS provider and pass upstream/dependency locations as host arguments,never
document commands. Preserve disabled/unavailable/failed results and verify_result
source/artifact checks. Native IfcOpenShell provider switching now matches two
saved-project payloads. Existing workflow module_exchange tasks now support
requires_pass gating,host provider overrides and disabled-provider propagation;
see docs/platform/MODULES.md. module_thermal_project now inherits box geometry through
explicit GUID mapping/orientation into a geometry-free annual template.
annual_energy may depend on that preparation with no replacement project.
Preparation is not simulation;actual inherited native execution and broader
analysis/design consumers remain pending.
Shared extraction is not independent geometry validation;spatial exchange does not complete
the modular multi-discipline goal or establish simulation readiness.

Read docs/ROADMAP.md,docs/workflow/MODULAR_ARCHITECTURE.md and docs/workflow/MOOSAS_MODULE_MAP.md for
the user-authorized modular priority. Keep public contracts/orchestration separate
from application,performance and jurisdiction providers. Prefer direct pinned
MOOSAS geometry/space/exchange/analysis reuse where compatible;preserve existing
verified domain adapters and failed upstream trials. Develop the real exchange
contract/provider vertical slice before more course-specific helpers. Contract
plans do not prove implemented replacement or complete engineering acceptance.

The requested outcome is automatic preparation of complete models,calculations,
analyses and drawings for the user to inspect and use. Report progress against
artifact completeness and verified capability. Do not describe portal submission
as the user's goal or as the missing automation milestone. Authorized course
portal access in this project is for retrieving source material.

For domestic-water or sanitary-drainage demand, route to ../mep-network-analysis/SKILL.md and docs/water/PLUMBING_DEMAND.md. Distinguish supply loading units, independent identical-appliance probability and wastewater DU arithmetic; the available methods do not infer mixed-fixture supply tables. For Hong Kong drainage, also use ../mep-regulations/SKILL.md and docs/water/HK_DRAINAGE.md: workflow drainage_connections checks declared restricted-floor connections, then drainage_stack_demand inherits that exact individual inventory with depends_on and a sourced DU/use basis. Require pass before intended downstream tasks. Unknown full-stack inventory or routing remains pending even if the limited floor check passes. Preserve real survey, separate-pipe/building demand, stack/vent sizing, saved CAD/BIM correspondence and drawing/report requirements; these numerical checks do not complete a plumbing assignment.

For native RVT workflows use ../mep-revit/SKILL.md. It routes installed-host verification, native pipe/fitting inventory, original-request revision checks and workflow gates. Current native creation remains compile-only; preserve connected-system, real analysis, saved-reopen and drawing requirements instead of substituting a synthetic diagnostic report.

For a scoped equal-bore tee assembly, route to ../mep-ifc-authoring/SKILL.md and docs/bim/IFC_TEE_TRIAL.md. Registered workflow kinds tee_assembly and tee_losses provide saved geometry and inherited signed-coefficient diagnostics. They support a sourced rigid placement but do not complete a branched hydraulic design or drawing deliverable. Preserve those remaining assignment requirements explicitly; select other verified tools or implement the missing integration rather than narrowing the brief to the example.

Read the project brief and assignment-specific instructions first. Preserve originals; create a new project and run directory. Do not reuse a previous course's assumptions as measured inputs.
Use ../mep-requirements/SKILL.md for intake. Select ../mep-electrical/SKILL.md for electrical calculations and CAD overlays, ../building-energy/SKILL.md for thermal/energy analysis, ../mep-ifc-authoring/SKILL.md for supported IFC4 MEP envelopes and topology, ../mep-network-analysis/SKILL.md for circular tree budgets, fixed-speed pump analysis and EPANET static-head water graphs, or ../mep-lighting-analysis/SKILL.md for IES-backed Radiance sensor illuminance. Keep each network pressure/geometry contract distinct. For other domains, inspect available tool capabilities and define explicit domain acceptance before authoring; absent tools are an implementation gap, not a successful design.
Maintain a common space/equipment/system/circuit identity across geometry, analysis and reports. Capture units, reference coordinate system, provenance, assumptions, applicable code editions and exact clauses/tables. Never combine incompatible code editions silently.

For jurisdiction requirements use ../mep-regulations/SKILL.md. Hong Kong is the first implemented region, with separately pinned electrical voltage-drop, office lighting LPD, supported HVAC design-condition and air-conditioning water-piping modules. Record scope/edition decisions and official-source evidence; do not inherit the completed coursework's basis. Use shared-source calculation bindings where supported and explicit requires_pass prerequisites for relevant authoring tasks. Preserve every unimplemented regulatory requirement in the matrix; supported checks cannot establish whole-project compliance.
Iterate design using computed results. Use ../mep-delivery-check/SKILL.md before delivery. Report implemented and verified capabilities separately from pending integrations. The repository provides scoped deterministic adapters around native engineering engines. Select the adapter whose physical assumptions match the assignment; no adapter represents a general MEP solver.

## Tool orchestration

For reviewed diffuser pressure tables,include --terminal-performance with the
source-pinned settings in hvac_package or hvac_project create. The optional stage
inherits the current single terminal lookup and places separate pressure/NC
evidence in the package index. Read docs/air/TERMINAL_PERFORMANCE.md. Preserve source
and acoustic conditions;static and total pressures are separate,NC is not
interpolated,and neither this stage nor its successful execution completes fan
duty or room-noise acceptance. Omitted stages remain omitted.

Before recording scoped numerical acceptance for a saved-native duct schedule,
use bsa.duct_schedule_check as described in docs/air/DUCT_SCHEDULE_CHECK.md when its
source contract matches the project. Reuse the exact native/sheet/schedule ancestry;
retain original requirements and physical/source/chart-reading gaps. Algebra and
candidate-ranking success may support only the examined numerical subrequirement,
not original complete sizing or drawing acceptance.

For repeat runs of a reviewed HVAC project, use bsa.hvac_project create to pin
the verified requirements inventory with --requirements-result when available.
The package reuses exact-plan binding before execution; omission does not
establish requirements coverage. Also pin
the configuration in the explicitly host-selected project workspace. Keep the
same BSA_PROJECT_ROOT during creation and replay; absent selection rejects an
external configuration. General method files remain pinned in the tool repository.
Use this wrapper to pin
the plan, discovered sources and selected package reviews, then run the saved
configuration with explicit host font/AutoCAD arguments. Read docs/air/HVAC_PROJECT.md.
Changed or omitted source inputs reject; do not edit hashes merely to accept an
unreviewed change. Reuse hvac_package evidence and preserve every original
engineering requirement. One-command settings replay is not raw-brief design
automation or delivery acceptance.

For a reviewed single-source HVAC package that needs whole-tree path coverage,
pass --system-paths-native-task with the exact declared duct_sheet_native task ID
to bsa.hvac_package. It executes the new native workflow first,then runs the
source-bound nominal path postprocessor and includes its report/errors in the
package. Read docs/air/HVAC_PACKAGE.md. Omitted checks are not passed;review failures
remain explicit. The stage retains full pressure/fan/physical acceptance pending.

After a completed passing native-sheet workflow,use bsa.duct_system_paths with
the exact source plan,workflow,native task and a new output directory to inspect
the entire original supply tree. Read docs/air/DUCT_SYSTEM_PATHS.md. Preserve every
original requirement and leaf boundary;do not infer downstream diffuser/flexible
connections. Its untrimmed source-centreline friction baseline is not a physical
straight loss,complete pressure bound or fan duty. Keep parallel paths separate
and retain unresolved finite fittings,trim,products,boundaries and acceptance.

For pending duct_fitting_data,read the source-bound diagnosis action's
engineering_data_requests and data-requests.json (docs/air/DUCT_FITTING_DATA.md).
Preserve every native path,its saved construction/source classification and
available reference pressures. Keep original upstream assignment requirements
and states distinct from current local affected-task links: the original context
does not mean all requirements depend on that fitting or are now accepted.
Resolve actual source/support/physical-review needs,then execute a new study;
never invent coefficients/products or replace pending acceptance with a queue.

Before applying a fitting example to a real supply layout, run
bsa.duct_junction_review on the exact passing native-sheet workflow, or include
--junction-review-native-task in the HVAC package. See docs/air/DUCT_JUNCTION_REVIEW.md.
Use its source-bound node incidents, nominal sizes, angles and centreline lengths
to identify unequal tees, bends, transitions and multi-branch gaps. These are
connection requirements, not manufactured fitting dimensions or available trim
lengths. Preserve missing end stations, installation roll/elevation, products and
loss data. Do not replace unequal branches with the equal-section tee fixture.

For nominal-width planar obstacle screening in an HVAC package, use --plan-clearance with the inherited native-task/obstacle/coverage settings in docs/air/DUCT_PLAN_CLEARANCE.md. This reviews the same saved native sheet and sizing result; replacement geometry is forbidden. Keep open outlines, missing walls, outer-envelope/fitting dimensions and elevations in coverage. A clear tested projection stays review_required and cannot replace finite3D clash, installation, code or full delivery acceptance.

For repeated HVAC studies, use the independent public example at examples/hvac-package/README.md to understand the input contracts, then derive each real project from its own sources. `hvac_package` accepts `--terminal-review` for inherited saved-native connection checks and `--adpi-settings` for a pinned criterion document and applicability facts. Configuring these stages retains their results and errors in the package index; generating a report does not clear pending/inapplicable ADPI. Read docs/air/HVAC_PACKAGE.md and docs/air/ADPI_BASIS.md before selecting criteria. Allocation `references` binds actual source-document bytes to the workflow; a source string alone cannot detect document changes.

hvac_project configurations also pin the complete own-package/fixed-Python-worker/
JSON-contract source set. Old partial inventories or software changes require a
reviewed new configuration;do not silently repair old hashes or receipts. The
post-run set/byte check suppresses a receipt on mid-run method additions as well
as changes. This is not a third-party environment lock or proof all methods execute.
For real briefs,keep mandatory coursework outputs separate from optional research
and the full reusable-agent capability backlog. Preserve every original requirement
and additional user-selected jurisdiction checks. A preliminary single-line task
does not implicitly require complete3Dinstallation authoring;it still needs its
actual source,calculation,ADPI,diagram and scoped regulatory evidence.

When classroom material supplies a historical handbook table, retain its cited edition, load range, diffuser category and installation conditions together. Do not silently substitute a newer table. Distinguish rule-of-thumb total cooling times approximate SHF from verified room sensible load. For L, distinguish an actual wall or aligned opposing jet from a Voronoi boundary toward an offset terminal; unresolved interactions remain pending. An alignment change requires fresh allocation, maximum/minimum lookup in every affected direction, containment and downstream connection/sizing checks. Retain unselected trials rather than moving terminals merely to clear an interval.

For a reviewed single-system HVAC plan, use `python -m bsa.hvac_package <plan.json> --out runs/<new-package> --font <installed-font.ttf> --autocad <accoreconsole.exe>` as described in docs/air/HVAC_PACKAGE.md. It composes calculation/drawing execution, dependency diagnosis, a pending delivery review, and numerical HTML/PDF reporting. Read package.json and diagnosis.json to resolve failures; exit 2 and design_accepted=false retain outstanding acceptance. This command needs an interpreted plan, not just a raw brief. Render and inspect the actual generated PDFs, and complete source/ADPI/physical/regulatory review before presenting submission-ready work. Do not reuse private coursework assumptions for another assignment.

For HVAC coursework, use `mep-network-analysis` to build a source-classified `air_allocation` producer, then `terminal_throw` and `duct_schedule` consumers with `depends_on` on that producer. Omit duplicate consumer flow/turndown inputs; explicit terminal membership binds the supply tree. Duct sections may screen sourced candidate dimensions, retaining failures. Read docs/air/AIR_ALLOCATION.md and docs/air/DUCT_SCHEDULE.md for the actual contracts. For an existing single-line sheet, docs/cad/DUCT_SHEET.md provides source/centreline/TEXT-bound schedule updates; chain `duct_sheet_native` to that producer for fresh AutoCAD save/reopen/scaled plotting. Actual plotted-page review remains separate from machine execution. Keep requirements for original sources, ADPI, routing, jurisdiction rules and final CAD/report acceptance alongside calculations; successful numerical tasks do not accept those requirements.

For source-native TCF graph research, workflow tcf_fan_research inherits a rectangular native producer and takes pdf/extraction/basis. The Setup profile supplies the vector reader and calibration. Require sourced inlet pressure/speed, native source speed order and all artifact checks. Numerical endpoint success cannot clear this research-only pending task or downstream acceptance; use diagnosis actions to preserve unresolved source/manufacturer/installation/hardware requirements. Read docs/air/RECTANGULAR_FAN.md.

Use diagnosis.json `actions` as a source-bound, deduplicated recovery queue. Each root includes its recorded scope, evidence, input blockers, affected tasks and full affected requirement records. Resolve actual source/runtime/adapter issues, then execute a new run; this queue does not infer engineering causes, select repairs, resume tasks or approve requirements. Keep independent manual-review roots visible. Add --review <new-file-outside-run.json> to the unified workflow command to prepare the pending full-requirement review in the same invocation.

For one invocation of an already reviewed plan, use `python -m bsa.cli workflow <plan.json> --out runs/<new-run>` with explicit engine flags as needed. This reuses the existing executor and source-bound dependency diagnosis, saving `workflow.json`, `index.html` and `diagnosis.json`. Read the diagnosis before recovery. It does not interpret a raw brief, auto-repair tasks or replace delivery review; retain missing-engine/manual-review exit 2 and design acceptance false.

For bounded site drainage preparation, read docs/water/SWMM_TRIAL.md. Workflow kind drainage_input takes a source-linked project and emits editable SWMM input only. Use examples/drainage-preparation/plan.json as a synthetic planning example: native hydraulic simulation and engineering review are separate unresolved requirements. SWMM's native DLL is currently blocked by host policy; do not substitute preparation_pass for continuity, capacity, surcharge or Hong Kong compliance. Building sanitary-stack, vent and fixture-loading design remain unsupported by this adapter.
Use docs/workflow/WORKFLOWS.md and the `bsa.workflow` module to execute the source-linked plan. Supply engine paths explicitly through CLI arguments, never executable commands from a requirement document. Tasks may use only registered adapters. Review workflow.json for every task's narrow execution scope and pending requirement acceptance; aggregate tool success is not full design approval. Missing engines remain pending rather than being simulated by fabricated results.

Record delivery reviews separately using docs/workflow/DELIVERY_REVIEW.md and `bsa.delivery`. Pin the exact source plan/run report, preserve every requirement and attach actual artifact/image hashes. The host agent may record observations after inspecting evidence; absent data remains pending. A complete review record is not automatic proof of semantic engineering completeness or professional acceptance.

When execution leaves failed or pending tasks, run `python -m bsa.workflow_status <plan.json> <run-directory>` before planning recovery. It verifies source/run correspondence and artifact integrity, maps requirements to evidence, and traces declared dependencies to upstream action tasks. Inspect each root task's recorded scope and actual evidence; the dependency graph does not diagnose an engineering cause. Fix the source, adapter or missing runtime as supported by that evidence, then execute into a new run directory while preserving failed attempts. An exit code of 2 with valid JSON means execution remains unresolved; an error without JSON means the evidence could not be validated. Do not treat the command as a resume operation or edit recorded statuses to clear blockers. Passing tasks still need complete requirement review.


For saved circulation pump iteration, follow docs/water/SELECTED_PUMP_IFC.md: water_coordination â†’ circulation_pump_design â†’ selected_pump_ifc â†’ ifc_circulation_checks and ids_check. Read ../mep-network-analysis/SKILL.md for the catalogue and hydraulic contract. Inherited model/selection inputs cannot be replaced. This chain updates curve properties, not manufacturer pump geometry. Keep physical clash checks and native drawing/plot review as separate required tasks when the brief calls for drawings; the synthetic runner alone is not a full assignment deliverable.

Before implementing a missing capability, consult docs/REUSE_SURVEY.md and test an appropriate pinned upstream CLI/library/MCP. Reuse the existing engine and add only necessary provenance/binding/workflow glue. Record actual execution and licensing separately from advertised capability. OSE/FreeCAD's native Part import was blocked by host application control (docs/cad/OSE_FREECAD_TRIAL.md); do not route production fitting work to that unexecuted probe or bypass host policy.


For inspecting an existing IFC inventory or adding source-backed text metadata to an existing pump, use ../mep-ifc-mcp/SKILL.md. Its isolated official server has executed query/property evidence; inventory is workflow kind ifc_query with an explicitly supplied isolated runtime; source-bound pump text editing is workflow kind ifc_metadata and revised models require fresh downstream checks. Route physical modeling, calculations and drawings to existing domain adapters. The local 0.9.0 geometry kernel is blocked by application control, so advertised MCP plotting must not be selected as an available delivery path.

When requirements include cable-product bend constraints, route to mep-electrical and docs/power/CABLE_BEND_LIMITS.md. Schedule three_phase_bend_limits on the intended numerical producer and exact saved IFC/binding/basis, then require its pass before drawing. Product/source/installed-or-pulling identity, diameter and radius datum must be explicit; unknowns remain pending. Do not substitute geometry validity or numerical convergence for product selection, source interpretation or complete regional acceptance.

When electrical geometry must coordinate with building/MEP obstacles, use docs/power/CABLE_COORDINATION.md and three_phase_coordination as a same-model prerequisite before drawing. Preserve native solid/clearance and coverage failures; the earlier ideal-node shared-end fixture fails without a real sourced interface and must not receive an invented waiver. Generic source-box staging is available through ifc_obstacles, with a deliberate new IFC revision/binding/fresh study. Declared 30 mm demo targets are not code limits.

For concept daylight input conversion use docs/lighting/HONEYBEE_SCENE.md and bsa.honeybee_scene with an explicit isolated Honeybee runtime. It rechecks native facade/source and creates saved HBJSON, upward grids and punched Radiance polygons. This is not annual simulation; keep solver_ready=false while site/ground/weather/detailing and validated runtime/recipe are missing. Do not substitute electric-light illuminance or generated sensor files for sDA/ASE/DGP.

Honeybee input conversion is now unified workflow kind honeybee_scene: inherit an earlier concept_facade, supply only basis and explicit CLI --honeybee-python. Reject source/runtime overrides from plan content. Missing runtime stays pending without outputs. Retain original engineering work packages, native producer/source pins and full scene/annual acceptance gaps; conversion pass is not a performance result.

For the pinned Windows FDS benchmark, start with examples/fds/plan.json and
the FDS section of docs/REUSE_SURVEY.md. Use a host-configured --fds-release
with the workflow CLI or MCP. The uniform probe may satisfy the stated point
temperature check at exported precision. Keep project CFD applicability and
design review linked to their own requirements and evidence.

### Issue native room HVAC for review

Use `bsa_deliver_hvac` also for [routed IFC room layouts](../../../docs/workflow/ROUTED_AIR.md#deliver-a-simulated-layout) with thermal loads, fan control and annual simulation. Supply the issue digest in a change order and the manifest digest to the tool. For explicit circuits or layouts without simulation use `bsa_author_air_network` and a separate native readback.

For supported split and shared fallback designs, prefer [`bsa_deliver_hvac`](../../../docs/workflow/COORDINATION_TOOLS.md#deliver-a-room-hvac-design) from the original room inputs through native handoff and fresh readback. Preserve the previous package and its separate manifest digest for revisions. Review every hold before relying on a result.

For a named IFC floor use the supported [room issue workflow](../../../docs/workflow/COORDINATION_TOOLS.md#issue-from-architecture). If the project permits a shared-air alternative, keep the same room scope and loads in one brief. Use `bsa_issue_room_air` with the original IFC, project brief and EPW. A shared issue identifies `bsa_review_plant` as its reviewer. For changes, set `revise_from` to the unchanged prior issue and issue into a new directory. Use the built-in author and readback before considering project code.

Use `bsa_package_hvac` for a [local review copy](../../../docs/workflow/COORDINATION_TOOLS.md#local-hvac-review-package) with a single native model and the formal drawings. Keep the returned digest separately, verify it after copying and carry forward open review items. Leave host journals, scratch models and temporary exports in the working directory.

### Ducted split retrofit

When the project specifies simultaneous operation across levels, use `split.all_storeys` with the complete survey. Review each level's plan and service section plus the combined window results. The optimization gap applies to the retained options. Check exterior support and access above and below the equipment separately.

In the annual report, inspect the cooling capacity and fan heat page and the original engine warnings. Keep UK selection conditions distinct from the gross coil rating. The optional near-rating scenario is sensitivity evidence. It cannot certify an equipment model or savings. See [capacity and airflow checks](../../../docs/workflow/SPLIT_RATING.md).

For surveyed perimeter rooms with a split brief use `bsa_design_room_air` then `bsa_issue_room_air`. The latter requires the project EPW and configured Revit and AutoCAD. Review M-001, M-501, Performance.pdf, services.json and Coordination before handover. Keep the original field-template.json. Use a completed copy and its instrument record with `bsa_check_split_measurements` or `bsa coordination check-split-measurements`. Distinguish the fan operating point, the isothermal reach screen, the annual generic coil model and actual field readings. A proposed condensate air break and outdoor support require site confirmation. Do not infer installed drainage, noise compliance or occupied-zone velocities from design inputs.

For instrument CSV exports, edit a copy of logger-map.json and run `bsa_review_air_log` with the original record, map and issued folder. Verify the channel assignments, calibration and on-site drainage observations. Send the same record and mapping with the resulting readings to `bsa_check_split_measurements`. An unmapped log, manual transcription, incomplete channel or timing exception requires review. See [measurement replay](../../../docs/workflow/SPLIT_MEASUREMENTS.md).
