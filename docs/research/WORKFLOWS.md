# Commands and engineering workflows

[Reuse survey](../REUSE_SURVEY.md)

## Shared project command entry

Gap: the installed bsa CLI omitted existing intake and reviewed engineering
handoff. Reuse project_start.start, engineering_handoff.run/verify and existing
workflow provider parsing rather than adding an agent framework, LLM service or
new engineering engine. No third-party code/dependency is added; upstream engines
retain their existing pins and attribution. Actual positive and disabled-provider
CLI execution is recorded in docs/evidence/project-cli.json.

Engineering interpretation preparation gap: reuse existing workflow.validate_plan,
engineering_handoff schema/generic-gap logic and shared CLI. The old work-review
template has a different contract; do not repurpose it or add another agent
framework. No external dependency/engine/code is added. Source-preserving blank
template rejection and actual replay evidence: docs/evidence/handoff-template.json.

Shared CLI MOOSAS host-runtime gap: reuse workflow.execute module_runtime and
existing isolated moosas.box-space-exchange provider, pinned MOOSAS
dbf4eb6ed955a1ba9d5052ed0e1d4a9f3411a66c (Apache-2.0), and its existing dependency
setup. No new engine/dependency or upstream code copied. Actual native/MOOSAS
spatial and thermal preparation match; disabled/unconfigured consumers block.
Both annual attempts fail host OpenStudio import before simulation. Evidence:
docs/evidence/shared-cli-moosas.json; retain this failure and upstream attribution.

Pump-curve recovery gap: existing circulation_pump_design is an EPANET thermal/
pipe-rule catalogue model, not the single-terminal free-flow pump/IFC/electrical
case. Reuse existing pump.solve/run (fluids1.3.1 pressure engine), full-plan
catalogue_iteration, requirements modules and pump_electrical.read_pump source
reconstruction. Extend the thin orchestrator with task-specific source-context/
report adapters, not a new pump solver or catalogue discovery service. Explicit
replacement curves retain sourced data and original targets. Actual positive/
insufficient coupled trials and26related tests are recorded in
docs/evidence/pump-curve-iteration.json. No dependency/upstream code/regulation
added; existing licenses/attribution apply.

Finite pump-catalogue automation gap: reuse rectangular_fan_selection.candidates
with an explicit trusted pump curve validator, its existing shared screen/ranking
loop, pump.solve/run and the source-preserving full-plan catalogue_iteration.
The separate EPANET circulation-pump model does not match this fixed-terminal
network; no engine rewrite, curve extrapolation or new search objective. No
external dependency or third-party code is added. Actual coupled eligible/
no-feasible trials and31tests: docs/evidence/pump-catalogue-iteration.json.
Manufacturer identity, motor/NPSH and complete engineering remain unresolved.

Pump electrical-aware ranking gap: reuse the exact pump_electrical operating
project projection via an extracted pure helper, existing engine.calculate
steady circuit checks and shared preference screen. Explicitly bind the original
downstream pump_electrical task rather than accepting new ratings/PF/projects.
Add a domain-neutral pending eligibility flag to the existing preference blocker;
missing wire-to-water efficiency is unknown, not assumed. No new solver, rating,
rule or third-party dependency. Actual positive/all-electrical-fail/preferred-
unknown coupled trials, final circuit correspondence and26tests are recorded in
docs/evidence/pump-electrical-catalogue.json. Existing motor/protection/NPSH/full
engineering limitations and upstream attribution remain.

MCP host-access gap: reuse installed official MCP Python SDK1.30.0 (MIT), pin the optional extra and retain its license. Official v1 server/client documentation and release were inspected; v2 exists but is not assumed compatible. Existing IFC/OpenStudio MCP clients do not expose this agent orchestration. Add a thin eight-tool stdio server over existing intake/engineering/verification APIs, fixed host roots/runtimes and an isolated JSON worker after an observed in-process SciPy import stall. No protocol/solver rewrite, native-policy change or new LLM service. Actual client execution, controls and22tests: docs/evidence/mcp-server.json.

MCP source-visual gap: reuse the existing Poppler pdftoppm call in ocr.py,
extract it into a shared renderer without OCR inference, and reuse existing
pypdf7.0.0/Pillow13.0.0 for source/page/image checks. Return standard SDK1.30.0
ImageContent plus metadata through the fixed worker. Installed Poppler26.07.0
help/version and actual executable hash are recorded; no renderer binary,
engine implementation or new OCR service copied. Actual protocol PNG bytes,
visual inspection and23passing/1optional-skipped tests: docs/evidence/mcp-source-page.json.

Visual-source handoff gap: reuse source_page receipts, documents extraction/check_review, workflow_draft, common requirements and engineering template. Automatic OCR sidecars require a machine confidence score; do not fabricate one for host visual transcription. Add an explicit confidence-free host sidecar using the legacy plan slot and retain every page/image/source locator and review gate. Keep system renderer runtime inside receipt replay, not project-source input inventory; existing module workspace rules stay unchanged. Actual11-tool protocol, common inventory and34passing/1optional-skipped tests: docs/evidence/visual-transcription.json. No vision/LLM/OCR engine or dependency added.

MCP input-reference gap: reuse installed Git2.56.0.windows.4 ls-tree/cat-file over immutable local commits plus the existing SDK resource interface. Remote GitHub retrieval would not identify the exact local reference revision; no Git object parser, search/vector service or new dependency is added. Limit to committed docs/contracts/examples/regulation text, retain commit/blob/SHA and separate reusable values from project facts. Actual MCP client obtains five inputs, source-verifies and executes four domains; six targeted tests cover revision/worktree/bounds. Evidence: docs/evidence/reference-library.json.

MCP cross-discipline iteration gap: reuse existing pump_catalogue_iteration.run/verify and its ready-failure/source/ranking/whole-graph gates through the fixed JSON worker. No new solver, objective or repair framework; use actual workflow diagnosis and committed input references, with host-only native runtimes. Actual MCP positive excludes electrical-ineligible curve and reruns eight tasks; no-eligible stops with original evidence intact. Seven targeted tests and exact records: docs/evidence/mcp-pump-recovery.json.

MCP artifact inspection gap: reuse delivery.context, workflow.verify, relative_file and the pinned SDK tool transport. A general filesystem MCP would omit requirement/source correspondence and expose unrecorded files; no new browser, audit engine, solver or dependency added. UTF-8/base64 returns exact bounded recorded bytes; engineering acceptance stays separate. See workflow/MCP_ARTIFACTS.md.

MCP delivery-review gap: reuse bsa.delivery.template/assess, existing source locators, fingerprints, dependency diagnosis and Boolean fact checks via the pinned SDK/fixed worker. A second review engine would duplicate existing gates; add no dependency and preserve all pending requirements and separate engineering acceptance. See workflow/MCP_DELIVERY.md.

Recorded-deliverable visual inspection gap: reuse source_page.run/Poppler and pinned SDK ImageContent, surrounded by existing source-bound delivery audit and workflow/artifact identity. Source-page rendering alone lacks recorded-run linkage. No PDF writer, renderer engine or dependency added. Fresh public native coupled workflow and real client delivery execute; observe actual PNG separately and retain manual/full-engineering gates. See workflow/MCP_ARTIFACTS.md.

Multi-step recovery gap: reuse existing pump_catalogue_iteration.run/verify, workflow_status ready-task diagnosis and source-bound delivery/requirements replay. A generic agent framework would not establish engineering readiness or prevent ungrounded parameter edits; add only a bounded declared-policy controller, no numerical engine or dependency. Each step re-diagnoses the whole graph; unknown/no-feasible data stops without approving review. See workflow/RECOVERY_CONTROLLER.md.

Mixed air/water recovery gap: dispatch existing circular-fan catalogue_iteration.run and catalogue_iteration_verify beside the existing pump handler. Reuse rectangular_fan_selection.mechanical_context for declared secondary source pins. Fan no-selection retains its actual revised failed replay; pump no-selection retains the original run. No solver, candidate parser, ranking engine or dependency added. Physical system coupling and real fan motor/product acceptance remain open. See workflow/RECOVERY_CONTROLLER.md.

Durable test-execution evidence gap: reuse Python standard-library unittest TestResult callbacks and subprocess wait/return code, with direct stdout/stderr log and existing source hashing. A new CI/test framework would not recover an unobserved local terminal result. No engine/dependency/copied upstream implementation added; preserve skips, subtest/class errors, source changes and incomplete worker state. See workflow/DURABLE_CHECKS.md.

IFC replay storage/performance gap: inspect installed IfcOpenShell0.8.5 geometry iterator/HDF5 cache and ShapeBuilder implementations. Profiling identifies schema/EXPRESS workload, so do not adopt a mesh cache as a substitute. Reuse triangulated_face_set for the existing all-triangle elbow mesh; enforce triangle length, preserve exact coordinates/indices, keep full native/schema checks and legacy read support. Actual matched-source comparison and full air workflow: bim/IFC_MESH_STORAGE.md.

