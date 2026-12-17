# Engineering calculations and upstream sources

[Reuse survey](../REUSE_SURVEY.md)

## Reuse survey — 2026-11-09

The current coursework refinement reuses existing air_layout_study geometry,
Shapely2.2.0, explicit fixed service cells, all49unchanged K-Select conditions
(Apache-2.0 toolkit commit3eecd3710e976927c4b7c639900e833d12150453),
ezdxf1.4.5(MIT), guarded native export/plot/preservation and VAV schedule adapters,
and ReportLab4.4.9 vector figures. No new solver or ADPI engine is added. Actual
native and numeric evidence: [refined delivery](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/evidence/refined-coursework-delivery.json).

A thin pinned node-order adapter now passes tests and all265741actual main-cell correspondence checks. No solver or pressure acceptance. See [node ordering](../simulation/CFD_NODE_ORDER.md).

An executed 30/60-layer axial bend comparison passes numerical checks, with pressure change about0.061% but unresolved conditional velocity discrepancy. No full grid independence. See [axial follow-up](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/DEVELOPED_BEND_CHECK.md#axial-grid-follow-up).

The developed-inlet bend now passes complete numerical-window checks; conditional experimental discrepancy remains. See [bend check](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/DEVELOPED_BEND_CHECK.md).

A native developed reference inlet now passes terminal residual, flow, axial and export-flux checks. Actual bend validation and project pressure remain pending. See [developed inlet](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/DEVELOPED_REFERENCE_INLET.md).

Two actual plenum layered meshes now pass independent boundary/port checks. A thin adapter removes only proven internal wall markers while preserving volume connectivity and coordinates. Pressure remains unaccepted. See [mesh boundary verification](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CFD_MESH_BOUNDARY.md).

Two current plenum geometry families now have source-native air volumes with independent volume, five-port and material-overlap checks. Pressure remains pending. See [plenum air domains](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/PLENUM_AIR_DOMAIN.md).

Saved CFD native-line probes now execute on a frozen upstream bend field with complete mesh/node binding and host/output controls. Experimental agreement and project pressure remain unaccepted. See [native probes](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CFD_NATIVE_PROBE.md).

Actual CFD geometry reuses IfcOpenShell 0.8.5, isolated Gmsh 4.15.2 and official SU2 8.6.0 Windows OpenMP. Fifteen real air solids fuse and mesh; RANS is not converged or accepted. Pins and licenses: [CFD air domain](../simulation/CFD_AIR_DOMAIN.md).

Actual164body constant-core candidate reuses pinned compound/transition native,
source prescribed-flow, cap, bounded-table and AutoCAD adapters.22queries execute;
no new dependency/engine. Primary5-35 equal opposed areas required revising the
unequal-cross trial. Component support does not resolve69.416mmclose-coupling.
See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CONSTANT_JUNCTION_CORE.md).

The existing native inventory/tree, source-prescribed flow, bounded fitting-table,
pressure ledger and isolated native CAD engines now compose on the actual
reduced-branch network copy. No new solver is introduced. One plateau-only
maximum-flow elbow binding is extended to the same publisher lower-Re row for
minimum flow, with independent arithmetic; no extrapolation. The project-scoped
trial is not a registered common MCP producer. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/REDUCED_BRANCH_NETWORK.md).

Reduced-branch sharp tees reuse the original rectangular tee template, pinned
IfcOpenShell0.8.5 ShapeBuilder/Boolean APIs, Manifold3D3.5.4 and existing
SciPy bounded source lookup. No engine/table database is copied. The prior
hvac-pressure rounded-branch source is not substituted for sharp geometry.
Thirteen real local candidates, one supported source query and actual native
local DWG/PDF execute; full-network merge remains pending. See air/REDUCED_BRANCH_TEE.md.

Existing pinned OpenStudio3.11.0/EnergyPlus25.2.0 now execute through the unchanged
energy adapter;14formerly failed/error cases pass targeted re-execution. No new
solver or package is introduced. K-Select/GRD now execute, but their dedicated MCP
is deferred to the user separate folder. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/ENERGY_RUNTIME_RECOVERY.md).

Manufacturer ADPI comparison reuses pinned MIT pdf2plot linear calibration,
existing native LINE splitting in the isolated PyMuPDF1.26.7 runtime, source
polygon/service allocation and fluids terminal interpolation. No comfort solver
is invented. Actual365points/54performance rows and48sampled neck/layout pairs
replay; no whole-layout pair passes the declared diagnostic. K-Select13.3.54
was then sourced from the official site, hash/signature verified and statically
inspected; no install/run or integration is claimed. See air/MANUFACTURER_ADPI.md.

Actual VAV placement revision reuses Shapely 2.2.0 rectangle centroids and existing
source-native topology checks, fluids 1.3.1 finite candidate sizing and the pinned
MIT U-C4N AutoCAD backend. The gap is source-preserving relocation and preventing
longer trunk sections from worsening the existing straight-friction diagnostic,
not another optimizer, pressure solver or CAD transport. Ten groups move, three
inherited sections resize, all twenty path estimates are nonincreasing and native
DWG/A1 visual checks execute. No dependency is added; see air/VAV_RECENTER.md. Original
IFC/pressure/report scenarios are retained separately; full engineering is open.

VAV connection tables reuse the already pinned MIT ezdxf 1.4.5 writer, existing
source/native terminal inspector and isolated AutoCAD save/reopen/plot adapters.
The actual gap is a readable group-level maximum/minimum flow and planar-length
handoff, not a drawing transport or numerical engine. No additional upstream
package is needed. Actual 20-group/80-terminal native execution, independent
coordinate/flow/cell checks and inspected A4 output are in air/VAV_SCHEDULE.md.
Installed length, hardware and complete engineering acceptance remain pending.

Round-duct graphical comparison reuses the pinned MIT raster calibrator and the
existing fluids1.3.1 equivalent-round engine. It replays original manual points,
then compares declared diameter/flow endpoints without another friction solver.
Automatic black-curve separation remains unsupported; overlap is not acceptance.
Actual two-point execution and fourteen related tests are documented in
docs/air/ROUND_DUCT_CHART_CHECK.md.

Raster chart gap survey: dilawar/PlotDigitizer at8e0613a712b9a086fcf0cb2ffaeceea666c0a26c
(GPL3) documents single-trajectory limitations; dense same-colour friction curves
are not a verified automatic extraction target. WebPlotDigitizer at
3a3ecb11606945d0701c8a488777e6861be70056 (AGPL3 frontend) supplies an interactive
alternative, not an executed CLI integration. Huang Jianing's MIT scientific-plot-
digitizer at165b2b3e954e7185359e37f274d9c2dc5b1304f6 has a small independent
axis-calibration function. Its unmodified script/license are retained and pinned;
only pixel_to_data is reused through a source-bound manual-point adapter. Actual
log-axis tick conversion executes, not automatic curve extraction or full upstream
skill installation. See workflow/RASTER_CHART_POINTS.md for evidence and limitations.

Remaining-review scheduling reuses delivery.assess effective review states and
workflow_status dependency/input diagnosis. No new solver, parser or dependency
is introduced. The gap was that reviewed manual obligations remained in the
execution recovery list with no separate remaining-review queue. Source records
and original execution gates stay intact; see docs/workflow/DELIVERY_REVIEW.md.

Tool-change HVAC replay reuses hvac_project source/method inventory and config
creation, the common source-requirements provider, workspace validation and the
existing full package runner. The actual gap was stale-tool versus changed-data
diagnosis and fresh requirement binding, not another engine. Private-project
native/report replay was executed; see air/HVAC_REFRESH.md for aggregate evidence.

HK shared-model release reuses existing electrical_paths same-phase calculation,
electrical_regulations and the pinned 2025 EMSD rule pack; no new solver/package.
The actual input has L1/L2 circuits, so explicit dedicated-return group glue is
needed rather than relabelling phases or assuming unavailable neutral/impedance
data for a phasor solver. Official index and fresh PDF bytes were checked; native
positive and blocked controls executed. See power/COUPLED_HK_ELECTRICAL.md.

Native shared-model delivery reuses existing ifc_native/native_cad/cad_intake/
cad_overlay/cad_sheet and installed AutoCAD Core Console. The gap was dependency
composition and native method/runtime pin coverage, not another DWG engine.
Actual saved/reopened DWG, fixed-scale PDF and full-page visual inspection were
executed; upstream/host licensing is unchanged. See workflow/COUPLED_NATIVE_HANDOFF.md.

Shared pump/electrical handoff reuses existing source intake, engineering_handoff,
water model sizing, pump solving, GUID/port binding, native clash and saved-IFC
drawing adapters. Explicit measure/unit writing is thin IfcOpenShell API glue,
not a new engine or dependency. Installed IFC4 schema declarations were inspected
and saved units/schema/scale controls executed. See workflow/COUPLED_HANDOFF_UNITS.md.

Engineering handoff reuses project_start/workflow_draft, workflow validation,
the requirements inventory module, executor and diagnosis. The existing engines
already execute the scoped electrical/air/water/IFC tasks; the actual gap is
host-interpretation-to-task glue, not another solver or external package.
No new dependency or third-party code is added. See workflow/ENGINEERING_HANDOFF.md.

Catalogue recovery reuses circular_fan_selection and its shared preference
screen/fluids solver, requirements source inventory, workflow execution and
dependency diagnosis. Thin plan/provenance glue is needed; no new engine or
dependency. See workflow/CATALOGUE_ITERATION.md for executed evidence and limitations.

Recovery scheduling reuses workflow_status diagnosis, delivery.context integrity
and declared dependencies. No new engine/dependency is needed. Saved positive
and no-feasible workflows and 29 tests exercise conditional recovery waves.
See workflow/RECOVERY_SCHEDULE.md and evidence/recovery-schedule.json.

Saved stub geometry and flow now feed the existing fluids straight-friction
engine with density inherited from the original room balance. Two actual
provider results match;short-duct development,entry/joint losses and whole-system
acceptance remain pending. See air/SPATIAL_STUB_FRICTION.md.

Retained coordination failures now enter the existing source-backed action queue
with native element/port evidence and affected requirements. Two actual diagnoses
retain6interface requests each;disabled source creates none. No repair or waiver
is applied. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/COORDINATION_RECOVERY.md).

Short-stub authoring and exact-model consumers now run automatically. Two actual
14element studies retain6interface clearance failures under the unchanged
synthetic policy;required review blocks,12requirements remain. See
[historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_STUBS.md). No new engine or automatic contact waiver.

Verified inlets now feed explicit hollow short-duct studies through the existing
circular-wall engine. Two actual6stub cases preserve native geometry/flows and
directed coincident links;upstream ends,physical openings and full-network
acceptance remain pending. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_STUBS.md).

Logical inlet authoring now executes in workflows,and coordination/preview
resolve the exact augmented IFC. Native/MOOSAS/disabled trials preserve11
requirements;valid old-model substitution rejects. Physical joints/network and
full acceptance remain pending. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_MODEL.md).

Terminal envelopes now accept source-classified logical inlet ports and declared
air-system groups through existing IFC APIs. Native/MOOSAS cases preserve
identical port identities/geometry and original entities;physical joints and
complete design stay pending. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_INLETS.md).

Saved terminal IFC now has source-bound multi-view visual diagnostics using the
existing renderer:blue foreground,transparent original context and explicit
port roles. Two provider images match;side-view label overlap and full BIM/design
acceptance remain pending. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_PREVIEW.md).

IFC terminal envelopes and full-model coordination now execute as inherited
automatic tasks. Native/MOOSAS/disabled workflows preserve10requirements;real
collision controls retain failure and final manual review stays pending. See
[historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_COORDINATION.md). Reuses existing authoring/clash tools.

Terminal-envelope coordination now inherits the exact authored IFC and reuses
existing full-model triangle/Boolean checks. Two actual8element studies pass
the declared synthetic policy;deliberate overlap fails and original findings
remain unwaived. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_COORDINATION.md).

Verified spatial terminal positions/flows now author source-classified IFC
envelopes while preserving original concave rooms and every source entity. Two
actual provider chains pass native geometry/schema replay;visual BIM,ports and
full engineering remain pending. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_IFC.md).

Native AutoCAD now executes as an inherited automatic spatial-drawing task.
Four actual scenarios verify production/runtime/source gating;9requirements
remain and full manual review stays pending. A backend-order label defect was
found visually and corrected. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_NATIVE.md).

Spatial schematics now separate terminal IDs from a keyed airflow schedule and
include legend/scope notes. Actual AutoCAD1:75PDF inspection resolves the prior
small-text/overlap findings for one synthetic sheet;full engineering stays pending.
See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_DRAWING.md). Reuses existing ezdxf TEXT,not a new engine.

Actual AutoCAD save/reopen and fixed-scale PDF checks now run on spatial airflow
schematics through existing adapters.24entities reconcile;visual review flags
small text,so sheet/engineering acceptance remains pending. See
[historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_NATIVE.md).

Source-bound DXF drawing now runs inside the automatic spatial/HVAC workflow.
Native/MOOSAS/disabled scenarios verify exact producer binding and execution
gates;all8requirements remain and final manual review stays pending. See
[historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_DRAWING.md). No new engine or dependency.

Verified spatial allocations now produce editable metre-unit DXF room/terminal
airflow schematics through pinned ezdxf. Saved geometry/flow replay and two actual
preview checks execute;native DWG,physical layout and full design remain pending.
See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_DRAWING.md).

Studied terminal candidates now materialize as complete new workflow plans with
all original requirements and dependencies preserved. Native/MOOSAS replays pass
the scoped numeric chain while manual engineering review remains pending. See
air/SPATIAL_TERMINAL_CANDIDATE_PLAN.md.

Explicit terminal candidates now rerun existing allocation/performance engines
against the same verified room balance. Native/MOOSAS synthetic trials remove
two catalogue-range gaps without changing total airflow or accepting the design.
See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_REVISION.md).

Inherited terminal flows now query pinned product T0.25/Ps/Pt tables through the
existing fluids-backed calculator. Native/MOOSAS trials agree and retain two
out-of-range cases as pending;ADPI/product/installation/full acceptance remain
unverified. Twenty-five related tests pass. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_PERFORMANCE.md).

Spatial balance-to-terminal gap: reuse existing air_allocation.prepare,
air_load and the Shapely nearest-centre partitioner. Add whole-boundary handling
for one terminal,source-classified positions/turndown,and exact inherited room
balance/geometry binding. No new solver. Two actual provider chains,disabled
controls,independent Decimal checks and22related tests pass. See
[historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_ALLOCATION.md);ADPI/installation/full design remain pending.

Geometry-to-HVAC balance gap: reuse existing verified neutral-space providers,
air_load.calculate and workflow/delivery source checks. Bind geometry-derived
area only;preserve the other five classified quantities. No new solver or
simulation engine. Three actual workflow scenarios and19distinct related tests
pass,with independent Decimal arithmetic and source/method rejection controls.
See air/SPATIAL_AIR_BALANCE.md;detailed room load and full acceptance remain pending.

Polygon provider replacement gap: reuse the already verified native
ifc_space_surfaces.prepare and pinned IfcOpenShell/Manifold/Shapely stack through
a thin registered provider. Preserve the same IFC/settings source contract and
consumer fields;declare no added native-adapter grid rather than claim MOOSAS
snapping. Actual same-request replacement yields equivalent geometry and identical
bound lighting inputs;25distinct related tests pass. No new solver/dependency;
shared extraction is not independent validation. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/POLYGON_PROVIDER_REPLACEMENT.md).

Recognition project-workspace gap: reuse existing workspace.allowed host policy
in common workflow request discovery and the already verified MOOSAS worker/
providers. Keep upstream/dependency installations repository-local and pin the
workspace policy;no solver/runtime replacement. Twenty-three related tests and
an actual temporary external-project trial pass scoped checks. See
workflow/PROJECT_WORKSPACE.md;universal external-adapter support remains unfinished.

Direct native recognition dispatch gap: compose the existing ifc_space_surfaces
and moosas.surface-room-recognition through a thin registered provider and reuse
module_exchange orchestration. Source tolerances,frame,GUIDs,raw IFC pins and
nested evidence are preserved. Three actual IFC-to-LPD workflows and25related
tests pass;no new kernel,solver or framework. See bim/IFC_SPACE_SURFACES.md.