AutoCAD-first priority imported from the user side conversation: source-review and pin dcc-mcp-autocad d2acd4859b5a724b6032bd3044684291972a26e2 and U-C4N/Autocad-MCP 6f6a538255ca9f885232e845ac32f10b4433fe3e, both inspected MIT licenses. No installation or native integration claimed. Core Console layout coverage is incomplete in the dcc inspection result; COM guards/dependency ranges still need isolated local tests. Same real DWG task, native reopen/plot/visual acceptance and private-workspace boundary govern adoption. See cad/AUTOCAD_PRIORITY.md and evidence/autocad-reuse-review.json.

Actual AutoCAD same-source trial: dcc-mcp-autocad d2acd4859b5a724b6032bd3044684291972a26e2 installed separately with core0.20.36/server0.20.53, but _core import is host-policy blocked before native calls. Select an independent unmodified U-C4N EzdxfBackend at 6f6a538255ca9f885232e845ac32f10b4433fe3e instead, around the existing trusted native export. No blocked DLL is loaded or security policy changed. Real DWG handle/type/layer and three-layout correspondence executes; native writing/plot acceptance remains open. See cad/AUTOCAD_SOURCE_PROVIDER.md.


AutoCAD schedule writing also reuses the exact MIT U-C4N backend above for bound
TEXT edits and arrow LINE creation. Existing calculation/native engines remain.
Actual same-task comparison, source preservation and native/visual results are
recorded in cad/AUTOCAD_SCHEDULE_PROVIDER.md and its aggregate evidence.


The task-chain writer bridge reuses autocad_schedule, its exact pinned MIT backend,
existing numerical replay and duct_sheet_native. Only source/producer binding and
selection glue are added. Actual full-plan/native/visual evidence is recorded in
cad/AUTOCAD_WORKFLOW_PROVIDER.md; no additional engine/dependency is introduced.


Supporting requirement evidence reuses the existing workflow/source inventory,
HTML links and delivery path/hash audit. The actual gap was related-artifact
discovery beside a broad primary requirement, not a missing engineering solver.
No new upstream dependency is needed; see workflow/SUPPORTING_REQUIREMENT_EVIDENCE.md.


Integrated HVAC replay uses the existing hvac_project/package, duct_system_paths,
junction/terminal/ADPI reviews and ReportLab report flow with the pinned upstream
writer. The gap was whole-package executed interoperability, not another engine.
Fresh native and full report visual evidence is recorded in air/INTEGRATED_HVAC_REPLAY.md.


MCP HVAC project access wraps existing hvac_project/package and source-bound
workflow checks through the already pinned official SDK1.30.0. Existing source
page PNG delivery is reused for package PDFs. Public SDK list_tools/call_tool
interfaces add strict top-level argument rejection without modifying upstream.
The gap is AI-client whole-package access, not an engineering solver.


Coupled elbow radius choices use existing source/native elbow compilation plus
SciPy1.18.1 optimize.milp (embedded HiGHS1.12.0), already installed/pinned through
the tee extra. Existing pump/tee catalogue glue does not solve both-end radius
constraints; a thin binary-choice adapter avoids rebuilding an optimizer. Official
SciPy MILP documentation was checked. Actual positive/infeasible/native/tamper
results and retained failed coordination are in air/ELBOW_RADIUS_SELECTION.md.


Source coordination diagnosis reuses existing radius/native replay, clash.inspect
and actual IFC port ownership plus source junction incidents. The actual gap is
a deduplicated source-node work list, not another collision/geometry engine.
The existing tee-transition composer is only a candidate building block for
unfinished nodes; no source-node authoring integration is claimed. See
bim/DUCT_COORDINATION_DIAGNOSIS.md for executed/negative evidence and retained failures.


Source tee compilation reuses the existing tee/centred-transition composer and
source fit assessor. The pinned ShapeBuilder MEP length helper was executed and
its one-dimension station convention did not match some explicit source inputs.
A separately declared source-station path uses official ShapeBuilder.faceted_brep,
not a replacement kernel; legacy mismatch rejection and independent material,
bore, geometry and schema checks remain. Both-end budget/source-ray glue fills
the actual gap. See air/SOURCE_TEE_CANDIDATES.md and air/RECTANGULAR_TRANSITIONS.md.

Source tee integration reuses the existing BIM author, rectangular native solid
checks, reference-storey export, IFC representation/property fingerprints and
the pinned official `project.append_asset` API already used by the local chain.
The actual gap is whole-source endpoint trimming and partial-network assembly;
the existing local-chain solver requires a single connected tree and cannot
represent the explicitly unfinished source nodes. The new adapter preserves
those disconnected obligations instead of forcing artificial links. No new
geometry engine or dependency is added. See air/SOURCE_TEE_NETWORK.md.

Four-arm junctions reuse pinned IfcOpenShell ShapeBuilder extrusions/Boolean API,
native mesh/Manifold checks, tee dimension/source/frame guards and centred
transition authoring. Official upstream junction discussion and geometry docs
were checked; these do not establish an executed ready-made cross integration.
The actual gap is the fourth source arm and native geometry/port/budget checks.
No new kernel or dependency is added. See air/SOURCE_CROSS_CANDIDATES.md.

Source cross network integration reuses the existing two-end source trim compiler,
native BIM/backbone checks, source shape/property/frame snapshots, saved network
inspector and official pinned IfcOpenShell asset/port APIs. The gap is combining
four-arm source identities with already authored tees without double-consuming
straight lengths or overwriting earlier tee trim provenance. No new engine or
dependency is needed. See air/SOURCE_CROSS_NETWORK.md for actual scope/evidence.

Adjacent source junctions do not fit the separate maximum-section core model.
Existing tee/cross composers cannot represent a continuous multi-outlet trunk.
Official IfcOpenShell BRep/Boolean documentation and junction discussion were
checked; the existing pinned ShapeBuilder/Boolean/port and Manifold APIs already
supply the needed engines. A thin compound station/side-takeoff adapter adds
explicit source binding and independent analytic volume/moment/topology checks;
no new geometry kernel or dependency is introduced. See air/COMPOUND_JUNCTION.md.

Compound network integration additionally reuses source_cross_network ancestry,
the native BIM/backbone checks, source_tee_network fingerprints/inspection and
official pinned asset/port APIs. The new glue explicitly accounts for absorbed
source sections, retained straight trims and full represented directed-tree
coverage. Existing separate-core failures and raw clearance remain; a new engine
or broad contact waiver is not required to author this construction revision.

Native interface contact studies reuse the existing IFC mesh/owned-port APIs,
clash.inspect and contact_clearance.prove outside-region implementation. The gap
is source-bound native annular cap recovery/material matching and explicit
nonvacuous-result reporting, not another proximity engine. Raw source policy and
failures remain unchanged; numerical masks are classified assumptions. Earlier
summary pair counts are corrected to IFC GUID identity, as documented in
bim/INTERFACE_CONTACTS.md; no dependency/kernel is added.

Complete represented source-network analysis reuses the original selected-schedule
handoff, duct_chain_analysis.boundary_paths, native material-cap recovery and
duct_equivalent with pinned MIT fluids 1.3.1 Colebrook/Darcy. Official fluids
friction documentation was checked. The actual gap is complete stable-port
source binding, independent downstream-demand accumulation and reconciliation
of the explicitly absorbed common source section. No solver is rebuilt; full
fitting/joint/boundary pressure remains unknown. See air/SOURCE_NETWORK_ANALYSIS.md.

Full-network fitting data reuses duct_fitting_data's pinned SciPy interpolation,
source/schema/sparse-cell/reference-port guards and transition quantity reader.
The gap is applying those existing capabilities to the complete source-bound
network and explicit external project, with canonical native profile dimensions
checked against independently extracted caps. The existing official 2021 source
pages 38/42 were visually rechecked; private cells/PDFs remain undistributed.
No new coefficient database/engine is adopted. See air/SOURCE_FITTING_DATA.md.

Rectangular bend queries reuse native IfcRevolvedAreaSolid/hollow-profile and
saved circular Axis reading plus the existing pinned SciPy table engine. The
actual gap is source radial-width/radius/normal-height and hydraulic-Reynolds
quantity binding, not another fitting solver. Official supplement page12 and
ASHRAE fluid-flow convention were checked; correction grids remain private.
No round-pipe diameter substitution, new engine or redistributed coefficient
database is added. See air/DUCT_ELBOW_QUANTITIES.md.

Transition family applicability reuses native transition quantities and the existing bounded fitting-table adapter; no new engine/dependency. ASHRAE2021 supplement pages19-20 were visually inspected; protected data remains private. See air/TRANSITION_FAMILY_CHECK.md.

The eight transition source queries reuse the exact family guards and pinned
SciPy1.18.1 bounded interpolator without a new engine. Protected ASHRAE2021
Fitting4-4 data stays private, with tentative contraction caveats. Native/source
replay, independent arithmetic and wrong-family null controls execute; see
air/TRANSITION_SOURCE_QUERIES.md.

Transition end-straight friction reuses duct_equivalent and installed MIT
Fluids1.3.1 Colebrook after native ring/port reconciliation. Official Fluids
conical-method documentation and ASHRAE/SMACNA product descriptions were checked;
no applicable unequal-angle rectangular CLI/MCP integration was established.
No new engine, dataset or product purchase. See air/TRANSITION_END_STRAIGHTS.md.

Native-network MCP access reuses existing source_network_analysis,
source_fitting_data, MCP SDK1.30.0 and isolated fixed-operation worker plumbing.
The actual gap was access to these newer adapters, not another solver or MCP
server. No new dependency, copied upstream implementation or native runtime.
See workflow/MCP_NATIVE_NETWORK.md for protocol and real-project evidence.

Fitting-request access reuses artifact_access.LIMIT, workspace/SHA rules and the
existing fixed MCP worker. The gap was bounded reads of newer standalone native
records, not another artifact engine. No new dependency or coefficient dataset.
Native ancestry inspection stays separate from saved-byte reads; see
workflow/MCP_FITTING_REQUESTS.md.

Complete native-network plan projection reuses source_network_analysis.verify,
IfcOpenShell tessellation, existing Shapely2.2.0/GEOS and ezdxf. Official union_all
precision behaviour was inspected. Existing rectangular_drawing requires a
different source device schema and limited profiles; this adapter covers the
actual saved compound network instead. Fixed numerical cleanup is independently
bounded; no new geometry engine/library or native acceptance is claimed.
See cad/SOURCE_NETWORK_DRAWING.md.

Native network contours extend existing ifc_native rather than adding another
DWG engine: cad_overlay already snapshots LWPOLYLINE and AutoCAD export preserves
it. Existing Shapely2.2.0 validates scoped polygon topology, and NumPy scalars are
normalized in this adapter before the unchanged numeric comparator. Real saved/
reopened/re-exported DWG and fixed-scale inspected PDF execute. Shared overlay
code, tolerances and historical source records remain unchanged. See
air/NATIVE_NETWORK_CONTOURS.md.

Composed source-network delivery reuses source_network_drawing, existing IFC
native save/reopen/export, cad_overlay snapshots, Shapely/IfcOpenShell and
cad_sheet PDF-vector reading. The gap was manual stage/layout handoff, not a
new drawing engine. Native-source contour reconstruction and model-reference
remeasurement execute independently of saved success flags. No new dependency,
source model change or publisher dataset. See air/SOURCE_NETWORK_DELIVERY.md.

Composed native-network MCP delivery reuses source_network_delivery and existing
network_analysis_access, fixed worker/host settings and PDF source-page rendering.
The access gap was AI-client invocation and artifact handoff, not a new solver,
CAD engine or runtime. Existing MCP SDK1.30.0 and dependency notices apply. No
new dependency or protected dataset. See workflow/MCP_SOURCE_NETWORK_DELIVERY.md.

Complete native parameter scheduling reuses verified source_fitting_data/native_case,
source-network calculations and IfcOpenShell model identity/properties. The existing
straight-profile schedule and circular-context view-tag helpers were checked;
compound fittings need a separate complete identity/port/path join, not a new
solver or a copied engine. Native source replay and independent arithmetic/HTML
checks execute. No new dependency or public coefficient database. See
air/SOURCE_NETWORK_SCHEDULE.md.

Finite network tag placement reuses view_tags, route_annotations, Shapely2.2.0
and the existing pinned SciPy/NumPy/HiGHS runtime and notices. Existing circular
context labels cannot cover compound projected bodies; this thin adapter adds
actual polygon/exposed-boundary candidates and finite binary selection. No new
engine or dependency. Actual102-tag selection, independent saved/graphic audits
and three tests execute; native/source/engineering acceptance remains pending.
See air/SOURCE_NETWORK_TAGS.md.

Native tag review reuses ifc_native save/reopen/geometry checks, cad_sheet PDF
vector measurements and the original schedule/delivery ancestry verifiers.
The gap is complete tagged-source/native binding, not a new CAD engine. Actual
AutoCAD execution and inspected PDF are retained privately; ten scoped tests
pass, including rehashed native geometry rejection. Existing dependency
licenses/attribution remain unchanged. See air/SOURCE_NETWORK_TAGS.md.

Composed tag delivery reuses source_network_tags, ifc_native and
source_network_tag_review without changing their engines or source contracts.
The gap is manual orchestration of already-tested finite placement/native/review
stages. Existing SciPy/HiGHS, Shapely, ezdxf and AutoCAD runtime attribution/pins
apply; no new dependency. See air/SOURCE_NETWORK_TAG_PIPELINE.md.

Tagged native MCP delivery reuses source_network_tag_pipeline, fixed mcp_worker
operations, existing host path/runtime guards and source-page rendering. The
gap is AI-client orchestration and artifact handoff, not a new engine. Existing
pinned MCP SDK1.30.0 and CAD/scientific dependency notices apply. No new
dependency or protected dataset. See workflow/MCP_TAGGED_NETWORK_DELIVERY.md.

Source pressure evidence accounting reuses existing source_fitting_data native/
source/table verification and duct_chain_analysis outlet paths. Existing fitting
subtotals and MCP missing-request reads were checked first. The actual gap is
independent per-path reconciliation plus shared missing-evidence coverage; no new
solver, routing engine, correlation or dependency. Signed/null/parallel semantics
and separate end-friction exclusion are retained. See air/SOURCE_PRESSURE_LEDGER.md.

The previously inspected python-hvac ConvergingTransitionA9B candidate now has
a data-only bounded probe at commit94247560a667905bfbf67e45a58965a58254fce8.
Exact source/MIT notice pins and AST literal reading avoid executing upstream
code or copying its grid into public snapshots. Existing SciPy1.18.1 supplies
bounded regular-grid interpolation per the official migration guide. This does
not repair/execute the full package or establish physical applicability. Actual
native wall angles/range screening is retained; no formal loss values are added.
See air/CONTRACTION_CANDIDATE.md for attribution, use and evidence.

Signed reference review checked existing python-hvac convert_zeta and installed
Fluids1.3.1 change_K_basis first. It reuses existing verified native velocity
pressures and candidate/source replay with minimal pressure-invariance glue; no
round diameter is invented for rectangular ports and no fitting engine or
dependency is added. Original protected data stays private. See networks/LOSS_REFERENCE.md.

The reference arithmetic correction reuses the same verified source/candidate
chain and Python math; no solver/correlation/dependency is added. Reproduced
absolute-floor and underflow errors in our adapter now reject explicitly, while
true zeros remain valid. Historical method receipts are not rehashed. See
networks/LOSS_REFERENCE.md for scope and fresh replay evidence.

Pressure ledger MCP access reuses source_pressure_ledger, fixed isolated worker
operations, artifact_access.LIMIT and existing inspected-hash pagination/read
patterns. The gap is AI access to reconciled outlet/missing-evidence records, not
a new pressure solver, source table or runtime. Pinned MCP SDK1.30.0 and existing
scientific/native licenses apply. See workflow/MCP_PRESSURE_LEDGER.md.

The ledger correspondence correction keeps existing fitting/source replay and
bounded MCP access. It fixes our subtotal tolerance and straight-identity joins;
no solver, physical correlation, dependency or source table is introduced.
Duplicate/unused definitions, tiny wrong totals and boolean counts now reject.
Historical evidence remains unchanged; fresh client replay is required.
See air/SOURCE_PRESSURE_LEDGER.md.

Independent ledger topology checking reuses duct_chain_analysis.boundary_paths
instead of implementing another graph traversal. The existing parent native
replay already uses this helper; the gap is the ledger layer relying on cached
paths without direct reconstruction. It now pins and executes the same method
against source port/interface/span/boundary records. No new dependency or
physical connection/loss acceptance. See air/SOURCE_PRESSURE_LEDGER.md.

Local Codex startup reuses the existing38-tool BSA stdio server, installed
Codex project-scoped configuration and its generated app-server protocol.
Official OpenAI MCP docs and actual CLI/schema were checked first. The gap is
manual server startup/runtime selection, not another AI or engineering engine.
No new dependency, model turn or source dataset. Actual backend/live-chat
read-only calls execute; see platform/CODEX_LOCAL_SETUP.md.