Native IFC recognition intake gap: inspect existing thermal_binding/box_geometry,
cad_ifc/solid_clash and reuse IfcOpenShell0.8.5 world-SI meshes,Manifold3D3.5.4
closed-solid validation,Shapely2.2.0 planar unions and NumPy2.5.4. A thin vertical-
prism adapter emits source surfaces/expectations;the existing MOOSAS provider
replays native source extraction. No new kernel or solver. Actual saved concave
three-space trial and19distinct related tests pass;see bim/IFC_SPACE_SURFACES.md.

Recognition workflow/LPD gap: existing module_exchange dispatch already supports
the registered recognizer. Reuse that runner and extend only the existing office
LPD area consumer to validated polygon payloads;no new regulator or solver.
Five actual official-source-pinned workflows and24related tests retain exact
geometry IDs/areas,breaches,unknown facts,missing files and disabled gates. See
bim/MODULAR_SPACE_RECOGNITION.md;full engineering/conformity remains unfinished.

Common recognition boundary: wrap the already executed pinned MOOSAS probe and
existing Shapely source-boundary checker in the trusted module runner. Add a
polygon-space contract rather than forcing nonrectangular rooms into box fields.
No new geometry engine/dependency;Apache-2.0 attribution remains. Three actual
standalone provider trials and23related tests pass. Runtime scope and missing
workflow/thermal consumers remain explicit in bim/MODULAR_SPACE_RECOGNITION.md.

MOOSAS coordinate fidelity follow-up: source inspection found geom.POINT_PRECISION
controls importer quantization and recognition snapping. Add an explicit process-
local host grid option to the existing probe,restoring it after native reload or
failure. No new engine,upstream file patch or relaxed acceptance tolerance.
Actual finer-grid rotated/notch trials now pass source correspondence and eight
tests retain default/failure/closed/open controls. See moosas-transform-finer-grid
 evidence and examples/moosas-transform/README.md;arbitrary geometry remains unproven.

Recognition fidelity gap: reuse existing pinned MOOSAS transform and Shapely2.2.0
Hausdorff/symmetric-difference operations through a thin source expectation check.
No geometry kernel or solver added. Actual concave,rotated and narrow-notch
trials distinguish completed recognition from geometry correspondence;16related
tests pass. Rotated rounding and small-feature upstream failure remain explicit.
See evidence/moosas-transform-boundary-check.json.

MOOSAS recognition gap: inspected transform.pipeline,CCR generation,assembly,
GEO importer and configure_model_resources before implementation. A thin probe
calls the existing pinned upstream pipeline,with explicit geometry-only catalogue
selection and native XML reload. Four actual cases retain default catalogue
failure and verify1/2/0recognized spaces against synthetic expectations. No new
geometry engine or dependency;Apache-2.0 notice retained. See
examples/moosas-transform/README.md and evidence/moosas-transform-probe.json.

Workflow allocation gap: reuse the registered classified-air-allocation provider
and existing downstream allocation.json contract through a thin source-bound
bridge. Host provider selection,disabled/failure gates and delivery replay now
execute;no solver/dependency added. Actual external coursework passes four stages
without a native host;48related tests pass. Full engineering acceptance remains
pending. See air/MODULAR_AIR_ALLOCATION.md.

Common airflow allocation gap: wrap existing air_allocation/air_load/service_areas
and pinned Shapely2.2.0 behind the existing trusted module runner. No new engine
or dependency. Preserve original classified-source result with source replay and
a typed thermal-kW/L/s terminal projection. Actual80terminal result matches the
legacy workflow exactly;41related tests pass. Workflow dispatch and full room/
ADPI/native/engineering acceptance remain unfinished. See air/MODULAR_AIR_ALLOCATION.md.

HVAC requirements replay gap: reuse requirements_binding.bind and the existing
workflow requirements_result option through thin package/configuration arguments.
No parser, solver or dependency added. Complete source/artifact pins and exact
plan identity survive configuration replay;28related tests pass and an actual
private configuration loads. This configuration trial does not establish full
package execution or engineering acceptance. See air/HVAC_PROJECT.md.

HVAC package orchestration gap: reuse the existing workflow executor, dependency diagnosis, delivery template, source-bound HTML report and pinned ReportLab renderer. A thin CLI adds navigation, artifact hashes and retained stage errors; no new engine or dependency. Actual native coursework execution and synthetic upstream-failure controls pass. Full engineering and requirement acceptance remain separate. See air/HVAC_PACKAGE.md.

Rectangular bend pressure gap: extend existing finite circular route/arc/K reconciliation through section-aware rectangular helpers, preserving the fluids engine and native saved wall inspector. Source face frames check width/height roll and opposed normals; per-piece excess K and true arc lengths avoid duplication/chord substitution. Actual three-piece native pressure/coordination and saved-K/normal/roll/low-pressure controls pass; no new solver or inferred circular fitting K. Native fan flow rederivation removes only derived aggregate K before rebuilding it from source pieces. Catalogue bend redesign/drawings and real product/fabrication acceptance remain pending.

Rectangular finite-bend geometry gap: inspect existing circular-elbow arc reader and pinned IfcOpenShell standard swept-profile support; IFC4 documentation confirms the profile/revolution local-plane contract. Reuse native hollow rectangular profile plus IfcRevolvedAreaSolid, existing source BIM/ports/schema validation and native through-bore/Manifold mass checks through a thin analytic adapter. Actual signed-axis native cases and mutation controls pass without mesh repair/tolerance changes; no new kernel/dependency. Pressure K/joint-roll/assembly/drawing and full acceptance remain pending. See air/RECTANGULAR_ELBOWS.md.

Combined rectangular HK delivery: compose existing source stage, native sizing/pressure, fan-rule binding, coordination, independent DXF audit and guarded AutoCAD/PDF adapters. Refactor the earlier demo into stage/run without changing its default behavior; no new engine/dependency. Actual positive produces reopened/inspected native sheet; exceeded/unknown rule branches stop before authoring, and missing-CAD remains distinguishable in tests. Real fan inventory, controls, installation and full acceptance remain pending. See air/HK_FAN_POWER.md.

Native fan-rule flow gap: reuse rectangular port-chain derivation, saved wall/port inspector (extracted as inspect_saved), fresh fluids-backed calculation, numerical input hashes and the existing fan-power pack. Thin denominator binding forbids independent airflow overrides and requires explicit whole-supply meaning; workflow retains same-producer drawing gates/artifact pins. No new solver/engine. Actual 2000 L/s native model and pass/exceeded/unknown correspondence cases plus mutation controls executed; motor/inventory authenticity, operating point and full acceptance remain pending.

HK fan-power gap: reuse the existing versioned regulation evaluator, official-source fetch/hash checks and generic workflow gates through a thin base CAV/VAV method. Reviewed official BEC 6.7.1–6.7.3/6.7.5 and TG 6.7(a)(i) source pages; both fresh PDFs match pinned hashes. Explicit drawn electrical motor power/inventory/flow/exemption assertions are required; no pressure solver, Q*pressure motor estimate or new rules engine. Actual five-case fact workflows retain exceedance/missing/exempt/adjustment blocking; native fan/flow binding and full acceptance remain pending. See air/HK_FAN_POWER.md.

Rectangular independent-audit gap: reuse existing raw DXF space-marker preservation and pinned ezdxf reader/text-box guards through a thin saved-entity comparator. Expected rectangles/axis/notes come from source-checked native records; no writer execution or success flags inside audit. Both saved DXF and native reopened export pass actual 11-entity checks; geometry/text/GUID/visibility mutation controls reject. No new engine/dependency; actual PDF review and full acceptance remain separate.

Rectangular sheet gap: existing ifc_views extracts circular hollow profiles and diameter labels, so it cannot be passed rectangular data unchanged. Reuse pinned IfcOpenShell native rectangular checks, existing box validator, ezdxf snapshot/GUID reconciliation and guarded AutoCAD native-reopen/PDF-scale adapter through a thin outer-envelope projector. No new engine/dependency. Actual same-model clash-gated native sheet/PDF inspection passes; failed coordination blocks before authoring. Diagnostic notes, not hidden-line or complete installation drawings.

Rectangular coordination gap: expose existing source-bound native producer paths to generic IFC readers and reuse existing triangle-clearance/Manifold Boolean engine unchanged. Extend existing in-memory artifact pinning to rectangular model/binding producers and check around inherited clash. Actual clear/intrusion synthetic envelope workflows and byte-mutation integrity control executed. No new dependency or collision algorithm; product fidelity, complete obstacles and installation acceptance remain pending.

Rectangular automatic revision gap: reuse circular network_model_design's baseline/selection/rebound and semantic GUID comparison pattern, existing rectangular finite search, native hollow-wall author and saved port/pressure binding. Thin width/height/wall-aware resize preserves fixed endpoints and retains space-based rejections; no new optimizer/kernel/solver/dependency. Actual selected native rerun and no-feasible/space controls pass; real product, clash, finite fitting and full acceptance remain pending.

Rectangular model-binding gap: extract small section-aware hooks from existing network_binding port-chain derivation/reconciliation while preserving circular public contracts. Reuse actual rectangular native geometry inspection, pinned IfcOpenShell/Manifold, source BIM author and fluids pressure calculator; no new topology/pressure/geometry engine. Actual positive and low-pressure workflows plus saved-profile mutation blocking pass. Source-derived dimensions are matched to saved native walls; automatic selected-model revision, finite junction physics and full acceptance remain pending.

Rectangular wall gap: reuse pinned IfcOpenShell 0.8.5 standard hollow rectangular profile/extrusion through the existing BIM author, stable identities/systems/ports/native reopen and schema/EXPRESS validation. Reuse circular closed-wall through-bore audit and existing Manifold mass/connected-solid check, not a new geometric kernel. Actual X/Y/Z walls and saved mutation controls pass; round-profile downstream network binding cannot be reused as if rectangular. No new dependency; fabrication, selected-network binding and installation review remain pending.

Rectangular selected handoff: reuse the existing pump-screening source-reconstruction pattern, workflow in-memory artifact pins and rectangular catalogue search/pressure engine. Thin selected_input validation rederives the ranked candidate, verifies saved bytes/source/rerun association and feeds the inherited saved input to fresh analysis. No new engine/dependency. Positive actual handoff and replacement/no-feasible/rewritten-hash controls pass; geometry and engineering acceptance remain pending.

Rectangular sizing follow-up: reuse the existing exhaustive network_design catalogue validator, enumerator/ranker, baseline/candidate reporting and selected rerun, plus the pinned fluids rectangular pressure adapter. Small internal hooks carry section dimensions/calculator without changing circular public contracts; no new optimizer, dependency or upstream source. Actual 27-candidate selected rerun and no-feasible workflow controls retain rejection evidence. Fixed local-K/route and correlation applicability remain assumptions requiring real sources. See air/RECTANGULAR_AIR_NETWORKS.md.

Rectangular air-network gap: inspected existing fluids 1.3.1 friction API (no dedicated rectangular correlation exposed) and official ASHRAE duct-design section 3.1/3.2. Reuse pinned MIT fluids Colebrook plus the existing tree/topology/budget/output code through a thin actual-area/hydraulic-diameter adapter; no new pressure solver/dependency. Turbulent noncircular approximation requires sourced applicability and level constant-density air; laminar/transition and nonlevel cases reject. No copyrighted fitting data copied. Actual positive workflow and negative target/unsupported controls executed; full geometry, fan and HK acceptance remain pending. See air/RECTANGULAR_AIR_NETWORKS.md.

Plan bootstrap gap: compose the existing pinned pypdf/Word extractor, document-bundle identities, workflow plan schema and unresolved-input gates; no new parser, model service or orchestration engine. The thin scaffold preserves every extracted passage and leaves interpretation blocked, rather than claim generic automatic engineering planning. Real semantic decomposition and adapter selection remain host-agent work.

Recovery handoff follow-up: reuse the existing workflow executor, source/byte validation and dependency-root diagnosis, rather than introduce another orchestration engine. The thin grouped action queue carries full affected requirement records and existing scope/evidence/input blockers. No new engine/dependency; declared graph roots are not engineering cause diagnosis or automatic repair.

Phase-balance workflow follow-up (2026-11-10): the existing rule evaluator and current binding now form registered `three_phase_regulations` prerequisites for `three_phase_drawing`. A new explicit coverage snapshot detects the scheduled partial module. Actual positive native output, exceeded/missing-basis blocking and altered/mismatched producer/gate rejection are verified without adding another engine. Full conformity stays unresolved. Earlier standalone-only notes are historical.

Hong Kong phase-balance follow-up (2026-11-10): reuse the existing generic `bsa.regulations` evaluator and pinned pandapower study evidence for selected BEC 2024 clause 7.6.3. Official primary PDF definition/limit pages were visually inspected; source hashes, explicit protective-device rating and RMS/model applicability are retained. No new rules engine is built. The standalone calculation binding is tested; workflow/coverage-catalog integration and full compliance remain pending. See power/HK_PHASE_BALANCE.md.

Native electrical workflow follow-up (2026-11-10): `three_phase_drawing` now inherits the verified study, invokes existing Graphviz/ezdxf/AutoCAD adapters and carries native plots/schedules into requirement evidence. Actual one-invocation numerical-plus-DWG/PDF execution passed its two technical tasks; full engineering review stayed pending. Missing runtimes, failed targets, replacement project inputs and altered producer bytes are tested blockers. Earlier standalone-only notes describe the previous milestone.

Electrical schematic gap (follow-up 2026-11-10): reuse the existing official-portable Graphviz 13.1.2 CLI for graph layout, pinned by executable hash, plus already pinned ezdxf/AutoCAD/Poppler adapters for CAD and review. The original electrical binding checks source/result identity, graph endpoints/labels, native entity/XDATA correspondence and paper reference. Actual DWG reopening and rendered PDF inspection passed for the synthetic three-bus fixture. Graphviz uses EPL-2.0; external binaries are not vendored. See power/THREE_PHASE_DRAWINGS.md. This is a standalone calculation schematic/schedule operation, not complete installation drawings or protection/code acceptance.

Three-phase follow-up: workflow kind `three_phase` now invokes that pinned isolated runtime through a fixed repository runner and validates source, version, numerical and target evidence. Actual positive, overload, missing-runtime and deliberately contradictory-report tests are executed; standalone-only notes below are historical. CAD/BIM, protection and local-code acceptance remain pending. See power/THREE_PHASE_NETWORKS.md.

The selected pandapower 3.5.6 engine now also powers an original thin [source-bound network adapter](../power/THREE_PHASE_NETWORKS.md), with actual three-bus radial/mesh, nonzero reactive demand, native-model reload, overload and result-corruption checks. It reuses upstream network creation/serialization/solver APIs; independent source correspondence and electrical residuals are repository glue. It is standalone, with workflow, CAD/BIM, protection and Hong Kong rule integration still pending.

Three-phase electrical gap: upstream pandapower 3.5.6 (BSD-3-Clause) is now installed in an isolated runtime with exact Windows/Python 3.12 package-artifact hashes. Its existing `runpp_3ph` engine actually solved balanced, unbalanced and overloaded two-bus synthetic cases. Independent voltage/current/power/loss checks and deliberate result-corruption controls passed; the overloaded target remained failed. See [trial scope and evidence](../power/THREE_PHASE_TRIAL.md). Reuse this engine when developing a source-bound three-phase adapter rather than implementing another power-flow engine. No production workflow integration, arbitrary-network verification or complete electrical acceptance is established.

User preference: actively reuse existing CLI/MCP tools and engineering libraries before implementing equivalent engines. GitHub/API snapshots are in research/reuse-candidates-2026-11-09.json. Commit pins identify researched source snapshots, not automatically installed software.

| Tool | Practical role and decision | Verified status |
|---|---|---|
| [IfcTester](https://docs.ifcopenshell.org/ifctester.html) / [source](https://github.com/IfcOpenShell/IfcOpenShell/tree/v0.8.0/src/ifctester) | Adopt official IDS information checking rather than invent an equivalent rules engine | Installed 0.8.5 with existing IfcOpenShell 0.8.5; real CLI positive and missing-property negative cases executed. Original thin bsa.ids_check reads JSON audit status because upstream returns exit 0 for both. LGPL-3.0-or-later source notice inspected; attribution retained. |
| [IfcMCP](https://docs.ifcopenshell.org/ifcmcp.html) | Official query/edit/shape/drawing MCP; prefer evaluating it before another bespoke IFC tool surface | Installed and protocol-tested in isolated tools/ifcmcp-runtime: the actual distribution is ifcopenshell-mcp==0.9.0 (the documentation name ifcmcp returned 404). Uses IfcOpenShell/IfcQuery/IfcEdit/Ifc5D 0.9.0 and MCP 1.26.0. Real stdio initialization, inventory, model loading, summary, pump/pipe selection, tree and reset controls passed; a sourced new pump property-set addition/save/reload also passed preservation checks. 2D floorplan/elevation attempts are blocked by host signing policy on the 0.9.0 OpenCascade geometry DLL (recorded Code Integrity events); no images produced. Broader editing/rendering remain unverified. See bim/IFCMCP_TRIAL.md. |
| [FreeCAD MCP](https://github.com/neka-nat/freecad-mcp) | MIT bridge candidate for driving parametric FreeCAD, inspection and existing workbenches | Source snapshot/license detection recorded; not installed or runtime verified. |
| [Dodo](https://github.com/oddtopus/dodo) and [OSE Piping](https://github.com/rkrenzler/ose-piping-workbench) | Priority next geometry evaluation: pipe/fitting components and connection operations; directly relevant to remaining finite tee and pump-interface gaps | Dodo advertises LGPL-3.0. OSE README says GPLv3 while GitHub detects LGPL-3.0, so inspect file-level notices before copying. OSE default branch last push observed 2022-12-11; current FreeCAD compatibility not established. Pinned Tee.py API inspected and unmodified source checked out. Official FreeCAD 1.1.4 portable archive hash verified, but Windows Code Integrity blocks Part.pyd import before geometry execution. Prepared trial remains unexecuted; see cad/OSE_FREECAD_TRIAL.md. |
| [OpenStudio MCP](https://github.com/NatLabRockies/openstudio-mcp) | Reuse existing energy authoring/simulation tools and workflow guidance | Existing checkout already installed at 9f8b6bd0b5a58fd4f97cfd8b9f7393f222a1bb43; newer researched default head is separate. Existing energy evidence/notices remain authoritative; no silent upgrade. |
| [AutoCAD MCP](https://github.com/thewisekape/autocad-mcp) | Candidate live-CAD interface with IPC/COM/headless backends | Apache-2.0 detected; README capabilities not runtime validated. Existing native AutoCAD reopening/plot review gates remain required. No live user document was touched. |
| [Speckle Server](https://github.com/specklesystems/speckle-server) | Future model versioning, sharing and multi-tool collaboration | Research only; not deployment or proof of simultaneous DWG editing. README default Apache-2.0 has module exceptions and API license detection is inconclusive; review chosen components before deployment. |

## Adopted CLI reproduction

Install optional dependencies with `python -m pip install -e ".[ids]"`. Run `python -m bsa.ids_check examples/ids/pump-selection.ids path/to/model.ifc --out runs/new-ids-check`. This uses upstream IfcTester rather than reimplementing IDS. The example checks presence of four selection-provenance properties on pumps and requires at least one applicable pump. It does not validate curve physics, geometry, authentic source documents or Hong Kong statutory compliance. Empty/vacuous checks cannot pass the wrapper. Evidence: docs/evidence/ifctester.

Priorities: use upstream IDS now; evaluate FreeCAD/Dodo/OSE finite fittings next; use the verified isolated IfcMCP query trial and evaluate mutation/geometry separately; retain the already tested OpenStudio/EnergyPlus, WNTR/EPANET, Radiance, IfcOpenShell, ezdxf and Manifold runtimes. Custom code should focus on provenance, jurisdiction applicability, cross-tool data binding and delivery checks where existing tools do not supply the project contract.

The installed IfcOpenShell 0.8.5 ShapeBuilder bend/transition helpers and geometry.add_boolean API were inspected for fitting reuse. A separate executed equal-bore hollow-tee trial now composes upstream cylinder unions/difference and verifies the saved native mesh with pinned Manifold3D 3.5.4, independent volume and blocked-bore controls. See bim/IFC_TEE_TRIAL.md; this is not yet a production fitting/network adapter.

## Follow-up discovery — 2026-11-09

Latest native execution evidence supersedes the registration-pending notes below: Revit discovered the registered inventory command, but Windows Code Integrity blocked Bsa.Revit.dll at invocation (3077/3033). No inventory or native authoring ran. See [the captured events](../evidence/moosas-review/revit-native-policy-block.json). On follow-up inspection, CurrentUser/My contained no code-signing certificates. Microsoft's [Smart App Control signing guidance](https://learn.microsoft.com/en-us/windows/apps/develop/smart-app-control/code-signing-for-smart-app-control) requires a trusted-provider certificate for its signature trust decision; this is guidance, not proof that a particular certificate would satisfy this machine's recorded policy. A self-signed build or alternate loader is not an established deployment fix. No certificates, trust settings or security policies were changed.

### Executed follow-up and remaining native gaps

Runtime follow-up: installed Autodesk DynamoCLI 4.2.1.5887 was actually invoked on an empty, Python-free graph with process-local analytics/network disabled and repository-local data folders. It emitted an engine-startup assertion despite exit code 0; see `evidence/moosas-review/dynamo-cli-empty-probe.json`. The UI also rejected generated inventory graphs and later crashed after a failed load. Do not select either path as verified Revit inventory execution. The Python/C# inventory implementation itself has not yet run in the host.

The official [Revit 2027 add-in registration contract](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API/files/Revit_API_Developers_Guide/Introduction/Add_In_Integration/Revit_API_Revit_API_Developers_Guide_Introduction_Add_In_Integration_Add_in_Registration_html.html) documents `AllowLoadIntoExistingSession` and default discovery of newly added manifests without restarting. This offers a direct route to the already compiled original read-only command, avoiding a second custom bridge. Registration remains unexecuted pending the user's explicit exception for the single manifest outside the repository. Installed Add-Ins Manager DLLs alone do not prove SDK-style dynamic command loading; the built-in manager's enable/disable UI is a different capability.

The following supersedes the initial research-only MOOSAS status below. Detailed source hashes and trials are in [Revit/MOOSAS evidence](../bim/REVIT_MOOSAS_DIRECTION.md).

| Actual gap | Pinned upstream and reuse decision | Executed evidence and limit |
|---|---|---|
| Common spatial model and performance-model exchange | KLEGB/MOOSAS `dbf4eb6ed955a1ba9d5052ed0e1d4a9f3411a66c`, Apache-2.0; reuse MoosasModel/space/surface and XML/GEO APIs with original source-binding glue | Three saved IFC-space envelopes export/reload with GUID, per-space boundary and whole-face contact checks. Ordinary upstream IFC loading lost all three spaces in this trial; do not select it automatically. No thermal readiness or complete MEP acceptance. |
| Airflow project generation and native solver | Same MOOSAS pin; reuse bundled MoosasAFN adapter and NIST CONTAM rather than write a solver. CONTAM has its own public-domain notice | Synthetic network JSON generated. MoosasAFN.exe launch failed with WinError 4551; CONTAM was not attempted. Keep this provider unavailable for verified simulation. Source geometry contact does not establish an airflow opening. |
| Revit bridge/API-context execution | rui-branco/revit-mcp `0a99726d2fc95f71c24b373cbd74bda0d5e907d8`, MIT; useful ExternalEvent reference, no source copied or server installed | Source inspection found advertised pipe creation uses DirectShape cylinders, without native Pipe/connectors. It does not satisfy the native MEP authoring gap. Official Revit MCP tool coverage and Dynamo entry constraints are documented separately; installation is not inferred. |
| Native Revit pipe/fitting authoring | Thaynabarreiro/revit-hydro-designer `c08b5a0f12e40110e230338fce3e55c6781f302b`, MIT; inspect native API pattern, reject whole-project deletion and unverified connection fallback | Upstream not executed or copied. Original thin adapter calls installed Autodesk Pipe.Create and Extensible Storage APIs; it does not rebuild a BIM engine. C# compilation and offline diagnostics pass, but host creation, rollback and saved reopening remain unexecuted. |

Before extending these capabilities, identify the missing operation against this table and the detailed trial rather than repeating a broad tool search. Reuse an already verified path where its scope fits; an unavailable engine or insufficient upstream authoring function remains an explicit integration gap. Reassess newer releases only when they address that gap, and preserve the prior pin/evidence when evaluating an upgrade.

The user's [MOOSAS reference and Revit direction](../bim/REVIT_MOOSAS_DIRECTION.md) are now source-reviewed. Pinned MOOSAS standalone Python modules offer geometry/model exchange and explicit simulation-coupling patterns; no installation or runtime acceptance is claimed. Evaluate Autodesk's Revit MCP preview before building a redundant bridge; independent open-source bridges remain alternatives. Actual native MEP objects, connector semantics and saved RVT/sheet acceptance are required.

[SWMM toolkit evaluation](../water/SWMM_TRIAL.md) adds an existing drainage-network engine candidate: upstream swmm-toolkit 0.17.0 / aenum 3.1.17 installed, licenses and native hashes retained. Actual import is blocked by host Application Control on swmm5.dll; no hydraulic simulation is verified. Keep it a candidate, not an available adapter. SWMM network capabilities do not replace building sanitary-stack/vent design or Hong Kong rules.

Rechecked the upstream IfcMCP, IfcTester, OpenStudio MCP, AutoCAD MCP, FreeCAD MCP and Dodo pages. Existing pinned, locally executed evidence above takes precedence over newer upstream capability claims; this review does not upgrade dependencies.

Additional candidates:

| Upstream | Reuse opportunity | Decision and evidence boundary |
|---|---|---|
| [Honeybee Radiance](https://github.com/ladybug-tools/honeybee-radiance) | Documented `honeybee-radiance` CLI for daylight/radiation simulation; evaluate before implementing annual daylight orchestration | Research only. Not installed, pinned or executed in this review. Existing electric-light Radiance checks remain authoritative. Inspect selected release, license and engine compatibility before adoption. |
| [Honeybee Energy](https://github.com/ladybug-tools/honeybee-energy) / [CLI documentation](https://www.ladybug.tools/honeybee-energy/docs/cli/index.html) | EnergyPlus/OpenStudio model translation and CLI operations, particularly if incoming work uses Honeybee models | Research only. Avoid adding a parallel energy stack without an input/workflow need; existing verified OpenStudio workflow is preferred. No default construction or program library should be treated as Hong Kong regulatory evidence. |

Selection policy: prefer an existing verified CLI/API over adding MCP solely for its interface. Reuse upstream geometry and simulation engines; keep project-specific provenance, model/result correspondence, jurisdiction applicability and delivery acceptance in this repository. MCP availability alone does not establish engineering correctness or local-code compliance.

Real-product geometry discovery: the official Victaulic library supplies reusable native CAD/STEP content under a proprietary license. A local AutoCAD block extraction/reopening trial succeeded using the existing isolated engine and pinned ezdxf, with original `bsa.cad_block` identity/structure checks. This avoids remodelling a supplied product by guesswork; solid fidelity, ports, hydraulic applicability and IFC integration are not established. Vendor content is not committed. See workflow/PRODUCT_INTAKE.md.

Straight electrical IFC investigation (2026-11-10): reuse installed IfcOpenShell 0.8.5 official API/ShapeBuilder and Manifold 3.5.4, preserving existing LGPL/Apache attribution. Saved synthetic swept-disk cables pass schema checks, but four upstream tessellation settings across two cables all fail solid validation. No replacement engine, repaired mesh or verified electrical BIM integration is claimed. See power/THREE_PHASE_IFC.md for executed evidence and the next extrusion/upstream investigation.

Cable extrusion follow-up (2026-11-10): the existing pinned upstream ShapeBuilder.extrude/IfcCircleProfileDef path produces valid native straight cable envelopes without custom triangulation or mesh repair. Eight native mesh cases and ten saved-model correspondence/mutation tests pass. Original failed swept-disk evidence is preserved. See power/THREE_PHASE_IFC.md; workflow and connected electrical design are not yet integrated.

Electrical IFC workflow follow-up (2026-11-10): reuse the existing source-bound study, IFC reader and native drawing adapters in three_phase_ifc, without another engine. Actual staged synthetic execution reaches reopened DWG and inspected A4 PDF; missing/altered/mismatched inputs remain gated. Forty-two related tests pass. See power/THREE_PHASE_IFC.md for commands and attribution. Earlier standalone-only statements are historical.

IFC-driven electrical project follow-up (2026-11-10): reuse existing IfcOpenShell/Manifold saved-solid inspection and pinned pandapower bridge. Thin snapshot/source adapter derives lengths without rebuilding either engine. Actual 80/50 to 40/25 m software control changes voltages; assumptions retain their source kind and failed current targets remain failed. See power/THREE_PHASE_IFC.md and its executed evidence.

IFC-derived workflow follow-up (2026-11-10): compose the existing IfcOpenShell/Manifold inspector, source snapshot adapter, pandapower bridge, generic regulation evaluator and Graphviz/AutoCAD drawing path. No new engine/dependency introduced. Actual IFC-driven three-scenario runner reaches native output only for the conditional selected-rule pass. See power/THREE_PHASE_IFC.md for commands, failure controls and pending engineering scope.

Electrical connection gap (2026-11-10): reuse installed IfcOpenShell 0.8.5 system.add_port, assign_system, connect_port and util.system APIs, plus existing native cable geometry/Manifold checks. Official IFC4 port nesting/distribution-board/system concepts were consulted. Thin graph correspondence and synthetic fixture code add no engine/dependency; LGPL/Apache attribution retained. Actual saved 3-board/2-cable/8-directed-arc check and failure controls are exercised. See power/ELECTRICAL_IFC_TOPOLOGY.md; logical common-node correspondence does not establish installed terminals, conductors or protection.

Electrical model-binding follow-up (2026-11-10): reuse existing file-digest, source-plan, saved-IFC and producer-pin mechanisms rather than another model comparison engine. The release contract is exact IFC plus cable-binding bytes, allowing identical copies and rejecting different revisions even when standalone geometry/graph checks pass. Actual two-model proof and fresh native workflow retained in power/ELECTRICAL_IFC_TOPOLOGY.md. This adds correspondence protection, not geometry authoring or engineering conformity.

Circular cable gap (2026-11-10): pinned IfcOpenShell 0.8.5 has no ShapeBuilder revolution helper; use standard IFC4 IfcRevolvedAreaSolid entities through its existing API/kernel rather than custom tessellation or a new engine. Official IFC4 sweep/profile/axis definitions were consulted. Actual saved schema/EXPRESS and Manifold checks pass; independent volume, centroid and full rigid-placement bounds use analytic quarter-circle geometry. LGPL/Apache attribution retained. See power/CABLE_QUARTER_BENDS.md; the existing swept-disk failure remains unwaived.

Cable bend requirement gap (2026-11-10): reuse the saved IfcOpenShell/Manifold geometry inspector, util.element property reader and existing source digests for a thin declared-limit comparison. Official Nexans product data was checked; separate installed/pulling values and unresolved radius datum prevent a universal inferred factor. A real-source mismatch fails; synthetic native comparison tests pass. No new engine, external dependency or vendor catalogue redistribution. See power/CABLE_BEND_LIMITS.md.

Bend-limit workflow follow-up (2026-11-10): compose the existing source-bound bend comparator, saved geometry, isolated numerical runtime and native drawing adapters through three_phase_bend_limits. No new engine/dependency. Source-backed copied-fixture metadata uses existing IfcOpenShell API, with a fresh model/study after revision. Actual scoped pass/fail/pending, artifact/source identity controls and positive native page evidence retained in power/CABLE_BEND_LIMITS.md.

Electrical coordination gap (2026-11-10): reuse existing IfcOpenShell tree plus Manifold overlap/clearance tools and extract the already-executed route_obstacles append engine into shared obstacle_boxes. New thin ifc_obstacles input adapter avoids fabricating a water-route contract for generic source boxes. Native source/entity preservation and existing route regressions are retained. Actual clear/near/intrusion and unwaived legacy joint failure evidence is in power/CABLE_COORDINATION.md. No new kernel, dependency or broader engineering approval.

Continuous cable trial (2026-11-10): pinned IfcOpenShell 0.8.5 native add_boolean UNION merges the existing quarter revolution and a tangent extrusion. Saved schema/EXPRESS, single connected positive mesh, analytic volume/bounds/centroid passed without mesh repair or tolerance changes. No new engine/dependency. See power/CABLE_CONTINUITY_TRIAL.md; independent Axis, binding and general routing remain pending.

Composite Axis follow-up: reuse existing quarter_cable analytic correspondence and upstream standard IfcCompositeCurve segments, not a new route engine. Saved native probe plus six positive/mutation tests pass; ports/electrical workflow remain pending. See power/CABLE_CONTINUITY_TRIAL.md.

Continuous cable electrical follow-up: compose the existing quarter/straight inspector, native IfcOpenShell/Manifold validation, source-bound length derivation and declared bend comparator. No new engine. Four saved composite integration tests and ten existing bend-limit tests pass; source-driven authoring and solved/native drawing workflow remain pending. See power/CABLE_CONTINUITY_TRIAL.md.

Continuous cable author follow-up: extend existing synthetic fixture author with standard IFC UNION and exact composite Axis through pinned IfcOpenShell; reuse length-source derivation and isolated pandapower. Actual source-driven native geometry plus fresh numerical study pass in continuous-cable-study-v2; seven continuity tests pass. No new dependency/engine or installation approval. See power/CABLE_CONTINUITY_TRIAL.md.

Continuous cable workflow follow-up: compose existing source demo, obstacle append, declared bend, native clash/clearance, workflow identity and AutoCAD/Graphviz adapters. Actual same-model positive reaches reopened DWG and inspected PDF; failed inside-radius target blocks drawing. Both integrity/delivery contexts pass. No new dependency or engine. See power/CABLE_CONTINUITY_TRIAL.md and continuous-cable-workflow evidence.

Cable route drawing gap: existing hollow-pipe route drawing assumes bore/wall labels and distinct IFC GUIDs per piece, so it cannot directly represent one continuous solid cable. Reuse the saved electrical geometry reader, pinned ezdxf, snapshot/reconcile and existing native AutoCAD/plot adapter through a thin single-cable projection adapter. Actual true ARC/LINE/OD drawing, native reopen and 1:20 PDF inspection pass; first text-spacing failure retained and corrected. Four projection and four existing native tests pass, one existing native test skips; separate native execution is actual. No new engine/dependency. See power/CABLE_ROUTE_DRAWINGS.md; workflow/installation release remains pending.

Cable route workflow follow-up: compose existing numerical producer/model bindings, rule ancestry, in-memory artifact pins, saved geometry reader and native route adapter; no new engine/dependency. Actual positive reaches reopened/inspected 1:20 route sheet; failed bend blocks; actual freshly executed artifact-tamper control refuses before drawing adapter. Seven new graph/identity/inventory tests and five original schematic workflow tests pass. See power/CABLE_ROUTE_DRAWINGS.md.

Cable obstacle projection gap: reuse ifc_obstacles source contracts, project-derived stable GUIDs, native IfcOpenShell box geometry and existing box_mesh validator through thin obstacle_projection. The existing water-route obstacle reader is XY/water-contract-specific, so do not invent that contract for cable views. Actual complete two-element native route drawing with explicit depth intervals passes; six new source/native/coverage plus eleven related tests pass. No new engine/dependency. See power/CABLE_ROUTE_DRAWINGS.md.

Cable saved-entity audit gap: reuse existing raw DXF group-67/visibility handling from route_drawing_qa and pinned ezdxf; the hollow-pipe per-piece leader/label contract cannot be fabricated for one continuous cable. A thin independent entity reader compares actual geometry/dimensions/text/identities with source-checked cable/box values, before and after native reopening. Actual 21-entity native trial and 21 distinct related tests pass. No new engine/dependency; font/layout and installation acceptance remain separate. See power/CABLE_ROUTE_DRAWINGS.md.

Lead/quarter/tail cable gap: extend existing pinned IfcOpenShell revolution/extrusion/UNION author and composite-curve reader; reuse analytic primitive properties, Manifold and pandapower adapters. No new engine/dependency. Global independently transformed pieces initially failed native manifold checks; common-local-frame Boolean plus one object placement passes compound rotation without mesh repair or tolerance changes. Actual three-piece study and 28 distinct related tests pass; physical route drawing still rejects the unsupported new shape. See power/CABLE_CONTINUITY_TRIAL.md.

Lead-route drawing follow-up: reuse bounded native UNION leaf extraction, existing true-circle projector, ezdxf, independent saved auditor and guarded AutoCAD adapter. Add incoming axis/OD/dimension coverage while retaining the tail's unique scale-reference layer; no new engine/dependency. Actual three-piece/box positive reaches audited native DWG and inspected 1:20 PDF, failed bend blocks, and removal of lead axis is rejected. Twenty-nine distinct related tests pass. See power/CABLE_ROUTE_DRAWINGS.md.

Rotated text-placement gap: reuse pinned ezdxf 1.4.5 font bounding boxes and existing route_drawing_qa LINE clipping. Official ezdxf docs explicitly limit text-boundary accuracy; retain approximate-box scope and actual native print review. Thin whole-box outward placement plus independent source-relative and text/graphic guards replaces a bad fixed insertion rule. Five new tests, ten saved-audit tests and one default three-piece regression pass; actual rotated native 1:25 sheet and audits pass. No new engine/dependency. See power/CABLE_ROUTE_DRAWINGS.md.

HK cable-table gap: reuse existing versioned regulations evaluator, pinned official-source fetch/hash checks, IfcOpenShell/Manifold saved cable geometry and numerical/model/artifact binding gates. Existing IDS/MCP information checks do not establish a sourced local-code radius comparison; add a thin method/adapter from visually inspected CoP 2025 25C(1)(h), not a new engine. Official fresh download matches pinned d69ae0c5 hash. Actual pass/tight/unknown/HV native and workflow controls, positive native schematic/PDF inspection and forty distinct tests pass. Manufacturer/no-damage/full conformity remain pending. See power/HK_CABLE_BENDS.md.

Combined HK physical-route release: compose existing declared product-limit comparator, native 3D coordination, source-pinned HK table and exact numerical/model/artifact gates; no new engine/dependency. One explicit synthetic selection record associates both limit and classification metadata. Actual positive native route/PDF, stricter-product-fail despite code-pass, and unknown-code despite product-pass controls behave correctly. Thirteen binding tests pass; real vendor and multi-document evidence/no-damage acceptance remain pending. See power/HK_CABLE_BENDS.md.

Separate cable evidence follow-up: reuse pinned IfcOpenShell property sets, existing source hashes and both native comparators; no new engine or dependency. A thin explicit classification hash field preserves the product-limit source independently, with absent-only legacy compatibility. Actual distinct-document native workflow passes; negative native evidence controls retain missing/mismatch rejection. Authenticating/extracting real vendor documents remains pending. See power/HK_CABLE_BENDS.md.

Rectangular elbow drawing intermediate evidence (2026-11-10): the existing pinned IfcOpenShell/ezdxf projection and independent saved-entity auditor now support bend-plane finite quarter elbows with three true ARC entities, radial end caps and source-linked radius/arc-length notes. Actual synthetic lead/bend/tail DXF has 18 entities. Eighteen drawing/audit tests pass, including chord, radius, hidden-arc and false-length rejection. Native DWG reopening and visual PDF acceptance for this curved sheet remain pending; no installation or full regulatory acceptance is claimed.

Rectangular elbow native delivery (2026-11-10): `examples/rectangular-air/elbow-drawing-plan.json` now runs source-bound pressure, same-model material/clearance checks and curved drawing through isolated AutoCAD. Actual `runs/rectangular-elbow-native-sheet-v1` passes all three technical tasks; final engineering review remains pending. Native reopen and independent exported-DXF audit retain all 18 GUID-linked entities. The 1:20 A4 PDF reference measures 49.9957 mm against 50 mm; rendered sheet was viewed with readable notes and continuous true arcs. A separate 1 Pa supply control fails pressure and produces no drawing directory. See `docs/evidence/rectangular-air/elbow-native-sheet.json`. Duplicate PDF PageMode warning persists; PDF standards conformance is not established. Real fitting selection, fabrication/detail, automatic bend catalogue revision and full Hong Kong acceptance remain pending.

Curved HK delivery (2026-11-10): scripts/run_rectangular_hk_fan_delivery.py --elbow composes existing fixed-section lead/quarter/tail binding, same-model clash, scoped HK fan rule and native drawing. Actual runs/rectangular-elbow-hk-delivery-v1 passes native pressure/coordination and positive fan comparison, then independently audits/reopens 18 drawing entities with a visually inspected 1:20 PDF. Exceeded power and unknown supply meaning block before drawing folders exist; all final reviews remain pending. Two delivery and six fan-binding tests pass. Explicit 2 m3/s, 15 m/s target and 3200/3201 W values are synthetic gate-test assumptions, not equipment/design recommendations. Evidence: docs/evidence/hk-fan-power/elbow-delivery.json. Real fitting K/product, motor/inventory, controls, installation detail, bend catalogue sizing and full Hong Kong acceptance remain pending. Reuses pinned upstream engines and existing adapters; no new engine/dependency.

Rectangular fan operating point: existing bounded pump interpolation/solver hooks plus pinned fluids actual-area rectangular pressure engine now solve a sourced total-pressure curve for one level free-flow path; no new engine/dependency. Actual synthetic standalone/workflow and eight fan/nine core pump tests pass. Static curves, density mismatch, unsupported domains, extrapolation and inadequate flow/velocity cannot pass. Air power is distinct from electrical input. Broader pump-pattern regression has one host-blocked pandas/EPANET circulation test (16 pass). Native geometry/product/HK binding and full acceptance remain pending. See air/RECTANGULAR_FAN.md and evidence/rectangular-air/fan-operating.json.

See the [rectangular fan guide](../air/RECTANGULAR_FAN.md) for the method, executed checks and applicability limits.

Public real-brief intake: benchmarks/mit-4401-2018 now pins five official educational PDFs with separate attribution/CC-BY-NC-SA material notices, 21 preliminary obligation groups and classified facts/decisions/gaps. Existing document extraction/workflow_draft staged 41 interpretation tasks and 29 unacknowledged PDF layout/annotation reviews. Actual source-hash tampering and unreviewed execution controls reject. Only five selected pages have visual review; no models/simulation answers or completed independent designs are claimed. Reuses existing intake engines, no new dependency. See benchmark README and docs/evidence/document-intake/public-course-benchmark.json.

Public course source QA: all 26 pages and annotation destinations were inspected, with 29 source-specific notes in benchmarks/mit-4401-2018/source-review.json. Reviewed-byte/issue/context-text guards permit only seven boilerplate context dispositions; 34 technical interpretation blockers remain. Actual unified CLI produces pending diagnosis and delivery-review without engineering acceptance; two source-loss controls pass. Pinned official archive inventory (305 files) contains matching five PDFs but no referenced GH/model/weather/workbook files; absence is limited to that archive. See archive-review.json and docs/evidence/document-intake/public-course-review.json.

Concept massing reuses pinned IfcOpenShell 0.8.5, existing BIM authoring/box geometry inspection and Matplotlib preview through a thin explicit concept-space scope. No new dependency or geometry engine. Three actual public-brief variants and partial unified workflow executed; stable IDs, source/storey metadata/placement, geometry and fake-MEP rejection exercised. Course material attribution remains separate. See cad/CONCEPT_SPACES.md and evidence/document-intake/public-concept-spaces.json.

Concept thermal-geometry handoff reuses existing saved-native thermal_binding.extract and thermal_geometry boxes/adjacency, with no new dependency. Actual three-model area/contact/WWR-target budgets and source-mutation controls pass; no windows or simulation authored. See cad/CONCEPT_SPACES.md and evidence/document-intake/public-concept-thermal-geometry.json.

Public concept window layout reuses thermal_windows rectangle/fit/interzone/overlap engine through explicit geometry-only validation. No new dependencies; default simulation validation still requires sourced glazing. Actual 8/8/16 draft rectangles reconcile 40 percent WWR budgets; seven concept and one existing window-input tests pass. Native windows/simulation remain pending. See cad/CONCEPT_SPACES.md.

Unified concept layout now extracts benchmark script composition into bsa.concept_layout and reuses it from an optional bim-task settings file. Settings plus native extraction/adjacency/window modules are inventoried; output hashes cover drafts. Actual public workflow three passes/34 pending and two new integration controls pass; no new dependency or completed simulation. See cad/CONCEPT_SPACES.md.

Native concept facade reuse: checked official IfcOpenShell geometry.add_wall_representation and feature.add_feature/add_filling documentation, then executed installed pinned 0.8.5 APIs. Existing LGPL attribution/lock remains applicable; no upstream source copied or new dependency added. Deliberately use explicit window-envelope boxes instead of default framed-window dimensions. Three variants/32 void groups pass saved schema, original-record, native through-hole/volume/corner/host checks; three tests pass. See cad/CONCEPT_SPACES.md and evidence/document-intake/public-native-facades.json. Documentation inspected: https://docs.ifcopenshell.org/autoapi/ifcopenshell/api/feature/add_feature/index.html and https://docs.ifcopenshell.org/autoapi/ifcopenshell/api/feature/add_filling/index.html .

Facade workflow integration composes existing native facade, BIM inheritance, IFC_ARTIFACTS and preview adapters; no new engine/dependency. Exact input inheritance, producer artifact pins and revised-IFC downstream identity are exercised in actual public workflow and mutation tests. See cad/CONCEPT_SPACES.md and evidence/document-intake/public-facade-workflow.json.

Reviewed work-plan application reuses existing document passage extraction, plan validation, unresolved-input gates and unified execution. No new dependency/classifier/model service. Exact source/text hashes and transactional candidate validation preserve full quotes; explicit planning_records enter workflow source inventory. Three guard tests and actual nine-pass/fourteen-pending public execution verify structure only, not semantic completeness or finished design. See evidence/document-intake/public-work-plan.json.

Honeybee scene trial upgrades the earlier research-only row: pinned Honeybee Radiance 1.66.304 and 17 dependency versions installed in an isolated runtime, with AGPL worker/license notices. Official sensor-grid/writer API and installed source were checked; actual three saved-native IFC conversions produce HBJSON, punched RAD geometry, explicit optical properties and 42,000 total sensor points. Three controls pass. No Radiance execution, annual metrics or complete site scene claimed. See lighting/HONEYBEE_SCENE.md and evidence/document-intake/honeybee-scene.json. Official references: https://www.ladybug.tools/honeybee-radiance/docs/honeybee_radiance.writer.html and https://www.ladybug.tools/honeybee-radiance/docs/honeybee_radiance.sensorgrid.html .

Honeybee unified integration reuses the already executed isolated scene adapter, native facade producer and existing workflow/delivery gates; no new dependency. Actual three scenes inherit regenerated IFC hashes, full source-plan equality remains strict and runtime hashes are recorded separately. Missing runtime and replacement/source/artifact controls pass. See lighting/HONEYBEE_SCENE.md and evidence/document-intake/honeybee-workflow.json.

Candidate climate context reuses already pinned Ladybug Core 0.45.0 EPW/Sunpath APIs plus existing annual_energy.read_weather; no new dependency or solar engine. Official EPW documentation and installed source were inspected. Actual hourly point-field rotation was measured and reconciled against source records; solar timestamps use explicit-year native datetime. Standalone and unified runs retain no-site/no-shading scope; nine tests pass. AGPL worker/retained licenses remain in adapters/honeybee-scene. See energy/CLIMATE_CONTEXT.md and evidence/document-intake/climate-context.json. Official references: https://www.ladybug.tools/ladybug/docs/ladybug.epw.html and https://github.com/ladybug-tools/ladybug .

GIS reuse survey: official Chicago map/data endpoints distinguished from underlying historical syp8-uezg records; official Cook County 2022 height/ground metadata identified but geometry download fails TLS here. Do not infer heights from stories/Z_COORD. Chosen thin pyproj 3.7.2 / PROJ 9.5.1 plus parent Shapely 2.2.0 instead of a larger GeoPandas/OSMnx stack for the actual bounded polygon/projection gap. Native projection executes; exact 34-record snapshot, inverse/area/unit guards, cache replay and inspected map pass three tests. Licenses/notices pinned under adapters/gis-context. See cad/GIS_CONTEXT.md and evidence/site-context/chicago-footprints.json. Official references: https://dev.socrata.com/docs/functions/intersects ; https://pyproj4.github.io/pyproj/stable/api/transformer.html ; https://gis.cookcountyil.gov/traditional/rest/services/buildingFootprint_2022/MapServer/0 ; https://www.arcgis.com/sharing/rest/content/items/7c4f47a3b32944e58c5f18652880fc05/info/metadata/metadata.xml?format=default&output=html .

Native facade section gap: existing pipe views do not calculate material cuts. Reused installed/pinned Trimesh 5.2.0 mesh_plane (MIT) plus existing IfcOpenShell/Shapely, ezdxf and native AutoCAD adapters instead of implementing intersection/CAD engines. Actual three concepts/all eight floors produce saved native sections, independently audited and AutoCAD-reopened DWGs and inspected A4 PDFs. Eight tests pass/one optional native test skips; actual native evidence is separate. Source cut area/below-window, saved mutation and output-path controls pass. See cad/CONCEPT_SECTIONS.md and evidence/document-intake/native-concept-sections.json. Official API: https://trimesh.org/trimesh.intersections.html .

Unified section integration composes the existing tested mesh-section/native-CAD adapters and source inheritance; no new dependency. Exact regenerated IFC, settings/module/runtime pins and no-DXF-only release are exercised. Actual sixteen-pass/fourteen-pending public run delivers eight native sheets with image identity to reviewed finals; nineteen targeted tests pass. See cad/CONCEPT_SECTIONS.md and evidence/document-intake/native-section-workflow.json.

Equivalent-round duct friction: bsa.duct_equivalent reuses pinned fluids 1.3.1 (MIT) Colebrook instead of implementing a friction solver. Thin SI conversion follows ASHRAE 2021 Fundamentals ch21 Eq25/Table3; actual rectangular velocity is retained separately for velocity criteria and fitting losses. Three tests execute published rounded diameter points, independent Colebrook residual and unsupported-input rejection. No new dependency. This callable is not yet a source-bound workflow or complete duct sizing/drawing acceptance. Source: https://handbook.ashrae.org/Handbooks/F21/SI/F21_Ch21/F21_Ch21_si.aspx .

Equivalent-round section screening now retains every supplied size and its velocity/friction/aspect failures, ranks feasible sizes by area/perimeter, and returns no selection when none qualifies. Existing rectangular_design remains the hydraulic-diameter network optimiser; this new section callable uses the already tested equivalent-round adapter and does not replace network/geometry or provenance gates. Four tests pass including rejection/no-feasible and duplicate-ID controls. Full workflow and assignment integration pending.

Terminal throw lookup: inspected installed fluids 1.3.1 numerics.interp (MIT); it clamps out-of-range inputs and assumes sorted finite data. bsa.terminal_throw adds explicit finite/ordering/range guards and maximum/minimum lookup with bracketing row indices, preserving unsupported points rather than clamping. Piecewise-linear throw interpolation is a declared approximation, not manufacturer certification or ADPI prediction. Three tests pass for endpoint/interior, both out-of-range directions and invalid input. Source-bound workflow/catalogue applicability and ADPI acceptance remain pending.

Terminal lookup CLI now adds reviewed-JSON hash binding, unchanged-input checks, separate new outputs and explicit out-of-range exit 2. Reuses the same pinned engine; no new dependency. Seven terminal tests and ten related duct/label tests pass. Actual private 80-terminal, four-direction, maximum/minimum execution completes 640 bounded lookups; original-document transcription, characteristic-length applicability and ADPI acceptance remain separate reviews. See air/TERMINAL_THROW.md. This CLI is not yet a registered full assignment workflow.

Terminal lookup is now registered as workflow kind terminal_throw using the existing executor, input inventory and dependency gates. Catalogue changes invalidate run integrity; out-of-range lookups fail and block dependent tasks. Eighteen terminal/workflow tests pass. Actual private execution adds one passing lookup to the original fourteen pending interpretation tasks, retaining the complete brief. No new upstream engine or dependency; full assignment automation and ADPI acceptance remain incomplete.

Equivalent-round batch schedules reuse bsa.duct_equivalent and pinned fluids 1.3.1 (MIT); no new engine or dependency. Explicit air/section/limit inputs produce hashed JSON and unit-labelled CSV, preserving failed criteria. Seven batch/physics tests and actual private 47-section execution pass. This is supplied-section recalculation, not network sizing or full workflow acceptance. See air/DUCT_SCHEDULE.md.

Registered duct_schedule reuses the unified executor and source/dependency gates. Actual combined private plan executes terminal lookup and 47-section schedule, while eight work packages remain pending. Twenty-six focused tests pass, including exceeded-limit downstream blocking and changed-source integrity. No new engine or dependency. Complete source applicability, network/geometry binding and assignment acceptance remain unresolved.

Service-area allocation reuses installed Shapely 2.2.0 / GEOS 3.14.1 ordered voronoi_polygons, intersection and union_all; no Voronoi engine reimplementation or new dependency. Existing Shapely/GEOS notices remain applicable. bsa.service_areas.allocate accepts planar-metre GeoJSON boundary, terminal IDs/centres and separately supplied load area. It validates coverage, overlap and identity, and retains geometric versus allocated area. Three tests cover analytical asymmetric split, concavity/column exclusion and invalid centres. Three actual private 80-terminal variants replay and match prior trial allocations. This nearest-centre partition is a design assumption, not measured air coverage, spatial heat-load modelling or ADPI length. API reviewed: https://shapely.readthedocs.io/en/2.2.0/reference/shapely.voronoi_polygons.html .

HK flexible connection length reuses the existing generic prescriptive-maximum rule engine and workflow dependency gates; no new engine/dependency. Official FSD 2/2023 PDF was fetched and hash-matched; selected clause 7.2 is separately scoped. Actual source-backed synthetic boundary/exceedance/missing-length controls execute. The actual private candidate stays pending; isolated downstream gate control also blocks. No installed-length or whole-HVAC compliance is inferred from planar routing. See air/HK_FLEX_LENGTH.md.

Rule-of-thumb air load input gap: inspected existing circulation_duty, whose validator is explicitly water-loop/EPANET bound, so it is not reused as an air-system solver. bsa.air_load.calculate adds only classified SI input checking and elementary total-load/sensible-fraction/constant-property heat balance; no new engine/dependency. Every quantity retains source and given/measured/assumed/secondary-transcription status. Three tests check independent energy balance, units/input rejection and overflow; actual private replay reproduces total thermal cooling and supply flow while room sensible-load and design acceptance remain false. Detailed load simulation stays with existing building-energy tools. Workflow/geometry-source binding remains pending.

Air allocation composition reuses air_load and Shapely-backed service_areas, with no new engine/dependency. Eight focused tests include analytical layout-change propagation and conservation. Actual three-variant replay reconciles 240 terminal flows. Uniform allowance, nearest-centre partition and source applicability remain explicit assumptions; no inferred ADPI length or full design approval. See air/AIR_ALLOCATION.md.

Air allocation now has a source-bound CLI with separate geometry hash, input classification retention and new-output protection. Nine focused tests and actual private 80-terminal execution pass; no new engine/dependency. Saved-source correspondence, downstream inherited flows and full workflow acceptance remain separate work.

Unified air allocation and inherited terminal lookup reuse the existing source-bound executor, classified heat balance, Shapely allocation and fluids interpolation. No new dependency or engine. 42 focused tests and actual private 80-terminal / 640-case inherited execution pass; producer mutation, failed allocation, replacement turndown, identity and source-integrity controls execute. VAV/tree flow binding, sizing/drawing regeneration and full design acceptance remain pending. See air/AIR_ALLOCATION.md.

Terminal-to-tree flow gap: inspected bsa.network.validate/_calculate and rectangular_design. Their pressure-network contracts require physical/fluid/supply quantities unavailable to a pure identity binding, so no fabricated pressures or lengths were injected. Added only directed-tree membership/conservation glue in air_tree_flow, retaining pinned fluids 1.3.1 equivalent-round calculations in duct_schedule. No new engine/dependency. 45 focused tests and actual private 80-terminal/20-leaf/47-section inherited execution pass. This is declared prescribed-flow aggregation, not physical-network validation, sizing optimisation or fan selection. See air/AIR_ALLOCATION.md.

Unified candidate duct sizing reuses the already tested duct_equivalent.select_sizes / pinned fluids 1.3.1 (MIT), not a new optimiser or network engine. Inspected existing rectangular_design separately: its hydraulic-diameter pressure-network contract differs from this course equivalent-round section screen. Added only source/choice/result/CSV integration, retaining all rejected candidates and no-feasible failures. 52 focused tests and actual private 47 x 357 candidate run pass; selected sizes match the prior native-reconciled candidate. Native regeneration and full design/coordination remain pending. See air/DUCT_SCHEDULE.md.

Single-line schedule update gap: inspected native_cad.convert (only CIRCLE/TEXT overlays, unsuitable for preserving the full supplied floor plan), cad_intake.export_dwg and existing private native scripts. Selected existing ezdxf 1.4.5 (MIT) entity/tag access plus guarded AutoCAD/Core Console and read-only reopen instead of another CAD engine. duct_sheet adds explicit source/centreline/TEXT bindings and saved-DXF correspondence. 53 focused tests pass; actual private 47-row/235-cell update reaches independently reopened DWG, 624-entity effective-attribute/vertex comparison and inspected PDF. This is fixed-centreline single-line schedule updating, not physical geometry or full acceptance. See cad/DUCT_SHEET.md.

Unified duct-sheet preparation reuses the existing duct_sheet/ezdxf adapter and workflow dependency/integrity checks, with no new engine or dependency. Exact producer hash inheritance avoids manually copied calculation results. 54 focused tests and an actual full-brief four-stage private run pass; changed/missing/failed producer and replacement inputs remain blocked. DXF preparation is separate from native/plot acceptance. See cad/DUCT_SHEET.md.

Repeatable native duct-sheet adapter composes existing guarded native_cad.execute, cad_intake.export_dwg and cad_sheet.plot/pdf_lines, using installed AutoCAD and pinned ezdxf/pypdf. cad_sheet gains enumerated A1 alongside A4; no new engine/dependency or arbitrary plot script input. Actual 624-entity native correspondence, 1:100 physical reference and inspected A1 PDF execute. 55 HVAC plus two CAD-sheet tests pass. Base semantics, nested blocks/XDATA and full engineering acceptance remain outside the explicit generated-layer comparison. See cad/DUCT_SHEET.md.

Unified native duct sheets reuse the just-executed native adapter and existing runtime/source integrity, with exact inherited DXF pins. No new engine/dependency. Actual private five-stage full-brief run produces freshly reopened DWG and inspected A1 PDF, while unresolved requirements remain pending. 55 focused tests pass with missing runtime, changed producer and failed upstream controls. See cad/DUCT_SHEET.md.

Calculation/drawing graph correspondence fixes a real binding gap using existing air_tree_flow membership and ezdxf line geometry; no new engine/dependency. Inherited result sections retain endpoints, and duct_sheet checks endpoint pairs plus consistent shared-node positions. 56 tests and actual 47-segment/48-node native replay pass; same-ID wrong connection and disconnected shared-node controls reject. This remains centreline graph evidence, not physical joint/3D acceptance. See cad/DUCT_SHEET.md.

Workflow-bound HVAC reporting reuses workflow.verify, existing structured calculation artifacts and Python html escaping; no new template engine/dependency. Existing private ReportLab rendering remains separate, rather than claimed as a generic PDF integration. 57 focused tests and an actual 320-direction/20-group/47-section/34-requirement HTML export execute. Full narrative/PDF and engineering acceptance remain pending. See air/HVAC_REPORT.md.

HVAC PDF export reuses ReportLab 4.4.9 (BSD) and pypdf 7.0.0, promoting the previously exercised private layout approach into a bounded generated-report renderer. Installed dependencies Pillow 13.0.0 and charset-normalizer 3.5.2 are pinned; wheel licenses retained under adapters/reporting. Actual synthetic export and private 22-page/387-numeric-row/34-requirement export execute. Orphan headings in the first render were fixed, and all corrected pages visually inspected. Caller font is hashed and not redistributed. Full narrative and engineering acceptance remain separate. See air/HVAC_REPORT.md.

Saved terminal-connection gap: reuse pinned ezdxf 1.4.5, cad_intake unit conversion and air_tree_flow identity/membership validation. Existing rigid duct_sheet checks do not bind leaf symbols or flexible lines, so a read-only thin matcher now reconciles scoped planar symbols/lines to the declared tree. No new geometry engine or dependency. Five controls and actual native-export inspection pass for 80 terminals, 20 groups and 47 rigid sections. Actual installation ports/length, annotations, 3D and rules remain pending. See cad/AIR_TERMINAL_DRAWING.md.

Terminal review source inheritance now reuses workflow.verify/local_path and the existing declared dependency chain. A thin post-run CLI resolves native export, allocation, project and binding without user-supplied replacements. Actual review and wrong-plan/task/output controls pass. No new engine or dependency; package/task registration and full physical acceptance remain pending.

HVAC package terminal review reuses the inherited read-only checker with explicit hash-pinned layer/task settings. No new upstream engine or dependency. Actual fresh native package succeeds within scope, missing-AutoCAD control retains an incomplete package, and six focused tests pass. Physical and full engineering acceptance remain separate.

Independent HVAC example reuses all existing allocation/lookup/sizing/sheet/native/package adapters and pinned upstream components. The input builder creates independent synthetic data with no private coursework source. Actual native four-terminal package, independent heat/area arithmetic, preserved pending acceptance and visual review execute; no new engine or dependency. See ../examples/hvac-package/README.md.

Primary-source allocation provenance reuses existing SHA256/input-inventory checks,
adding optional document references rather than a document engine. Actual retrieved
private Canvas lecture is pinned in fresh allocation/workflow evidence; no course PDF
is committed. Changed-source controls and unchanged-calculation replay pass. No new
dependency; engineering/source interpretation remains separate.

ADPI interval applicability gap: existing terminal_throw/fluids already computes
bounded T/L but intentionally has no criterion verdict. Add only source/declaration
and interval screening; no comfort model, interpolation engine or dependency is
reimplemented. Five controls and actual 640-case pending study execute. Exact source
interpretation remains external evidence; ADPI prediction/full acceptance stays false.

Source-pinned ADPI review reuses workflow.verify, existing artifact identities and
SHA256 handling with the previous screen API. The thin post-run CLI inherits lookup
data rather than accepting a replacement study. Actual 640-case pending execution,
changed-source rejection and five screen tests pass. No new engine or dependency;
source transcription and engineering applicability remain independent evidence.

HVAC scenario comparison reuses workflow.verify and existing allocation/schedule
artifacts; no solver, sizing engine or dependency is added. Thin identity/requirement
checks retain failed candidates and changed inputs. Actual temperature comparison
and an independently executed synthetic pair with stale-artifact control pass.
Comparison does not select a design or resolve source applicability.

Blank-page intake gap: reuse pinned pypdf content-stream/annotation inspection.
No OCR/vision engine or dependency added. Only structurally empty unannotated pages
become review issues; non-text graphics and wholly empty briefs remain blocked.
Actual five-page coursework intake and 22 focused tests (one optional OCR skip)
verify the distinction without inventing source passages.

Domestic fixture-demand gap: inspect USEPA/PPMtools at commit
1c846f072e2d94a6aa1c667d7cc7da1cfb8778b9 (MIT), discovered through the EPA
premise-plumbing page. Static code/README inspection shows stochastic household
usage and water-quality analysis built on WNTR/EPANET, not an implemented IOP
loading/discharge-unit design method for the current task. Retain as a research
candidate; no import, simulation, dependency installation or production integration
claimed. Source/license hashes and decision are in adapters/ppmtools/research.json.
Existing BSA water solvers remain the downstream engine candidates; exact course
method and source tables must be acquired before demand conversion is implemented.

Identical-appliance demand probability gap: prefer existing SciPy1.18.1
scipy.stats.binom (Boost-backed) over a new probability implementation. Official
API and private course model definitions inspected; actual minimum-integer tail
calculation agrees with independent binomial summation. Classroom continuous
approximation is retained as a distinct method. Production adapter, mixed-fixture
IOP conversion and building applicability remain pending. See water/PLUMBING_DEMAND.md.

Identical-appliance API now wraps pinned SciPy1.18.1 binom.isf/sf with explicit
probability/flow/count/basis and minimal-tail checks. Four independent/boundary/input
controls pass; no probability engine is rebuilt. Scoped mathematical output does not
accept source declarations, mixed units or engineering minimum capacity. SciPy and
NumPy are pinned in the demand optional dependency; existing license attribution
extended. See water/PLUMBING_DEMAND.md.

Source-bound appliance study composes the existing binomial API and SHA256/source
classification conventions, adding no engine or dependency. Actual pinned course
example, unknown-model no-calculation branch and mutated-source rejection execute.
CLI help and four numerical tests pass; project applicability/real surveys remain
unverified. See water/PLUMBING_DEMAND.md.

Drainage DU arithmetic gap: reuse standard math.fsum/sqrt alongside existing demand
contracts; the actual classroom source provides the selected relation. No solver,
fixture table or pipe-capacity engine is rebuilt. Actual source-example arithmetic
and five probability/DU tests pass. Connected fixtures and frequency factor stay
explicit; complete drainage demand and statutory applicability remain pending.

Source-bound DU study reuses existing wastewater arithmetic and the shared
plumbing reference-pinning helper. Actual lecture-source execution and unknown/
changed-source controls pass; original binomial wrapper rechecked. No engine or
dependency added. Workflow registration, real building inventory and complete
drainage acceptance remain pending. See water/PLUMBING_DEMAND.md.

Demand workflow registration reuses both existing source-bound studies, generic
executor/reference inventory and dependency gates; no new engine or dependency.
Actual private two-method execution and six focused tests pass while full coursework
review remains pending. Unknown/rejected scope blocks downstream work and source
changes invalidate recorded integrity. See water/PLUMBING_DEMAND.md.

APP-164 floor-selection gap: the existing generic regulations engine supports
maximum metrics but cannot derive floor bands or authenticate connection topology.
Reuse its future conformity gate rather than add a second engine. A small pure
planning helper now selects only 2(d)/(e) relative floor offsets from reviewed
scope/count facts; no solver/library is needed. Four boundary/missing-evidence
tests and six existing demand/workflow tests pass. Official source attribution
and its pinned hash remain in docs/evidence/hk-drainage-source.json. Route checks,
rule-pack integration and full statutory acceptance remain pending.

Declared APP-164 connection review reuses the floor selector and existing pinned
reference helper; no hydraulic/CAD engine or dependency is rebuilt. Existing
regulations maximum metrics alone cannot verify per-floor conjunctions or unknown
inventory. The thin review explicitly checks only supplied single-stack fixture
facts. Four added tests and actual source-pinned positive/fail/pending/hash-rejection
cases execute; saved geometry binding and workflow gates remain unimplemented.

Drainage workflow registration now reuses the existing executor, immutable source
inventory and requires_pass gating. No new engine/dependency is added. Sixteen
related tests and an official-PDF-bound synthetic three-case workflow execute;
blocked downstream computation and stale-reference detection are covered. Saved
geometry and same-inventory DU correspondence remain separate gaps.

Same-inventory stack DU binding now reuses the original connection review,
reference-pinning helper and existing discharge_units arithmetic. No upstream
hydraulic/geometry engine is rebuilt or dependency added. Exact individual IDs
prevent a replacement aggregate count; explicit full-stack completeness remains
required separately from the restricted-floor survey. Five added tests and actual
official-source-bound synthetic calculated/pending/fail cases execute. Inherited
workflow registration, model geometry and full drainage sizing remain pending.

Inherited stack-demand workflow now reuses the existing connection producer,
standalone binding and workflow dependency/integrity machinery. No engine or
dependency is added. Twenty-two related tests and official-source-bound synthetic
six-task execution verify fresh-review correspondence, blocked/unknown inventory
and rejected replacements. CAD/IFC correspondence and full sanitary sizing remain
unimplemented rather than being inferred from a source-facts pass.

Repeatable drainage demonstration reuses the existing workflow/diagnosis/integrity
and same-inventory demand adapters, following the existing plumbing-demo pattern.
No engine/dependency or private assignment source is copied. The public runner
executed official-source-bound positive/upper-route-unknown/prohibited scenarios,
independent5DU/flow checks and wrong-source pre-output rejection. Artifact hashes
were read back. This is synthetic integration evidence only; geometry, real
surveys and full engineering acceptance remain pending.

Water runtime diagnosis reuses the existing isolated energy probe helper rather
than adding a loader or replacing WNTR. Fresh pinned1.5.0 import and a real example
worker both report Application Control blocking _network_isolation before EPANET
execution. The public probe preserves raw evidence/version/timeout and does not
change policy. Full regression is still running; no green-suite claim is made.

Water policy recovery handoff reuses the existing workflow integrity/context and
dependency action queue. It exposes only explicit structured water failure records
corroborated by the recorded worker log, not a new cause-inference engine. Eleven
targeted tests and an actual source-example workflow verify root action evidence,
downstream blocking and rejected stale/unsupported labels. Full regression has
since finished with failures; see [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/REGRESSION_20261111.md). No solver or loader is
replaced, and the blocked environment remains unresolved.

Single-line flow direction gap: reuse pinned ezdxf1.4.5 LINE authoring, existing
tree flow/endpoints, source snapshot preservation and native ordered comparison.
No drawing/geometry engine or dependency is rebuilt. Optional explicit arrow
settings add only annotation and preserve reversed DXF orientation handling. Six
focused tests plus actual47-arrow native reopen/plot and80-terminal recheck execute.
This does not add finite duct geometry, routing or installation acceptance.

Nominal-width plan screening gap: reuse pinned Shapely2.2.0 Polygon/LineString
buffer/intersection/distance and ezdxf1.4.5 source outline inventory. Existing IFC
solid clash remains the path for represented3D materials; no replacement clash
engine is built. The thin adapter verifies supplied planar source geometry and
nominal section dimensions, preserving open-outline/coverage gaps. Eight focused
tests and actual376 source-bound pairs execute; no3D/insulation/fitting acceptance.

Inherited planar review reuses full workflow integrity, native sheet/schedule
lineage and the existing footprint inspector. HVAC package orchestration adds the
same review as an optional stage rather than a second clearance engine. Fifteen
related tests plus an actual five-stage private package verify source/coverage
retention,376 pairs,22-page render correspondence and complete artifact hashes.
Replacement inputs reject; the limited clear projection never releases full design.

Finite fitting reuse follow-up: installed IfcOpenShell0.8.5 transition/bend helpers
were source-inspected and the transition executed/saved/native-reopened for solid
and hollow-profile synthetic inputs. Both yield the same filled outer envelope,
not wall material or automatic ports; independent volume/mesh evidence is retained.
OpenMEP Revit fitting source and license/README are pinned at commit
b172d526b91bdf818f602dfecbc92a3d77be9645; it requires Revit/Dynamo document/transaction
services and is not installed/executed. Prefer upstream shape machinery plus thin
wall/port QA glue; no new engine, dependency, loader or production claim. See
air/MEP_FITTING_REUSE.md and adapters/openmep/research.json.

Transition cavity research now reuses upstream transition/faceted-BREP APIs and
native IFC Boolean DIFFERENCE, plus existing circular_geometry closed-wall and
cad_ifc/Manifold mass/bore checks. No mesh generator, Boolean engine or dependency
is rebuilt. Actual saved schema/EXPRESS, analytic material volume, connected
through-bore topology and filled-envelope negative control pass for a synthetic
centred section-plane-offset model. Constant sheet-normal thickness, ports,
products, pressure and actual project assembly remain unverified; see the public
section-offset-wall probe evidence in air/MEP_FITTING_REUSE.md.

Transition assembly research composes the existing wall probe, rectangular duct
author/verify, upstream system port/connect APIs and existing Manifold material
checks. No fitting kernel or dependency is rebuilt. Actual saved three-component,
six-port/two-interface system passes schema, source frame/body, connected material
volume and centre-bore checks. Independent saved port/straight-solid/transition
shift controls reject. This is a synthetic local assembly, with sheet-normal
thickness, products, pressure, arbitrary junctions and project integration pending.

Rectangular junction gap: ShapeBuilder inventory and pinned OpenMEP review did not
establish an available general headless tee constructor. Reuse the circular-tee
pattern's upstream IFC extrusion/Boolean/system APIs, stable identity/rigid frame
helpers and accepted Manifold checks. The thin sharp equal-section adapter binds
source geometry, ports and independent prism volume; no engine/dependency or
upstream source body is rebuilt/vendored. Two native test methods cover two
dimension/frame cases and rejected mutations; a source fixture saves/reopens with
zero schema/EXPRESS issues. Variable sections, losses, products, assemblies and
workflow release remain pending. See air/RECTANGULAR_TEES.md.

Rectangular tee assembly extension reuses the already pinned IfcOpenShell0.8.5
rectangular hollow-profile author, system/connection/placement APIs, existing tee
UUID/frame/inspection helpers and Manifold3D3.5.4 union/material checks. The fitting
survey above still supplies the upstream gap evidence; no new engine or copied
upstream implementation is introduced. Explicit source lengths bind a local
four-component assembly. Two native geometry tests and workflow handoff tests
execute, including bidirectional/rigid cases and rejected saved mutations. Actual
same-model clash coverage executes with synthetic sourced contact regions.
Products, different-section takeoffs, losses and real installation remain pending.

Real HVAC fitting-gap assessment reuses the existing saved-DXF ancestry and
conserved tree/sizing contracts, pinned ezdxf1.4.5 reading/unit handling and Python
vector math. Existing IFC fitting/transition survey above addresses authoring;
the new review does not claim a new upstream engine or physical fitting creator.
Its original thin binding layer reconciles exact saved handles/endpoints, nominal
sections and flows into node requirements. No upstream implementation is copied.
Actual private native-sheet ancestry identifies differing-section tees and
multi-branch nodes that the equal-section fixture cannot cover. Geometric authoring,
products, end stations and loss data remain separate gaps.

Centred rectangular transition authoring now promotes the previously exercised
IfcOpenShell0.8.5 helper/BRep/Boolean/port APIs into a source-declared adapter.
Temporary profile holders and helper representations are removed. Manifold3D3.5.4
and existing native mesh checks verify positive closed wall material; independent
area-polynomial volume/moment and source corner/station/angle checks bind output.
No engine or upstream implementation is rebuilt/copied. The declared section-plane
offset is explicitly not constant sheet-normal thickness. Reduction, expansion
and crossed width/height change cases execute, with saved mutations and a real
failed upstream length blocking its workflow consumer. Products, joints, loss,
unequal-tee composition and actual project fitting placement remain pending.

Tee/transition composition now reuses the two verified source adapters plus the
already exercised IfcOpenShell0.8.5 project.append_asset and system/connect APIs
(also used by product_alignment). It imports saved native bodies and owned ports;
no new loft/Boolean engine or upstream implementation is copied. Whole-model
inventory checks surround component-scoped transition inspection. Manifold3D3.5.4
material union and independent component integrals verify source-local continuity.
Two/three-arm, directed/bidirectional, oblique and saved mutation cases execute.
Fresh saved-source plan-ray/size/extent binding executes for one actual private
local candidate with explicit study assumptions; it does not establish installed
space, joints, sheet-normal taper construction, pressure or full network acceptance.

Two-end straight-span authoring reuses source-bound fitting review, saved native
port frames and the existing IfcOpenShell0.8.5 rectangular_geometry.author/profile/
port APIs. Source section length minus both fitting reaches, plus independent
saved plane separation, binds the original thin adapter. Manifold3D3.5.4 checks
actual candidate/source-component material intersections. The upstream engines
and existing licenses/notices remain unchanged; no engine implementation is
copied. The output is a standalone boundary-port span, not a merged saved network
or inter-file logical connection. Installation/product/pressure acceptance remain
pending. See air/DUCT_FITTING_SPANS.md.

Saved local duct chains reuse the installed IfcOpenShell0.8.5 append_asset
implementation's owned-port/property/context copying and existing system APIs.
Its inspected inverse whitelist omits logical connections and groups, so the
adapter deliberately rebuilds the exact source links and one system after import.
Source geometry fingerprints, source-native cap frames and a directed placement
tree preserve native bodies without a new engine. The raw-port-offset numerical
failure was reproduced; actual cap-derived frames pass unchanged material volume/
topology checks. Manifold3D3.5.4 verifies21 material pairs and connected four-ended
wall topology. Official isolated IfcMCP0.9 summary actually reports duct classes;
the thin minimum-count contract now accepts those two classes, with executed
positive and shortage controls. Native geometry and inventory scopes remain
separate. See air/DUCT_FITTING_CHAINS.md and bim/IFCMCP_TRIAL.md.

Saved-chain flow/straight-friction analysis reuses the native source chain,
existing duct_equivalent adapter and pinned fluids1.3.1 Colebrook/Darcy API.
Installed fittings signatures and official documentation were inspected: conical
and Crane tee methods use pipe diameter inputs, so rectangular applicability is
not assumed through equivalent diameter substitution. Original glue reconciles
saved port/source flows and native cross-sections; no network/friction engine or
coefficient table is copied. The actual local case computes a separate saved
straight contribution and retains eight null fitting-path coefficients and a null
full pressure result. Method, product, pressure and regional scope remain explicit.
See air/DUCT_CHAIN_ANALYSIS.md; existing third-party licenses/notices remain applicable.

Further rectangular-loss research executed the hash-pinned MIT
[hvac-pressure0.1.1](https://pypi.org/project/hvac-pressure/0.1.1/) wheel through
scripts/probe_hvac_pressure.py. Public APIs return both tee paths, but out-of-range
angle/area queries silently clamp. Candidate metadata requires rounded tee
entrance r/Wb=1 and two-parallel-side transitions, unlike the current sharp tee
and two-dimension-changing tapers. Not adopted as a production dependency; no
upstream code/table or publisher PDF is redistributed. Probe/archive/module/license
hashes and executed observations are retained. See air/DUCT_CHAIN_ANALYSIS.md for
exact pin, reproduction, source/edition and applicability limits.

External fitting data studies now reuse pinned SciPy1.18.1
RegularGridInterpolator and existing saved-chain analysis/body fingerprints.
The thin adapter rejects bounds,blank support cells,changed documents/bodies and
wrong reference ports; signed actual-port pressure contributions remain scoped
pending studies. The official ASHRAE2021 page42 candidate does not cover the two
actual equal-section branch queries. MIT python-hvac commit
94247560a667905bfbf67e45a58965a58254fce8 was inspected as another candidate;
its sparse rectangular tee data and removed interp2d API prevent claiming a
current verified integration. No candidate code/tables or publisher PDF is
redistributed. See air/DUCT_FITTING_DATA.md for contracts and executed evidence.

Fitting-data recovery reuses existing saved-chain/body fingerprints,IfcOpenShell
property-set reading and workflow_status dependency grouping. It preserves full
source-plan requirement records and saved assumed-construction classifications
instead of building another requirements parser or inferring product data. Native
requests,source/model mutation controls and actual recovery grouping execute;
no upstream engine or licensed database is added. See air/DUCT_FITTING_DATA.md.

The official ASHRAE2021 sharp rectangular tee page42 explicitly cross-references
page38's main table. Selected source cells stay private;the existing pinned
SciPy adapter executes two actual main queries with native quantity conditions.
Existing IfcOpenShell world-placement APIs supply port-axis deflection;NumPy
cross/dot and atan2 avoid a new geometry engine. Body/flow references remain
source-bound,and source wall friction/interactions/installation stay unresolved.
No upstream coefficient database or engine implementation is copied. See
air/DUCT_FITTING_DATA.md and evidence/duct-main-loss-study.json.

Transition quantity binding reuses the verified IfcOpenShell0.8.5 centred BRep
authoring/inspection contract,NumPy ring data and existing source-chain checks.
It reads saved inner/outer stations,not another loft/mesh/pressure engine. Pinned
python-hvac ConvergingTransitionA9B API axes were inspected against actual native
quantities;three cases exceed candidate length-ratio support and one is bounded,
without an engine run or coefficient/physical applicability claim. Official
ASHRAE shape-conversion diagrams are not treated as these rectangular bodies.
No new dependency or upstream implementation/database is copied. See
air/DUCT_FITTING_DATA.md and evidence/duct-transition-quantities.json.

Transition source flow guards reuse the saved native transition classifier and
existing bounded SciPy table adapter. They compare explicit source coverage with
native contraction/expansion/mixed geometry before numeric interpolation,without
another flow or geometry engine. Native/reversed/mixed controls retain unknown
coefficients for missing or incompatible declarations. No new dependency or
coefficient database is introduced. See air/DUCT_FITTING_DATA.md.

Whole source-tree studies reuse delivery.context,duct_junction_review saved-native
LINE/source correspondence and duct_equivalent with fluids1.3.1. Original adapter
glue enumerates declared paths and retains nominal centreline contributions;no
network/friction engine or alternate geometry is rebuilt. Physical fitting trims,
local losses and fan/boundary data are not inferred. Actual47-section/20-outlet
execution and source mutation/shared-branch controls run. No new dependency or
upstream implementation is copied. See air/DUCT_SYSTEM_PATHS.md.

HVAC packaging now calls the existing duct_system_paths postprocessor after the
new saved-native workflow;it does not recreate its graph/friction or source
checks. Package-level controls verify exact source handoff,omission,stage failure
and later source mutation without native/PDF mocks being treated as engineering
evidence. No new engine/dependency is added. See air/HVAC_PACKAGE.md.

Transition equal-angle screening reuses native saved-ring angle extraction and
the existing bounded SciPy table-condition checks. Official ASHRAE2021 page20
Fitting4-4 geometry was visually inspected;no publisher table is copied. The
absolute width/height angle difference permits explicit source conditions without
a replacement loss engine. Actual four-body quantities,synthetic positive and
negative controls and the saved-chain workflow execute. This does not infer
source conditions or make a published correlation physically applicable.

HVAC project configurations reuse workflow.validate_plan input discovery,existing
SHA256 provenance and hvac_package orchestration rather than adding another
workflow,requirements parser,solver or external CLI. Closed settings and explicit
host runtimes address omitted review flags without commands in document data.
Source/setting mutation and incomplete-inventory controls execute separately from
native evidence. No new engine,dependency or upstream implementation is copied.
See air/HVAC_PROJECT.md for the source-pinned replay contract.

Preliminary coursework reviews reuse existing planning_records,input blockers,
numerical producers,delivery template/audit and independent scalar arithmetic.
No new requirements parser,loss engine or simulation library is added. Readable
audit sections reuse Python html escaping and native HTML details elements;
source/evidence JSON and existing acceptance gates are unchanged. Actual source
review,scoped assertions and native package evidence remain distinct from tests
of review consistency. See workflow/COURSEWORK_SCOPE.md and workflow/DELIVERY_REVIEW.md.

Saved-schedule equation review reuses the pinned fluids1.3.1 producer and existing
delivery/junction native-source binding. Python math evaluates identities and
the stored Colebrook residual;no replacement numerical solver is built. Actual
classroom chart inspection finds zero native drawings and one raster image on
the chart page,so the pinned vector pdf2plot path cannot yield its curve readings.
The official ASHRAE chapter corroborates the equation family without substituting
its webpage for the original printed edition. Source conditions and graphical
readings stay separate. No new dependency or copied coefficient database.

Flexible-duct routing restrictions reuse the existing regulations count/maximum
evaluation pattern and source/edition/workflow gates. A thin adapter derives
counts from individual sourced assertions rather than another rules engine or
an unsupported CAD-based fire classifier. The official FSD2/2023 PDF was fetched,
hash matched and page14 visually checked. Existing source-native terminal review
stages only declared design-line identity;unknown boundary/attachment facts remain
pending. No external dependency or inferred product/installed metadata is added.

ADPI per-fact evidence reuses the existing source-pinned screen,package and
project inventory rather than a new classification/ADPI engine. A shared settings
reader binds supplemental document bytes and interpretation notes at all three
entry points. Source/mid-run/late-stage mutation checks execute;documents do not
set applicability facts. The course-specific mapping is retained separately from
other manufacturer/handbook taxonomies and unresolved physical conditions. No
new dependency or copied manufacturer catalogue is distributed.

ADPI report integration reuses settings_inputs and the existing adpi_screen
engine for exact replay,plus the established HTML/ReportLab4.4.9 report path.
It adds no ADPI prediction model or new document engine. Existing six numeric
tables retain their contracts;source-scoped paragraphs and source notes are
verified in extracted PDF text. Nested source rechecking strengthens standalone
rendering. Forged review/omitted paragraph/source-mutation controls are separate
from actual native drawing/report execution and visual evidence.

Work-plan CLI handoff reuses workflow_draft,plan_documents,validate_plan and the
existing reviewed decomposition transform. No parser,semantic classifier or new
CAD/BIM engine is introduced. A thin argparse interface exposes source coverage
templates and preservation of the original plan through a new output. Existing
pinned MIT public documents,source review and credited decomposition supply the
actual replay;no upstream material is recopied into distribution. See
workflow/WORK_PLAN_HANDOFF.md and its executed evidence.

Diffuser operating points reuse existing fluids1.3.1 piecewise-linear
interpolation,terminal_throw.evaluate and source/workflow binding. No new loss
solver or acoustic engine is built. Existing reviewed manufacturer performance
tables already contain Ps/NC;the original rendered page supplies separately
reviewed Pt columns and explicit NC conditions. The thin adapter preserves those
columns,source provenance and exact inherited flows. NC interpolation is not
implemented:published adjacent rows remain references only. No dependency or
manufacturer document/table is added to distribution. See air/TERMINAL_PERFORMANCE.md.

Terminal-performance packaging reuses the executed standalone adapter via its
shared settings_inputs reader and existing hvac_package/hvac_project stages.
No new engine or dependency is introduced. Complete document/table/method pins
enter replay configuration and late-stage checks;the index links the unchanged
standalone pressure/NC report. Native/report replay and mutation controls remain
distinct from product,acoustic,ADPI or full fan-pressure acceptance.

Declared diffuser-layout studies reuse existing air_allocation.prepare,
service_areas/ Shapely2.2.0 and terminal_throw.evaluate/fluids1.3.1. The actual gap
is comparing explicit layout choices against those already executed engines,
not another solver or CAD engine. Thin source-pinned orchestration adds planar
panel and cardinal-ray diagnostics;it does not implement a jet simulation or
automatic physical interpretation. No new upstream package or copied engine.
Actual three-layout comparison retains original sources and unselected results.
See air/AIR_LAYOUT_STUDY.md.

Planar terminal revision reuses existing ezdxf1.4.5 editing/serialization and
air_terminal_drawing.inspect,air_tree_flow.aggregate,duct_sheet.snapshot. The
gap is a source-bound copy update of existing panel/label/flex entities,not
another CAD engine or live MCP interface. A thin adapter retains original
rigid/VAV geometry and full entity snapshots,then feeds the existing native
AutoCAD workflow. No dependency or upstream implementation is added/copied.
Saved-DXF checks remain separate from fresh native reopening/plotting and full
physical/engineering acceptance. See air/TERMINAL_LAYOUT_REVISION.md.

Whole-source straight backbone uses existing duct_junction_review and
duct_system_paths source checks,then transforms selected source sections into
bim/rectangular_geometry inputs. Pinned IfcOpenShell0.8.5 authors/verifies native
hollow walls;official spatial.assign_container/root.remove_product APIs remove
the temporary internal envelope from final export. Existing clash/Manifold3D
checks expose retained untrimmed-node interference. No new geometry/kernel,
fitting solver or dependency is introduced. This source bridge is distinct from
the blocked FreeCAD/IfcMCP0.9 native geometry routes documented earlier,and does
not complete physical connections or actual installation. See air/DUCT_BACKBONE_IFC.md.

Finite-elbow source integration reuses duct_backbone_ifc.compile_model,
bim/rectangular_geometry/rectangular_elbow native bodies and official
IfcOpenShell spatial/port operations. Thin source-radius and two-end budget
logic fills the actual gap;there is no new bend kernel or inferred catalogue.
Existing raw clash checks retain remaining failures. Actual47-straight/8-bend
export and16 cap-matched IFC links execute;two specified-radius corners remain
blocked. No new dependency or copied upstream source. See air/DUCT_ELBOW_BACKBONE.md.

The first modular MOOSAS provider wraps the already executed upstream XML/GEO
exchange rather than rewriting it. Contract validation reuses installed
jsonschema4.26.0 (MIT),now pinned in the modules optional dependency. Own versioned
schemas and thin core/provider glue preserve source/face checks and host/runtime
isolation. Actual3-space and public2-space calls pass;disabled and MEP-only inputs
remain unavailable/failed with no payload. Upstream Apache-2.0 pin/attribution and
isolated dependency versions stay unchanged. This is not another engine,an
accepted ordinary IFC loader or proven component replacement. See platform/MODULES.md.

Spatial-provider substitution reuses the already pinned IfcOpenShell0.8.5
(LGPL-3.0-or-later),thermal_binding.extract and existing space_contacts helper.
The actual gap is a native provider adapter for the established common payload,
not a new geometry solver. A fixed subprocess keeps native imports outside the
core. No dependency/source vendoring is added. Actual two-project switching
matches full neutral payloads;both providers preserve failed zero-space inputs
and disabled states. Shared extraction means this is interoperability evidence,
not independent geometric corroboration. See platform/MODULES.md.

Workflow integration reuses workflow.execute/validate_plan/verify and existing
requires_pass gates rather than adding a second DAG scheduler. A thin module
bridge discovers hashed request sources and trusted method schemas;host CLI
selects compatible providers/runtimes. Existing module result verification runs
before later tasks and during workflow verification. No new dependency or solver
is added. Five actual native/MOOSAS scheduling scenarios retain independent
execution and pending engineering acceptance. See platform/MODULES.md.

Neutral-to-annual inheritance reuses thermal_binding.validate_contract,
thermal_geometry.boxes/adjacency and annual_energy.validate/run. The gap is a
source-verified geometry handoff into an already implemented analysis input,
not another thermal engine. Explicit mapping/orientation and non-geometric
template settings remain separate. No new package or upstream engine code is
added. Actual MOOSAS/native preparations produce the same3-space input;host
restrictions still prevent an actual inherited annual simulation. See platform/MODULES.md.

Selection-aware diagnosis/review reuses workflow_status.diagnose,
delivery.context/template/assess and modules.verify_result. The gap was binding
host provider overrides to source/method inputs,not another execution engine.
A thin canonical selection record and verified module-state adapter preserve
pending reviews and existing recovery-root grouping. No new dependency or
upstream source is added. Eight actual source-bound review paths and single-task
override regression controls execute;see platform/MODULES.md.

Author-to-spatial inheritance reuses workflow.IFC_ARTIFACTS,bim.run and the
existing module providers/thermal adapter. The gap is automatically binding a
new saved producer artifact into the versioned request,not another IFC importer
or authoring engine. Public plan/assets reuse attributed synthetic thermal-ifc
and annual-weather examples. No new dependency or copied engine is added.
Four actual authoring-to-input workflows execute;complete simulation/design
remains pending. See examples/modular/README.md.

Spatial lighting rule binding reuses regulations.evaluate,source_paths and
lighting_rules.office_check plus the existing pinned HK office LPD pack and
official EMSD source. The actual gap is inherited neutral-space area/identity,
not another rule engine or new legal thresholds. No new dependency,upstream
source copying or legal interpretation is introduced. Each sourced fixture-W
inventory and statutory-area/edition fact remains explicit. Six actual source-
pinned workflow cases execute with current geometry and replay checks;see
platform/MODULES.md and evidence/spatial-lighting-rules.json.

The native IFC authoring provider wraps the existing bsa.bim CLI and pinned
IfcOpenShell0.8.5 (LGPL-3.0-or-later) in an isolated subprocess. The gap is a common
model-artifact contract with saved-model/report hashes and provider-independent
downstream selection,not a new authoring engine. Existing circular/rectangular
geometry code and native reopen checks remain unchanged/pinned. No dependency
or upstream code is added/copied. Six actual authoring-to-consumer scenarios and
source/frame/disable controls execute. Only one authoring implementation is
verified;see platform/MODULES.md and examples/modular-authoring-plan.json.

Model-artifact drawing integration reuses the existing ifc_views saved-profile
reader,GUID/label checks,ifc_native guarded isolated Core Console save/reopen and
cad_sheet fixed-scale plotting. Common artifact resolution is a thin adapter;
no drawing/CAD engine or native dependency is rebuilt/copied. Existing pinned
IfcOpenShell,ezdxf and pypdf remain in use,with the installed licensed AutoCAD
2027 host. Actual three-DWG/three-page plotting and all rendered-page inspections
execute;centreline-only limitations and hydraulic/full design gaps remain.
See examples/modular-drawing-plan.json and platform/MODULES.md.

The rectangular air-budget module directly calls the existing rectangular_network
CLI/network budget with the already pinned fluids1.3.1 (Caleb Bell,MIT;installed
LICENSE.txt inspected). The gap is a typed analysis boundary and correct completed-
but-numerically-failed gating,not another solver or a substitute native simulation.
No package/source vendoring or new engine is added. Raw branch/node reports stay
available,common results are cross-checked,and independent native work continues
through pressure/velocity/invalid/disabled controls. See platform/MODULES.md and
evidence/modular-air-budget.json.

Saved-native budget binding reuses network_binding._prepare,
rectangular_binding.inspect_saved and rectangular_network.run instead of the
legacy combined runner that regenerates IFC. The gap is common-model/source
resolution and typed binding evidence,not another geometry or friction solver.
Existing fluids1.3.1 MIT and IfcOpenShell0.8.5 LGPL attribution/pins remain;no new
dependency or upstream source is copied. Six actual straight/bend/failure/disable
workflows and metadata/real-profile mismatch controls execute;see platform/MODULES.md.

Common-budget fan handoff reuses rectangular_fan_binding.verified_study/run,
rectangular_fan.solve/run and existing pump bisection/interpolation machinery.
The gap is explicit inherited input identity and source/result replay,not a new
fan solver,curve extraction or equipment selection engine. Optional network_input
artifact references replace filename guesses. No new dependency or upstream
source is copied. Seven actual workflows and legacy fan handoff/selection tests
execute;synthetic curves do not establish real product suitability. See platform/MODULES.md.

The steady-water module wraps the existing bsa.epanet CLI/worker and evaluate
routine,using pinned WNTR1.5.0/EPANET2.2 rather than adding another engine or
loader. Existing water-binding/circulation adapters remain unchanged;the gap is
typed graph output,raw-result replay and workflow gating. Installed WNTR's
LICENSE.md was inspected:Revised BSD,with existing separate EPANET/native notices
retained under third_party/licenses and THIRD_PARTY.md. No new dependency or
upstream implementation is copied. Six actual workflows and60 targeted test
invocations execute;native-model/jurisdiction consumers and full acceptance
remain unfinished. See platform/MODULES.md and evidence/modular-water-graph.json.

Saved-native water integration directly calls existing water_binding.run,
derive/reconcile,ifc_drawing.extract and the same EPANET worker/evaluator through
a fixed script. The actual gap is verified model-artifact resolution and common
binding/raw/result references,not another solver or geometry importer. Existing
WNTR1.5.0 Revised BSD,EPANET notices and IfcOpenShell0.8.5 LGPL-3.0-or-later
attribution remain under THIRD_PARTY.md;no dependency or copied engine is added.
Six actual native workflows and53 targeted invocations execute. Other native
fitting variants,HK handoff,product/physical acceptance remain unfinished.

Saved-water rule consumption reuses the existing epanet_pipe_regulations
quantity binding (extracted unchanged into prepare) and regulations.evaluate/
water_pipe_rules.check. No new friction engine,code threshold or dependency is
introduced. The consumer resolves verified common artifact refs,not provider
filenames,and preserves independent source/classification/edition assertions.
Four actual hash-pinned EMSD BEC2024 trials and11 targeted invocations execute.
Initial CLI/API evidence is retained above;workflow task/gate integration follows.

The existing module_water_rules consumer now also dispatches through the current
workflow scheduler. This adds exact parent/source identities,replayed status,
same-authoring drawing gates and retained missing/failed states,not another legal
or hydraulic engine. The public staging helper copies existing circulation inputs,
pack and verified cached official bytes. No dependency or upstream implementation
is added. Six actual workflow scenarios and85 targeted invocations execute;
typed common rule output and full engineering/jurisdiction acceptance remain pending.

Native-water drawing composition reuses ifc_views,ifc_native,cad_sheet and licensed
isolated AutoCAD2027;only source settings/staging/gates are added. Actual2DWG and
2-page output passes native/reference checks but fails actual visual review due
to straight leaders crossing other projections/leaders. The existing original
route_annotations.layout was checked against this exact gap:plan returns4pieces,
direct front input fails on zero-length end-on symbols. No replacement planner
or new upstream dependency is added;multiview adaptation remains unverified.
See evidence/water-rule-drawing-gates.json. Retain current engine/licence notices.

The visual fix uses a source-keyed tag/parameter-list convention instead of
claiming the finite-pipe planner supports end-on glyphs. Original bounded graphic
placement glue reuses route_annotations.expand and the existing ezdxf,IFC and
native save/reopen/plot pipeline. No dependency,engineering solver or upstream
implementation is added/copied. Saved-DXF tag identity and conservative graphic
box checks are verified;actual2DWG/2page output is separately inspected.14 targeted
invocations:13pass,1optional native skip. The full route_annotations planner remains
unintegrated into multiview end-on handling. See evidence/keyed-view-tags.json.

Characteristic-length trace gap: reuse existing pinned Shapely2.2.0 nearest-point and polygon-ring operations inside air_layout_study. Existing allocation/throw engines and lengths remain;add geometric hit/control provenance only. No new dependency or physical jet solver. Ten tests and actual three-layout/960-direction replay execute;topology does not verify wall semantics,installation or ADPI applicability. See air/AIR_LAYOUT_STUDY.md.

Common rule-output gap: reuse pinned jsonschema validation and existing regulation/water-pipe evaluators plus saved-native producer verification. A thin RuleAssessment projection preserves exact IDs,source editions/clauses and original status;no new rules engine,source pack or dependency. Fresh IFC/EPANET/official-source workflow executes;full acceptance and jurisdiction-provider replacement remain pending.

Registered rule-provider gap: wrap the existing module_water_rules consumer with the trusted modules registry,existing request/result validator and original rule replay. No new engine,dependency or rule interpretation. Official cache is an explicit repository-local host path. Fresh legacy/provider output equality and unavailable controls execute;workflow replacement and a second jurisdiction remain unfinished. See networks/RULE_PROVIDER.md.

Automatic rule dispatch gap: reuse existing module_water_rules task/dependency gates and registered provider runner. Optional trusted provider field materializes the exact upstream producer and keeps legacy plans unchanged. Existing verifier dispatches nested reports and delivery rechecks producer,basis,pack,source and disable identities. Actual enabled,disabled and failed-rule scenarios execute;no new engineering engine or jurisdiction pack.

Cross-project water scope conflict: reuse the existing verified producer binding/system GUID and pinned IfcOpenShell reader to inspect the actual selected system. Explicit domestic cold/hot labels reject the HVAC-only consumer before rule output. No new legal method or geometry engine. Independent native domestic ring hydraulics execute and wrong-scope rules reject;existing chilled-water positive control passes.

Spatial retained-evidence gap: reuse existing source-pinned native/MOOSAS audit records and common jsonschema validation. Project exact GUID,origin,size,area and contacts during result rereading;check original source/process correspondence. No new geometry kernel or simulation engine. Actual3space native/pinned-MOOSAS runs match and schema-valid common-payload substitutions reject. Retained projection consistency is not independent geometry extraction or authenticated execution.

Modular electrical gap: reuse existing engine.calculate and cli.run plus pinned ezdxf1.4.5,common request/result/jsonschema and workflow gates. No new electrical solver,ratings,physical model or rule defaults. Thin typed single-phase circuit adapter retains electrical kW/VA/current/voltage units and source replay. Actual1circuit/2circuit projects and pass/fail/disable gates execute;fault/native/jurisdiction acceptance remains pending. See power/MODULAR_ELECTRICAL.md.

Common electrical-to-rule gap: reuse electrical_paths.calculate_paths/bind_facts and existing regulations.evaluate/source_paths. Shared rule_assessment now projects both electrical and water scoped results without a new rule engine. Source replay must reproduce the inherited branch report before explicit radial feeders supply total-path metrics. Existing pack/official bytes unchanged;new numeric overrides reject. Actual pass/exceeded/unknown/missing controls execute. Initial consumer is CLI/API only;automatic provider/task gates remain unfinished.

Automatic common electrical rules gap: compose the existing module_electrical_rules consumer with workflow source discovery,dependency gates,coverage scheduling and delivery correspondence. No new numerical/rule engine. A public source-only builder records original hashes and omits only the computed metric from the standalone basis. Exact producer and declared topology/basis/pack/cache are rechecked before downstream work and at completion. Native/replacement release consumers remain unsupported and reject.

Native common-electrical handoff: reuse pinned ezdxf1.4.5 (MIT) and existing native_cad isolated AutoCAD converter/plotter, with proprietary installed AutoCAD2027. No new CAD kernel or numerical engine. Add strict source/DXF audit and exact passing-rule lineage. Actual initial coincident-source plot failed visual review; staged explicit schematic layout fixes it without changing electrical calculations. Independent DWG reopen and corrected PDF visual review execute; physical routes and complete electrical acceptance remain pending. See evidence/module-electrical-native.json.

Registered electrical rules: reuse existing module_electrical_rules plus the trusted modules runner and water_rules adapter pattern. No new engine or external dependency. Pin the same existing official bytes;execute direct/registered equality and unavailable/pending/fail controls. CLI/API boundary only;automatic registered workflow dispatch remains unfinished. See power/ELECTRICAL_RULE_PROVIDER.md.

Automatic registered electrical rules: reuse existing module runner,water-rule materialization pattern,electrical workflow gates and native_cad. No new third-party dependency/engine. Execute actual producer-to-registered-rule-to-DWG/PDF chain and four blocked controls. Reuse module_state diagnostics for registered water/electrical rules;no inferred physical repair. Source/disable/task identities remain verified. See evidence/electrical-rule-provider-workflow.json.

Rule host-selection gap: extend the existing workflow_modules trusted override configuration and method/source pinning to the two existing registered rule adapters. Reuse their consumers,materialization,disable gates and module diagnostics;no new regulation engine,dependency or jurisdiction. Actual unchanged-plan enabled/disabled trials execute across electrical and saved-native HVAC water. Cross-domain selections reject. A second provider for either capability remains unfinished. See evidence/rule-host-selection.json.

Common requirements gap: reuse existing workflow.validate_plan/plan_documents,documents.extract and pinned jsonschema4.26.0 through the trusted module runner. No new language/geometry/engineering engine. Inventory all source passages,declared obligations and unresolved inputs;verify complete source replay. Actual electrical/water/HVAC project inputs and fresh automatic project_start execute. Semantic interpretation and design binding remain unfinished. See workflow/REQUIREMENTS_MODULE.md.

Common requirements consumption: reuse existing source-replaying requirements provider and workflow/delivery input and requirement matrices. A thin host binding pins the exact plan/result and preserves blockers before existing domain execution;no new semantic/numerical engine. Actual electrical/native-water/HVAC project runs and CLI trial execute. Same-byte wrong-plan,unavailable inventory,acceptance rewrites and stripped binding reject. Semantic design-input generation remains unfinished. See evidence/requirements-workflow-binding.json.

Original terminal source gap: reuse terminal_throw and pinned fluids1.3.1 interpolation plus existing workflow input discovery/hash checks. Optional source_document binds the actual original manufacturer PDF without introducing a parser,solver or dependency. Actual9row source review/640independent Decimal case checks and native plot review execute in the separate coursework workspace. Source-byte identity is not graphical correctness or ADPI acceptance. See evidence/terminal-original-source.json.

Schedule correspondence review: reuse existing duct_sheet,duct_sheet_native,native reopen export and delivery review;independent Decimal formatting/velocity arithmetic reads the retained47section/235cell data and labels. No new solver,CAD engine or dependency. Actual project run and pixel-equal plot review execute in the coursework workspace. Conditional table presentation is distinct from unresolved sizing/friction/geometry/installation acceptance. See evidence/duct-schedule-native-review.json.

External equation-review gap: reuse existing duct_schedule_check and duct_junction_review,extending only their output guard to the existing explicit host workspace policy and pinning workspace.py. No new friction solver,chart extractor or dependency. Actual47section/16,779candidate audit executes in the coursework workspace;25related tests pass. Official ASHRAE2021source corroborates the equation family,but2013classroom raster readings/physical applicability remain unverified. See evidence/external-duct-equation-review.json.

Native-stub common analysis gap: reuse existing spatial_stub_friction native
source reader, network.friction_factor and pinned fluids1.3.1 (MIT), common
jsonschema contracts and workflow materialization/disable gates. No new solver
or dependency. Exact source/model correspondence is retained; numerical case
completion cannot clear physical-development, joint, fan or full acceptance.
See air/MODULAR_STUB_FRICTION.md for executed cases and remaining scope.

Straight-friction review visibility gap: reuse verified common friction payloads,
module verifier and workflow_status diagnosis. No new solver, dependency or
regulatory threshold. Project source-classified applicability/property/network
review requests separately from numerical execution failures. See
air/FRICTION_REVIEW_QUEUE.md for executed evidence and limitations.

Engineering-review presentation gap: reuse delivery.assess/render and verified
workflow_status requests, existing HTML escaping and source-bound review
records. No new calculation, geometry engine, dependency or regulatory method.
Preserve scoped reviewer assertions separately from engineering acceptance and
retain original failure gates. See workflow/DELIVERY_REVIEW.md.

Terminal physical-geometry gap: review official Krueger dimensional submittal
and manufacturer Revit archive before another authoring adapter. Reuse existing
IfcOpenShell/Revit paths where supported, not a new geometry kernel. Model index
expressly limits dimensional use; nominal neck, actual dimension A and clear
bore must stay distinct. Preserve proprietary attribution and local-only source
bytes. Add a generic assumed-bore request using the existing verified payload
review; no new solver or numerical substitution. See
air/TERMINAL_PRODUCT_GEOMETRY_SOURCES.md.

Saved RFA text-inspection gap: compare the native Revit inventory adapter
(currently blocked by documented host signing policy) with read-only compound
file inspection. Reuse pinned olefile0.47 and standard XML parsing for retained
PartAtom text only. No custom structured-storage parser, geometry kernel or
loader workaround. Preserve raw units and unverified default semantics. Native
geometry, formulas and connectors remain pending. See bim/RFA_METADATA.md.

Automatic terminal-count/position gap: reuse existing source-room balance,
spatial_terminal_revision, air_allocation/service_areas, Shapely2.2.0 clipped
interior points and fluids1.3.1 bounded catalogue calls. Existing study/factory
requires explicit manually authored centres; bounded grid enumeration adds
proposals while retaining original area/flow/product sources. No new geometry
engine, pressure solver or dependency. Existing DXF/native adapters produce the
selected schematic; plot-window revision remains explicit. See
air/AUTOMATIC_TERMINAL_SEARCH.md for executed evidence and remaining scope.

Automatic candidate-to-BIM gap: extend the existing verified candidate-plan
factory with explicit same-room template references; reuse existing IFC
envelope/inlet/stub authoring and inherited common-friction/coordination tasks.
No new engine or dependency. New placements retain old parameter values as
explicit design choices with original classifications separately pinned, not
as new measurements. Preserve complete source tasks/requirements and rerun
all downstream checks. See air/SPATIAL_TERMINAL_CANDIDATE_PLAN.md.

Single-command terminal iteration gap: reuse terminal search, verified full-plan
factory, bsa.source-requirements, workflow.execute and workflow_status.diagnose.
The existing project_start handles conservative raw-source handoff and
hvac_project repeats a configured package; neither performs this studied
terminal-to-BIM iteration. Add orchestration and exact new-plan inventory
rebinding, not another solver or dependency. No implicit geometry templates,
provider substitution or acceptance transfer. See air/TERMINAL_ITERATION.md.

Directed route-plane gap: retain the existing heading-state Dijkstra/heapq
search and fixed-bore pressure optimizer; add sourced endpoint constraints and
an explicit signed-cardinal local/world frame. Reuse existing IfcOpenShell
straight/quarter-elbow bodies, saved geometry reconciliation, elevation binding
and ezdxf projection. Existing signed-axis bodies already support these planes;
no new engine or dependency is needed. Preserve the pinned dependencies and
existing attribution/licenses. Legacy obstacle-height extrusion remains XY-only;
full volumetric obstacle extraction is not implemented by this extension.
See air/DIRECTED_ROUTE_PLANES.md for executed evidence and remaining limits.

Saved endpoint gap: existing product_alignment aligns one junction/connector
bundle; connector_ports derives bidirectional CAD anchors. Neither derives a
grid route from two saved open circular wall caps. Reuse pinned IfcOpenShell
get_ports/get_port_element/get_element_systems/get_local_placement utilities,
product_alignment.aligned_placement's proper-rigid guard, native hollow
extrusion parameters and route_optimize instead of adding a CAD or routing
engine. New route_ports only binds these boundaries and checks saved endpoint
correspondence. Existing IfcOpenShell/NumPy licenses and attribution remain
unchanged; no new dependency. See air/SOURCE_PORT_ROUTING.md for exact supported
sources and separate-IFC/physical-joint limitations.

Same-file port-route gap: existing duct_fitting_chain merges a rectangular tee/
transition/span tree with product-relative frames; its canonical cap and
rectangular roll contracts do not cover the circular searched route. Reuse its
native shape_hash/properties helpers, pinned IfcOpenShell project.append_asset,
shared reuse_identities, system.connect_port, system/spatial assignment and
saved schema validation. Add exact source-preservation and local-chain checks
rather than another BIM authoring engine. Read the installed upstream append
API's unit and name-reuse contracts; require metre IFC4 and disable name-only
reuse. Existing IfcOpenShell LGPL attribution/licensing remains unchanged; no
new dependency. See air/JOINED_ROUTE.md for executed limits, including logical-only
interfaces and unchanged original pressure boundaries.

Circular joined-material gap: retain existing IfcOpenShell mesh extraction,
circular wall/finite-elbow analytic volume specifications, solid_clash.from_mesh,
and pinned Manifold3D intersection/union. Existing duct_fitting_chain and
rectangular_tee_assembly already check material unions, independent volumes and
boundary-bore Euler topology; tee_geometry/product_ports already use cylindrical
bore probes. Reuse these engines and tests' physical counterexamples in a thin
local circular-chain QA adapter. Do not replace the raw clash/clearance policy,
repair models, infer joints or reinterpret probe success as full-bore/CFD or
installation acceptance. No new dependency; existing attribution/licenses apply.

Joined-chain pressure gap: existing ifc_network/network_binding reconcile
original per-body K stored in IFC; they cannot silently assign missing source-wall
or interface losses, nor move original pressure stations. Reuse the existing
network/fluids prescribed-flow calculator, circular specification and saved elbow
arc-length reader. Add an explicit source-classified boundary/roughness/loss
policy, derive the full local chain from saved directed ports, and retain a
per-body ledger. Do not write assumed K into the source IFC or call this a fan
operating point/ambient-gauge model. No new solver or dependency.

Full source-wall pressure stations also need both true native end caps, not only
the selected join port. Reuse the route_ports native extrusion/placement approach
and existing product_alignment proper-rigid guard in circular_native.straight_wall.
Reject a displaced free port even if its distance equals the extrusion depth,
and reject an outer boundary with an actual external peer. No coordinate repair,
extra component or new engine is inferred. Preserve matching compiler-generated
straight-only aggregate K once through its canonical body ledger.

Circular fan intersection gap: existing rectangular_fan already adapts bounded
pump._solve hooks to air-only total-pressure semantics, fixed terminal pressure,
minimum design-flow/velocity checks and no electrical-power inference. Its area
preparer is rectangular-specific. Reuse validate_curve, operating_network,
pump._solve and the existing circular network calculator with a circular
area/Reynolds preparer. Bind only the exact source-checked extended pressure
network; preserve inlet/common-reference/level-boundary assumptions and reject
static curves, fluid mismatch and out-of-domain brackets. No new solver or
dependency, and no real product/installation/stability certification inferred.

Circular catalogue gap: extract the existing rectangular fan ranking loop into
its shared screen(options, trusted_evaluator) function; both domains now call it.
Reuse existing catalogue validation, eligibility and preferred-unknown mechanical
rules. Reuse circular_fan's native source reconstruction through source_project
for both catalogue context and individual trials. Selected handoff reconstructs
all original candidates and exact source ranking, then reruns the selected curve
independently. No new numerical or ranking objective engine and no dependency.
The existing published mechanical-table/class gate remains active when supplied;
missing hardware/curve applicability is not converted into a product certificate.

Operating-airflow BIM gap: the official isolated IFC MCP metadata adapter is
verified for scoped pump text properties, not this selected air operating state.
Keep its runtime/contract unchanged. Reuse pinned IfcOpenShell0.8.5 pset.add_pset /
pset.edit_pset (documented explicit IFC value support), explicit IfcPropertySingleValue
units, existing source-preservation snapshots and saved schema checks. Reuse the
selected fan/source replay rather than copy a scalar or infer motor input. Add
separate calculated scenario properties; do not overwrite original design values,
author a pretend fan body or change whole-system flow on unrelated elements.
No new dependency or numerical engine.