Explicit Codex runtime refresh now reuses MIT TOML Kit0.15.1 for preservation-
aware editing, with stdlib TOML semantic validation, backups and atomic replace.
Official OpenAI project-config docs and upstream PyPI documentation/license
were checked first. The optional codex-setup extra pins the version; no upstream
source is copied, and the MIT notice is retained. Executed real-profile update,
actual Codex startup/read and seven controls pass. See platform/CODEX_LOCAL_SETUP.md.


2026-11-14 remaining fitting screen: pinned python-hvac A11P data-only replay
of13actualrevisedbranches adds zero support (1existingmatch,12sparsecells).
NewRevit candidates prove angle-only injector/TODO fitting server. See
[air/FITTING_UPSTREAM_SCREEN.md](../air/FITTING_UPSTREAM_SCREEN.md) for pinned source
inspections and decision to defer batch staged construction pending a valid
combined-loss basis; no new dependency or accepted correlation.


User K-Select Agent Toolkit0.1.1/3eecd371 is now consumed through actual MCP
stdio, with project-bound verify_result against existing112CFM native PDF.
Seven request checks pass; original hash and actual rendered page inspected.
No duplicate engine/MCP or bypass of blocked live dialog. Native/catalogue
pressure mismatch and ADPI display-precision limits remain. See air/KSELECT_MCP_REUSE.md.


Terminal pressure diagnostic reuses the user MCP/native112/280/300CFM PDFs,
existing Krueger catalogue parser, pinned fluids1.3.1 linear comparison and
Decimal interval intersection. Nine source rows calibrate; three native points
are held out. No production engine/dependency/correlation replaces existing
methods. See air/TERMINAL_PRESSURE_ENVELOPE.md for source-rounding-only limits
and actual160case/960cell reconciliation.


Recentered schedule composition reuses vav_recenter verification, existing
air_terminal_drawing native geometry/flow correspondence, vav_schedule table
authoring and duct_sheet_native AutoCAD save/reopen/plot. No new engine or
dependency. Actual80line/140nativecell/140CSVcell reconciliation closes an old
layout/table mismatch; not a registered MCP producer or full design acceptance.
See air/RECENTERED_VAV_SCHEDULE.md.


Recentered fitting rebase composes the existing source-node compiler, reduced
tee/native station BREP authoring, source family/table lookup and cap/Manifold
checks. Sixactualtees/sixmaintransitions execute; three naturally source-matching
contractions obtain independently checked conditional values. No new engine,
solver or stage joint; network merge and complete pressure remain pending.
See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/RECENTERED_LOCAL_FITTINGS.md).


Recentered whole-network composition reuses the existing source geometry,
cap/tree/native inventory, loss-family and bounded interpolation, ledger,
Manifold raw-clash and GUID-linked native CAD engines. Actual89body/197port/
88link source-prescribed model and matching AutoCAD/report execute; no new
solver/dependency and no contact waivers. Source family guards correctly drop
two old values while three new transitions enter support, net31/32. See
[historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/RECENTERED_NETWORK.md) for scoped actual evidence.

Actual VAV candidate gap: reuse pinned fluids1.3.1 interpolation with explicit
range guards and pypdf source extraction; independent Decimal replay confirms
supported queries. Official LMHS tables, not a new solver, supply capacity and
static-pressure data. Existing K-Select MCP only supports GRD, so no unexecuted
VAV integration is claimed.160candidate/condition cases retain rejections;
static values do not enter total-pressure ledger. See air/VAV_MANUFACTURER_CANDIDATES.md.

Finite VAV placement reuses obstacle_boxes native IFC/source preservation,
box_geometry independent corner/volume checks, solid_clash Manifold booleans,
source_network_drawing projection and ifc_native AutoCAD reopening/plot. The
existing author previously rejected the actual merged source's17Body contexts
and external course output: add explicit host-workspace output and optional
exact context ID, with no implicit context deletion/merge.10targeted tests pass;
actual80boxes169elements and193entitynativeDWG execute. Source catalogue/IOM
supply dimensions/recommendations; datum and both-side reservations are declared
assumptions. No new engine/dependency/waiver. See air/VAV_EQUIPMENT_SPACE.md.

Actual rectangular/round inlet gap: unmodified pinned IfcOpenShell0.8.5 MEP
helper executes20sourceprofiles but its fixed16vertex circle misses existing
cap accuracy; reject without patching package or widening tolerance. Test
CadQuery2.6.1/OCP7.8.1.1.post1 ruled loft/Boolean/STEP upstream in isolation;
common thinworker executes20actual cases with matching BRep hashes and real
STEP units reimports. Downstream project composes positive analytic operands
through existing IFC CSG, canonical exact vertex identity, native ports and
circle extrusions;40bodies80ports20links validate. No custom geometry kernel.
Failed direct/large mesh conversions stay historical, not adopted. Native
trimesh longitudinal sections/AutoCAD execute after raw silhouette union fails.
See air/VAV_INLET_CONNECTIONS.md; no complete pressure, product or network adoption.

Full inlet-tree composition reuses existing IFC asset append, native straight
trimming/owned ports, source snapshots/tree validation, material-cap readers,
Manifold, generic prescribed flows/path tracing/table engine/pressure ledger,
fluids Darcy friction, obstacle-box append, trimesh native sections and AutoCAD.
Actual129body277port128link tree and108rectangular/20circular caps pass. An exact
89body rectangular subgraph feeds the existing analysis;20truecircular spans
extend it without fake rectangle dimensions. Both flow cases re-query oldtables
and trace the actualfullgraph:31conditional/52unknown,not a fullpressure pass.
Updated20casing/inlet datums and inspected native129bodysection execute; no new
solver/dependency/MCP producer. See air/INTEGRATED_INLET_NETWORK.md.


Source-based rectangle-to-round study: see [executed design and reuse decision](../air/SOURCED_RECT_ROUND_TRANSITIONS.md). Existing pinned geometry/interpolation engines execute; surveyed python-hvac Reynolds-only A9C is not adopted for the three-axis source table.


Nominal10-to8in branch reducer gap: existing pinned IfcOpenShell native revolved-solid API plus existing Manifold/nativeCAD/fluids/SciPy engines execute on80project reducers and80revised branches. No new dependency/engine or generic MCP capability claim. Source collar dimensions are distinct from nominal assumed clear bores;see [executed evidence and scope](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/EIGHT_INCH_BRANCH_CANDIDATE.md).


Round reducer pressure: executed80nativeprofiles/160flow queries via existing bounded SciPy table engine and thin native revolved-solid reader. Pinned python-hvac A9A inspected but not adopted:minimum area ratio2 does not cover actual1.5625;do not extrapolate or confuse inlet/outlet reference. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/EIGHT_INCH_BRANCH_CANDIDATE.md) and evidence/round-reducer-loss.json. Seven targeted controls pass;no new dependency.


Two unequal-angle main contractions: existing pinned rectangular_transition ShapeBuilder/nativeCSG author,Ifcopenshell append/ports/source-flow graph,table/ledger andAutoCAD adapters execute on actual131body network. No new solver/dependency. Existing sourced4-2one-plane and4-4equal-angle contraction tables reused without relaxing family checks. Actual4stageprofiles/130caps/8Decimalqueries verified;close-coupled interaction remains unverified. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/STAGED_MAIN_TRANSITIONS.md).


Sharp tee missing-cell follow-up: existing pinned source5-28bounded lookup, literal unequal-tee profile reader, IfcOpenShell profile/CSG author, rectangular_transition and nativeCAD/pressure adapters execute on an actual spatially feasible throat/expansion candidate.12queries screened;7have lookup candidates under inherited50mmgrid/internal8m/s target,but6lack downstreamspace. Only1nativecandidate integrated,with4newDecimal checks. No new solver/dependency;higherlocalvelocity and closecoupling remain unaccepted. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/BRANCH_THROAT_CANDIDATE.md).


J0bullhead gap: existing pinned MIT python-hvac94247560a667905bfbf67e45a58965a58254fce8 A11X literal90degree row matches visually inspected PHVAC9printed45Fitting5-33. Package not executed;existing bounded SciPy engine runs8nativeflow queries. Existing IfcOpenShellCSG/profile authoring and thin strict opt-in area-sum reader support actual134body candidate. Shared main/common profiles are detached before resizing. Seven new controls plus one existing profile regression pass;no new dependency/solver. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/BULLHEAD_AREA_CANDIDATE.md). Round-only fluids conical functions do not establish unequal-angle rectangular applicability;no such substitution adopted.


Diverging cross: PHVAC9printed47/48Fitting5-35 explicitly redirects to5-23. Existing pinned native IFC/CSG,pressure/ledger,SciPy andAutoCAD adapters execute an actual136body reduced-branch candidate. Thin literalcross reader has7actual controls;10newqueries agree with Decimal. Pinned MIT python-hvac A11A4selectedbranchcells match primary source;its main-row values differ and are NOTadopted. Package not executed. Reviewed official main row is used without clamping;no newdependency/engine. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/REDUCED_CROSS_CANDIDATE.md).


Constant-height tee geometry: existing native unequal-tee profile/CSG,rectangular_transition,source-flow/pressureledger,SciPy,Manifold andAutoCAD engines execute9in-envelope tee/contraction replacements onactual145body network.65originalstraights andexternal endpoints preserved.54native queries independently match Decimal;16pinnedpython-hvacA11Abranchcells match official5-23,main differences not adopted. Equalheight algebra Ab/Ac=Wb/Wc avoids multiplication-rounding at a source boundary without clamping or padding. Both plan and9actualnative side-cuts execute and are visually reviewed. No new dependency/solver or generic MCP registration. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CONSTANT_HEIGHT_BRANCHES.md).


Lasttwo sparsebranches: existing nativeCSG/unequalteeprofile/rectangular_transition,SciPy/ledger andAutoCAD adapters execute an opt-in440mmthroat,two45degreeoneplane construction inside originalreach. Actual149body network,16Decimalchecks and2assemblies/4nativeplan-sideviews execute.50mmcorestub is an internalcandidate target;actual118.913/53.021mm,not product approval. No newdependency/engine. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/COMPACT_BRANCH_STAGES.md).


Unequal-angle taper follow-up: existing pinned rectangular_transition nativeCSG author,strictoneplane/equalangle readers,SciPy/pressureledger/IfcOpenShell/Manifold/AutoCAD adapters execute9two-stageassemblies onactual158body network. Primary4-4area4row is visually/native-text checked before boundedlookup;36freshqueries Decimalmatch. Sixassemblies shorten,three lengthen;9straight adjustments preserve equipment datums. Sourcecontractions remain tentative/interaction unaccepted. No newengine/dependency or genericMCPregistration. See air/SUPPORTED_TRANSITION_STAGES.md.

Constant-core pressure follow-up reuses existing saved native cap/profile readers,source_network_analysis,duct_fitting_data,source_pressure_ledger,rect-round source adapter and isolated AutoCAD pipeline on the actual164body model. Fresh114/4over118paths,3native detail views and184physical-body coordination execute. PrimaryAi/Mak2013PMC3872430 is flat-plate obstruction research,not matching branch geometry;no numerical interaction correction adopted. Component sensitivity uses separate internal common-inlet velocities and does not clear4production gaps. No new dependency/CFD engine introduced;read-only WSLprobe reports notinstalled. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CONSTANT_JUNCTION_CORE.md).

Actual80outlet3Dtrial: reuse pinned IfcOpenShell0.8.5 ShapeBuilder extrusion,IfcRevolvedAreaSolid hollow circle,independent native Axis and official mapped transforms;existing Manifold3.5.4,source prescribed_flows,round-reducer reader,AutoCAD/ezdxf and text-box/Shapely2.2.0STRtree adapters. A thin typed minor-round-bend reader adds no geometry/loss engine;11actual-model controls pass.77executed canonical meshes cover320rigid instances;bounded604body review avoids the failed14.7GBbulk-list strategy. FinalIFC shares whole ProductDefinitionShape assets;bare representation sharing failedWR11 and is not delivered. Existing MITpdf2plot99a8ee1 log/log calibration and isolated PyMuPDF1.26.7 execute on official TripleLock8in source:80max supported,80min outside visible support;per10ft axis preserved,no bend-angle correction inferred. No new dependency/runtime or separateKSelectMCP. See air/THREE_DIMENSIONAL_OUTLETS.md.

Actual logical equipment closure: official pinned IfcOpenShell0.8.5 root.reassign_class/system.add_port/connect_port/source placements join20VAV+20Jplenum candidates to the existing80downstream chains. Existing PTAC-specifichvac_devices adapter is unsuitable for VAVratings and is not substituted. Reuse prescribed_flows/boundary_paths/source_pressure_ledger on604products1287ports,with194conditional/264missing paths. Optional interface-evidence propagation prevents logical joins becoming certified physical caps;7actual controls and8existing tests plus20subtests execute. Existing CAD/font-box/Shapely/ezdxf engines deliver604GUID-linked native plan. No newpressure/geometry engine,dependency orKSelectMCP. See air/LOGICAL_SUPPLY_NETWORK.md.

Smooth rigid branch gap: inspected installed pinned MIT fluids1.3.1 bend_rounded Rennels/Miller and official docs. Reuse existing native round-bend reader plus thin smooth_round_bend adapter;320actual bend evaluations and160terminal path reconstructions execute. Rennels has matching angle/R/D coverage;Miller not selected due sub10degree bends and unresolved disturbance lengths. Explicit roughness0 alternative recalculates160branch straights;arc friction included once. Three input rejection and matched-Re velocity-squared controls pass. Fresh354conditional/104missing percase;no installed flex/device/interaction/fullpressure acceptance. No newdependency. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SMOOTH_RIGID_BEND_STUDY.md).

VAVpressurestationfollowup: existing pinnedSDIOMPDF re-fetch matches heldsourceea1d801c;actualpage17Table6.A viewed and12/14VP/staticcolumns textchecked. Thin vav_operating_basis calls pinnedMITfluids1.3.1 interp;no pressureengine. Existing officialIfcOpenShellpset APIs add20source-boundcandidate baselines,40savedpropertyrows checked;all43,459originalentities unchanged/schema0.29conditionalpoints,11lowflowsoutsidepressuretable(noextrapolation,no controlrejection). Four domain/knot/typecontrols execute;velocity-plus-static baseline never inserted as two-plane totalpressureloss. No newdependency/KSelectMCP/CADexecution claimed. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/VAV_OPERATING_BASELINE.md).

Terminalpressuregap: existing manufacturer_adpi catalogue reader + pinnedMITfluids1.3.1interp execute squared-flow pressure comparison on9reviewed8in source rows.14held-outPt/Pschecks compatible with declaredsource rounding;3domain/typecontrols. User toolkit0.1.1 report-verify actuallyrechecks2unchangednativePDFs;112CFM linear3.98757Pa versus squared3.64408Pa explains display mismatchunderexplicit0.01inwater roundingassumption,not softwareaccuracy/algorithmproof. Actual80endpointGUIDs×2flows160conditional budgets includeonePtboundaryload,neverPs+Pvagain. New adapterdoesnotreplaceoldADPI/pressureledgers. Plenumdatareviewrejectsfan7-1/ordinaryCrane tee asJ4outletsubstitutes;Illinoisprimaryfetch403(noequationsadopted). No newdependency/runtime/KSelectMCP. See air/TERMINAL_PRESSURE_BUDGET.md.

OpenJplenumconstructiongap: reuse pinnedofficialIfcOpenShell0.8.5ShapeBuilderextrude/nativeCSG/officialunassign-remove APIs,existingManifold3.5.4 closedmesh/connected-bore/primitiveboundschecks,trimeshcuts andAutoCAD/ezdxf. Thinlined_plenum_geometry buildscombinedmetal+linerwall withfouroutlets,no newkernel/solver.20actualmeshes/100caps,independentanalyticvolumes,five-mouthEuler/airprobes/schema0 pass. InitialorphanPDSfailurefixedwithofficialrepresentationcleanup;failedmodelpreservedprivate. SourceA2-10/11defaultliner/dimensionsviewed;0.8mmmetal/outsideW-H/unlinedcollar assumptions explicit.80externalcollarAABBs addnooverlapcandidate;priorcollisionproofonlyidentity/oldoccupiedboxhandoff,notremesh/clearanceacceptance. SixactualmaterialsectionsnativeDWGreopened/PDFviewed.80reducerjoints .254mIDversuscollar.250825mOD remainunverified. No newdependency/MCP orpressurelossclaimed. See air/OPEN_LINED_PLENUM.md.

Collar/reducerfitgap: inspectedprimaryASHRAEconstruction/sealants andFoster32-19currentPDSR0519NP(actualpage2viewed,fd9011c4...),distinguishingmetalapplicationfromUL181flexclosure. No standardmanufacturedconnectorwithmatchedgeometryverified. Separatecustomsteppedcuff author reusesofficialIfcOpenShell0.8.5fullrevolution/wholePDSsharing/placement/realizingrelationship APIs,existingManifoldnative/primitivebounds/trimesh/Shapely/AutoCAD.2canonicalproductmeshes cover160properrigidinstances;160radialintervalchecks/insetairprobes/schema0 andactual4productDWGdetail/PDFexecute.25.4mmlap/0.8mmminimumwall/bondlineproxy remainassumptions;upstreamwall3.1875mmnotuniformgauge. No cure/fastener/leakage/pressure/manufacturerapprovalclaimed. No newdependency/MCP/solver. See air/STEPPED_CUFF_JOINTS.md.

VAVstatic-to-totalgap: primary2012TerminalUnitEngineeringa2-7 pressuredefinitionPDF3bdcce59... actuallyviewed,2021LMHSstaticvalues independentlyDecimal-replayed withoutborrowingambiguousIOMDeltaVps column. Thinstatic_total_balance reuses loss_reference guards/pressureidentity;4tests3subtests execute signed/staticregain/seriescancellation andinputcontrols. ExistingMITfluids1.3.1interp/prescribed_flows/boundary_paths/source_pressure_ledger reconstructcurrent604product1287portcases.40fullyopen VAVterms withASSUMEDnativeupstream/candidateJentrytest-stationcorrespondence yield374conditional/84missing,notmanufacturerstation/controlledlossacceptance.140manufacturerunknownareas retained plus100separatecandidateareas.160terminalbudgets retainonecataloguePt. No newsolver/dependency/MCP orgeometrychange. See air/VAV_CANDIDATE_STATION_PRESSURE.md.

CFD convergence assessment reuses standard-library CSV/math and pinned SU2 history semantics. Actual three-study CLI replay and six controls execute; no new solver/dependency/MCP. See simulation/CFD_AIR_DOMAIN.md; numerical snapshots remain pending.

Actual current-model plan refresh reuses the existing pinned native/IFC stack: 764 GUIDs, saved DWG reopening and inspected plot, matching details and conditional calculations. No complete engineering acceptance. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/COORDINATED_SUPPLY_CANDIDATE.md).


Native pressure backend: official blueCFD-Core 2024-1 / OpenFOAM12 build12-8e8552546d20 GPL3+ runs serial dummy Pstream from isolated runtime files extracted with official innoextract1.9 zlib/libpng. No system MPI or installer scripts. Existing Gmsh2.2 main/two-plenum meshes import without remeshing; writePrecision17 fixes coordinate collapse and all points exactly match source. Three native quality checks still fail in all cases. Thin standard-library log adapter rejects zero-exit failed checks; three tests and actual native log replay execute. No new CFD engine, mesh acceptance or pressure result. See simulation/OPENFOAM_IMPORT_PRECISION.md.

Pinned Gmsh4.15.2 constrained tetra-core optimization executes on actualfamily1 with explicit original interface; preservedprism/surface checks and nativeOpenFOAM review expose residualfailures. Netgen boundary change rejected. OpenFOAM12 nativeflowRateOutletVelocity and surfaceFieldValue execute singleoutlet200signedfluxsamples plus independent savedUdotSf; no newsolver ormultioutlet/physicalacceptance. See simulation/OPENFOAM_IMPORT_PRECISION.md.

OpenFOAM12 prescribed-flow follow-up reuses exact officialtutorial mesh arrays and partitions only outletboundary57faces into30+27 for explicit1:2testtargets.600native steps/200signedwindow plus saved600UdotSf verify bothpatches. Thinstdlibflux-window guard has4targetedtests andactualreplay; wrongsplit/globalbalance andsignreversal rejected. No independentphysicalbranch/pressurevalidation. See simulation/OPENFOAM_IMPORT_PRECISION.md.

Native history gap: thinstdlibopenfoam_history parses exactpinned surfaceFieldValue columns and converts outwardvolume to inwardmass using explicitrho, retainingPaPt; existingcfd_convergence engine/thresholds reused unchanged. Three controls and frozenactual20sample replay execute, correctlyrejectpressure whileflow/masspass. No newsolver oracceptance. See simulation/OPENFOAM_IMPORT_PRECISION.md.

NativehistoryCLI reuses existingparser/cfd_convergence withoutthresholdchanges; hostproject containment/stablereads/sourcehashes/newoutput guards arethin orchestration. Five controls pass andactualfrozen200sample CLI matchespriorresults exactly (pressureFAIL). No solver, unitsinference orengineeringapproval added. See simulation/OPENFOAM_IMPORT_PRECISION.md.

Wallresolutiongap: actualpinnednativefoamPostProcess/incompressibleFluid/yPlus executesonstable1050withoutchangingexistingfields. ExistingpinnedGmsh4.15.2BREP/layers/caps/exterior/verifier/coreoptimizer reused for40um17layer same-depthmesh. Aspectchecknowpasses but2qualitycategoriesremain; nativeportareasidentical. mapFieldsactualbundledsourcecheckedafterunsupportedcellVolumeWeight rejected; interpolate inverse-distance initialization pending, notconservative/pressureapproval. No newengine/dependency. See simulation/OPENFOAM_IMPORT_PRECISION.md.

Native mapping follow-up: packaged mapFields inverse-distance interpolation now executes after target boundary-size validation; original six source field hashes unchanged and all mapped684730cell fields finite. Native postprocess recomputes Pt/yPlus rather than adopting interpolated derived fields. New-grid full-order screen fails; controlled higher-order-U/upwind-k-omega20step counterpart has no negative-k events and measured yPlus<1, but no full-window or engineering acceptance. Existing native engines only; no new dependency. See simulation/OPENFOAM_IMPORT_PRECISION.md.


Course sizing gap: reuse the originalbrief-linked ductulator.com/metric/ V1.0.8
through actual nativebrowserUI for47fixedsections/36uniqueinputtuples. This is
a websitecalculator, not a newlyintegrated open-sourceengine; allrightsreserved,
noenginecodecopied, no dependency added. Existingfluids/csv/sourceboundlimits
provide independent velocity/friction comparison and reportlab/pypdf produce
the matchingreport. Airpropertyidentity and wholeprojectacceptance remainopen.
See workflow/COURSEWORK_SCOPE.md.

General2DCADgap: existing discipline-specific writers and U-C4N schedule adapter cannot accept arbitrary declared symbol/dimension sheets. Reuse pinned ezdxf1.4.5 MIT native aligned-DIMENSION/render and block-reference APIs, checked official documentation and installed code, with existing guardedAutoCAD/export/PDFreference adapters. Thin drawing_document adds declarative fields/identity/source/layer/frame composition and independent native semantic comparison; no newgeometrykernel/dependency. Actual synthetic18entity and realcourse132entityDWG/PDF run. First multiplier100/labeloverlap trials rejected/corrected via actualvisualreview. Scope/remaining in cad/DRAWING_DOCUMENT.md.

General2DMCPfollowup reuses officialMCP1.30.0 fixed-worker routing, host AutoCAD runtime, existing drawing_document author and cad_sheet PDF vectors. Adds no newserver/library/kernel. Independent source-document reconstruction checks DXF even after a forged artifact rehash; actual stored dimensions/blocks/layers and PDFreference reread withoutCADexecution. Seven targetedtests include actual stdio-native roundtrip; separate HVAC project actual132entity/twoDIM author+inspect execute and renderedpixels equal priorinspectedplot. Currentdesktopconnection not restarted/reloaded; no globalconfigchange. See cad/DRAWING_DOCUMENT.md.

Automaticviewlayoutgap: inspected officialsecnot/rectpackAPI/source, exacttag0.2.2==commit123d57e0ef22adb5ae5f09b435c69f0589f521d1,Apache2.0. PyPIsdist15e383505fdfbaeb55ec640a5825d9ca2ce89019a6cdd552d6e57ec36c68ba2a verified; pinnedinstalled9sourcehashes/exact-taglicense retained. Versionoptionalextra. Existingcad_text_layout checks intra-view approximate text boxes but has no viewpacker; existingGraphviz is graph-layout, not boundedCADviewpacking. Thin drawing_layout reusesrectpackMaxRects/ezdxfextents/drawing_document/nativeMCP. No packingengine rewritten. Three layout/five drawing/twoMCPtests pass, actualthreeviewBSE132entity2DIMMCPDWG/reopen/plotinspection execute. Unplacedviews rejected without changing scale; fonts/intra-view collisions remain scoped limitations. See cad/DRAWING_DOCUMENT.md.

Existing-DWGtextrevisiongap: existing U-C4N source/schedule adapter already proves pinned DXF edits and block/paper preservation, but is bound to duct schedule inputs. Reuse ezdxf1.4.5 entity/TagCollector APIs and existing isolatedAutoCADexport/save/plot adapters for declarative TEXT before/after preconditions. No newCADengine/dependency. Initial nativeLISP trials unadopted (inline parse/loadrestriction), preserved privately, no securitysettings changed. Accepted existingDXFwriter path passes actual4609model-entity/4885record course trial with3approvednotes and allother entity/block/paper/style tags preserved; floatdelta2.91e-11withinexisting1e-7drawing-unit bound. Fourrevision/twoMCPtests pass including retainednativeDIMENSION/symbol fixture. Current scope ASCII unaligned unlockedmodelTEXT; arbitraryobjects/MTEXT/Unicode andengineering acceptance open. See cad/DRAWING_DOCUMENT.md.

Within-viewlabelgap: surveyed officialadjustText(text/display iterative) andtextalloc(directbox+line candidate allocation); onlyMITtextalloc1.2.4integrated. VerifiedPyPIwheel3c148a2d2eacffe7d83c44d00d81fd50186288ad801da9c8dacf02d840862f0b,4runtimehashes/exactdependencyversions/wheellicense retained. Thin drawing_labels feedsactualezdxfCADboxes to pinnedlower-levelallocator, reusesexisting route_annotations.path/route_drawing_qa clipping/nativeMCP. No newsolver/kernel/copyofpackingalgorithm. FourBSEsource-linkedlabels143entities/2DIM7leadersegments actuallysave/reopen/plot; tighterboundsunplacedlabelsrejected, initialdimension-crossingplotrejectedthenprotectednativeDIMtext+routedleaderscorrectedandactualcropviewed.14testsPASSno skip includingnativeMCP. OrdinaryLINEleaders/fontAABB/declaredobstacles remain scoped. See cad/DRAWING_DOCUMENT.md.

Current110body drawing reuses existing pinned IfcOpenShell native meshes, Shapely source_network_drawing.project and generic ezdxf/native CLI without a new engine/dependency. Actual native output301entities/110GUIDs/294contours and inspectedPDF prove coverage. NumPy coordinate normalization restores existing comparison tolerance; no engineering threshold changed. See cad/DRAWING_DOCUMENT.md.

Currentbranchdetailgap reuses installed pinned trimesh mesh_plane, IfcOpenShell world meshes/port placements, rectpack view packing and shared generic drawing CLI. Tenactualsidecuts/20GUIDs/10nativeDIM/615entities execute inAutoCAD; all10DIM independentlymatchnativeportseparations. ActualPDF inspected aftertitleoverlapcorrection; no newengine/dependency or pressureapproval. See cad/DRAWING_DOCUMENT.md.

GenericIFCsectiongap: existing concept_section is facade/storey-bound; ifc_drawing and source_network_drawing project specific geometry/network workflows. Reuse their verified pinned IfcOpenShell0.8.5(LGPL)/trimesh5.2.0(MIT) mesh_plane/NumPy2.5.4 APIs with existing circular_geometry.configure, rectpack and generic drawing engines. Thinadapter adds explicit sourceSHA/GUID/orthonormalframe/nativeport dimension binding and regenerated inspection, not a new geometry engine. Two new controls/11relatedtests PASS plus actual10view/20product/10DIM MCP native trial. No new dependency/download. See cad/DRAWING_DOCUMENT.md.

GenericIFCprojectionfollowup reuses existing source_network_drawing.project and pinnedShapely2.2.0, not a new projection engine. Thinframe transform/outputadapter extends sectionrecipe with explicit projection kind. Actual110GUIDMCP/native plan and independent110mesh-bound checks execute; max4.71e-9m coordinateextentdifference. Twelve relatedtestsPASS; actualPDFviewed. No newdependencies. See cad/DRAWING_DOCUMENT.md.

Actualsystemschematictrial reuses previously evaluatedGraphviz13.1.2 exactdot hash from three_phase_drawing, existingezdxfBezierflattening and genericnative drawing. Projectscript adapts nativeIFCportgraph/currentpressureledger; no newlayout engine/dependency or generalMCPschematicadapterclaim. 110nodes109arrowheads239reconciledports/5gapmarkers nativeverified, actualPDFinspected. See cad/DRAWING_DOCUMENT.md.

Genericdeclaredsystemgraph gap: existing three_phase_drawing binds electrical study sources and is not a generic graph contract. Newthin drawing_graph reuses its evaluatedGraphviz13.1.2 exactDOTSHA and ezdxfBezier4P APIs plus genericdrawing/nativepipeline. Declared sourcehashes/nodeedgeidentity/boxlabel fit/host-onlyexe checks added; no layoutkernel copied/newdependency. Actual110node109edge MCP+native trial independentlyreconciledtoIFC, actualPDFviewed. EightrelatedtestsPASS. StoredGraphvizlayout replay isexplicitlynotGraphvizreexecution/authenticatedprovenance or automaticIFCinterpretation. See cad/DRAWING_DOCUMENT.md.

Currentlayoutpressuregap: rebase existing verified compact-branch-stages construction+rectangular pressure adapter onto current110source; reuse pinned IFC/nativeCSG/profile/Manifold/Decimal/SciPy and generic sourcebound section CLI. No newengine/dependency. Actual114body247port113link model preserves108shapes/21boundaries;113nativecaps/0intersections/113unwaivedlinkedcontacts,16Decimalqueries,6nativeDWGDIM andactualPDFexecute. Bothcases79conditional9gaps vs73/11. Originalprotected4-2page19visuallychecked; no rawsource redistribution. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/RECENTERED_COMPACT_BRANCHES.md).

Currentbullheadgap: reuse earlier verified area-sum construction/source5-33+4-2 and native profile/CSG/pressure engines. Adapt existing single-transition translation to bothcurrent downstream transition stages before trimmingactualstraights; no newkernel/dependency. Actual116bodies251ports115links,107unchangedshapes/21boundaryframes,115caps0intersections/115unwaivedlinkedcontacts;8Decimalqueries and3nativeDWGDIM verified, actualPDFviewed afterleftDIMdirectionfix. Bothcases83conditional7gaps. Localmeanoutletvelocitydoubles4.477to8.953m/s; no performanceapproval. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/RECENTERED_BULLHEAD.md).

Currentcrossgap: reuse earlier verified reduced-cross source5-35/5-23 and4-2 construction/pressure/profile engines. Reuse current two-stage-chain translation before trimmingactualstraights; no newkernel/dependency. Actual118bodies255ports117links,109unchangedshapes/21boundaryframes,117nativecaps0intersections/117unwaivedlinkedcontacts;10Decimalqueries and3nativeDWGDIM/actualPDF verified. Bothcases88conditional4gaps,allremainingnumericgapsoncompoundjunction. Source48diverginginstructionvisuallyrechecked. No noise/product/fullpressureapproval. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/RECENTERED_CROSS.md).

NativeIFCtopologygap: existing source_network_analysis/private schematic scripts already use pinned IfcOpenShell0.8.5(LGPL) get_ports/get_port_element and native port relations. Thin drawing_ifc_graph binds those APIs to the existing general Graphviz/ezdxf/native renderer, with explicit selection/SOURCE-SINK guards, external-vs-open boundary records, source hashes and component CSV. No newtopology/layout engine/dependency. Actual118nodes255ports117links MCP/native execution; rawIFCRelNests/ConnectsPorts check,118savedlabels117arrowheads andactualPDFreview execute. Eleven relatedtestsPASS. Scope is connectivity,not geometry/pressure or automatic semantic interpretation. See cad/DRAWING_DOCUMENT.md.

Repeated source IFC projection performance gap: existing pinned py-spy0.4.3 identified native create_shape and GEOS union work in own598product run. Existing forward geometry serialization and pinned IfcOpenShell/Shapely reused for per-compose exactgeometry/context/localnormal caches. No new kernel/dependency. Source inventory598products/182meshkeys/217projectionkeys; not completedbenchmark.14relatedtestsPASS; actualfullnative trialpending. Originalstrict cleanupbound kept; explicitrawretention view/GUIDsrecorded. See cad/DRAWING_DOCUMENT.md.

Completed current full598product CLI trial: exact caches182native meshes/217projection builds per composition; AutoCAD save/reopen and independent source reconstruction/598GUID12,904contour coverage execute. Actual whole PDF/four raw regions reviewed;19related tests pass. Drawing-only .0001m/.05rad target explicitlysourcebound; defaultanalysisquality unchanged. Projected-roundoff area exclusions and four raw retained products recorded, not unqualifiedly accepted as fabricated geometry. No full pressure/ADPI acceptance or desktopreload. See evidence/current-full-network-drawing.json.

Current598open-plenum package reuses verified static_total_balance/2021source curves and existing drawing_document blocks plus pinned textalloc1.2.4/route_annotations:40source-bound VAV rows,368conditional/84numeric gaps,100actual visibleIDs/598nativeblocks/120tablecells independently checked. No new engine/dependency/MCPtool. All controlled/station/manufacturer-area uncertainties retained; source geometry unchanged. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CURRENT_VAV_STATION_PACKAGE.md).

Current terminal-boundary integration reuses existing manufacturer_adpi catalogue reader, terminal_pressure_curve and pinned MITfluids1.3.1, with the previously verified native K-Select comparisons retained as historical evidence. No new dependency, product choice or native software run. Actual160current-path calculations match Decimal and existing native/drawing identities; no full pressure or ADPI acceptance. See evidence/current-terminal-boundary-pressure.json.

Plenum native hex gap: existing pinned isolated OpenFOAM12 build12-8e8552546d20 blockMesh/snappyHexMesh/surfaceConvert/checkMesh engines and bundled official dictionaries reused directly, no new mesher/solver/MCP implementation. GPL-3.0-or-later attribution and executable/template hashes retained. Actual62995cell coarse hex trial improves old determinant/weight failure classes but fails2004concave cells, lacks wall layers and has measured port drift; not pressure-ready. Pinned Gmsh4.15.2 core-only relocation also executes with protected geometry/connectivity unchanged but does not remove native failures. No new dependency or unchanged pressure rerun. See evidence/plenum-native-hex-feasibility.json.

Actual native mesh-quality gap closed for one unlayered source plenum using pinned OpenFOAM12 official surfaceFeatures150degree template + explicit snappy feature snapping and uniform interior refinement.142480cells pass full native topology/geometry; all five source cap planes/outward normals match. Earlier implicit/cap-projection failures retained; no nSmoothInternal(other fork)/quality-threshold workaround/newengine/MCP/dependency. GPL-3.0-or-later source, dictionaries, edge mesh and native outputs hash-bound; physical pressure/wall-treatment acceptance remains open. See evidence/plenum-native-feature-mesh.json.

Layer-coverage false-positive gap: reuse pinned native OpenFOAM12 foamDictionary rather than adding a dictionary parser. Actual final layer field is read(case-cwd/relativepath workaround), and thin declared-count assess_layer_coverage separately rejects the real MeshOK/zero-layer result. Fourteen related tests including five new controls pass; native file/boundary/helper hashes retained. No new engine/dependency/MCP/height/area/yPlus or pressure acceptance. See evidence/plenum-layer-coverage-gate.json.

Current source system milestone: existing IFC graph + Graphviz13.1.2/EPL2 + rectpack0.2.2/Apache2 + native AutoCAD adapters reused for three actual A1 sheets; 598 reopened labels and 80 flow strings independently matched. No port-routing prototype shipped. See cad/CURRENT_SYSTEM_DRAWINGS.md and evidence/current-system-drawings.json.

ADPI actual spatial gap: existing pinned SciPy1.18.1/BSD3 differential_evolution (source04134c8c..., licensef0f5c56...) reused through private project composition with existing Shapely2.2.0 allocation/source-ray and fluids1.3.1 catalogue/source-curve helpers. No new optimizer/dependency/general agent capability. Two bounded spatial families execute with fresh80cell allocations; final source-based9parameter refinement preserves exact area/flow but fails35terminals. Rejected, not extended/adopted/drawn. See evidence/adpi-spatial-layout.json.

Alternative diffuser source gap: existing pypdf7.0.0 and isolatedPyMuPDF1.26.7 source-coordinate paths reused for official2024Krueger1240/51240 sources (performance92ce989d..., dimensional76d68bc8..., mini2654a6e3...).90rows/360throw triplets pass1530independent scalar checks. Source sheets stayprivate; no new parser/engine/MCP/dependency/general capability. Both userKSelect repos read-onlyHEAD3eecd371, README1400-only/noADPI; not extended/restarted. Published data cannot cover both flows for57of80terminals and ownADPIchartload20doesnotcovercurrent~53.92. No source transfer/adopted candidate. See evidence/modular-core-source-check.json.

Actual current-course native gap closed through unchanged user toolkit3eecd371/Apache2+CLI-AnythingNOTICE, supported1400performanceCLI.49native GRD10.0.2 reports (2critical+47remaining) cover160operating/640directioncases; independent existingPyMuPDF1.26.7 native-coordinate reads vs toolkitpypdf parsing give2401scalarchecks, Decimal640originalcataloguethrows reconcile. NearestCFM, finite display, unknown pressuretype/NCdash and actual load-domain limitation retained. No newengine/dependency/generalMCPcapability or unit tests; thirdrepo trackedtree clean. Actual12page report changed3/11viewed, allotherpagespixelidentical. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CURRENT_COURSE_KSELECT.md).

Native terminal-pressure follow-up reuses the unchanged 49 user-toolkit reports, existing isolated PyMuPDF coordinate reader and fluids1.3.1 interpolation. Official publisher Reports and Printouts identifies total pressure; actual guide a1-8 describes at least1.5D upstream stations, not proven current installation. Fresh490native pressure-cell checks,160Decimal interpolation and160saved-CSV budget-change checks pass. Source IFC/budget unchanged, all84gaps retained. No new software run/engine/dependency/CAD/MCP capability. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CURRENT_NATIVE_TERMINAL_PRESSURE.md).

Source-informed transient gap: official DOE2013 Beach/Prahl/Lange report07b071a5... actual pages20/21 viewed; standardk-epsilon/oscillatory-flow methodology reused as motivation only, limited qualitative validation not current pressure data. Existing pinned OpenFOAM12 incompressibleFluid/PIMPLE, standard epsilon/k/nut wall functions and native surfaceFieldValue/yPlus engines used without new dependency/solver/parser/MCP. Separate142480cell20physical-step case actually runs28.547s; source mesh hashes preserved, finite142480cellfields/5nativefluxchecks/nativepostprocessorfieldhashes pass.0.005s is only2.05percent residence; pressure/model/wall/time-grid acceptance remains open. See evidence/plenum-transient-startup.json.

Native OpenFOAM12 extrudeMesh (GPL-3.0-or-later) now executes retained-core four-outlet extension on the actual quality-passed plenum. Thin private source-face mapping preserves original measurement stations; native full check passes. No replacement mesh engine/dependency or extended pressure acceptance. Pins and executed evidence: [outlet extension](../evidence/plenum-outlet-extension.json).

Fixed-step physical-time history diagnostics now reuse existing pinned NumPy2.5.4 trapezoidal quadrature through a small strict native reader. Actual five981-row project histories match24prior statistics; no new CFD engine or acceptance gate. See [scope](../simulation/OPENFOAM_TRANSIENT.md).
Explicit service partitions reuse pinned Shapely2.2.0/BSD-3-Clause clipping+union and existing air_load composition, adding ID/basis/partition validation rather than a new allocation engine. Python API only; unchanged CLI/MCP. Actual64candidate geometry+192area/flow values match independent strip calculation;11targeted tests pass. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/EXPLICIT_SERVICE_PARTITION.md).

### IfcOpenShell invalid-file cleanup

The isolated suite at `21bc26f` finished with 1,760 passed, 246 skipped,
835 passing subtests and two warnings. Both warnings reproduced with
IfcOpenShell 0.8.5 on Windows in the original failed-producer controls.
The malformed text fixtures fail the IFC parser as expected, and the native
drawing tasks remain pending. The wheel's Python file constructor assigns
`wrapped_data` before checking the parser status, then raises before
registering the file pointer. Its finalizer subsequently tries to remove
the absent registry entry and emits a `KeyError`.

Reproduce with `python -m pytest tests/test_ifc_native.py
tests/test_ifc_route_drawing.py -q -W error::pytest.PytestUnraisableExceptionWarning`.
This diagnostic run reported two warning-as-error failures, 11 passes and
two native-host skips. Retain the invalid-input controls and the pinned
reader while evaluating any upstream fix. Similar upstream cleanup context
is recorded in [IfcOpenShell issue 5457](https://github.com/IfcOpenShell/IfcOpenShell/issues/5457),
which covers a different streaming failure.

The drawing and route-drawing paths now check the pinned 0.8.5 native
parser status before wrapping a saved SPF file. The native parser still
runs once and successful results use the normal Python file interface.
Other formats and versions retain their normal open path. A repeat with
both drawing suites and `tests/test_ifc_drawing.py`, with cleanup warnings
treated as errors, passed 20 tests and 16 subtests with two native-host
skips. This mitigation covers these drawing readers.

With `BSA_TEST_AUTOCAD=1` on the same Windows host, the three suites passed
22 tests and 16 subtests with warnings treated as errors and no skips.
The two native tests checked saved DWG reopening, IFC identity links, and
50 mm or 60 mm plotted references within 0.2 mm. Visual plot review was
still pending in the test receipts.

A retained single-sheet plot regenerated from the repository circular-elbow
fixture was visually reviewed after native reopening. The complete route,
both straight legs, the elbow outlines, the three callouts and the scope
note are visible within the page. The leaders and callouts do not overlap.
The reviewed PDF SHA-256 is
`9343b887ace1329ff8750b6eebbca10056e0e80f43317464adcc3eb18918195f`
(without the space). This review applies to that synthetic sheet only.
