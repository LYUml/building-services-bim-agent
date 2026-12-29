# Discipline workflows and prerequisites

## Water demand and site drainage

For domestic-water or sanitary-drainage demand, route to ../../mep-network-analysis/SKILL.md and docs/water/PLUMBING_DEMAND.md. Distinguish supply loading units, independent identical-appliance probability and wastewater DU arithmetic. The available methods do not infer mixed-fixture supply tables. For Hong Kong drainage, also use ../../mep-regulations/SKILL.md and docs/water/HK_DRAINAGE.md: workflow drainage_connections checks declared restricted-floor connections, then drainage_stack_demand inherits that exact individual inventory with depends_on and a sourced DU/use basis. Require pass before intended downstream tasks. Unknown full-stack inventory or routing remains pending even if the limited floor check passes. Preserve real survey, separate-pipe/building demand, stack/vent sizing, saved CAD/BIM correspondence and drawing/report requirements. These numerical checks do not complete a plumbing assignment.

For bounded site drainage preparation, read docs/water/SWMM_TRIAL.md. Workflow kind drainage_input takes a source-linked project and emits editable SWMM input only. Use examples/drainage-preparation/plan.json as a synthetic planning example: native hydraulic simulation and engineering review are separate unresolved requirements. SWMM's native DLL is currently blocked by host policy. Do not substitute preparation_pass for continuity, capacity, surcharge or Hong Kong compliance. Building sanitary-stack, vent and fixture-loading design remain unsupported by this adapter.

## Pump input power after a change

For a proposed replacement, check the supply phase and pump model first. Follow
[mep-electrical](../../mep-electrical/SKILL.md) and the
[pump and electrical handoff](../../../../docs/power/PUMP_ELECTRICAL.md).
`pump_electrical` needs a passing `pump_operating_point`, the same network
and saved IFC pump and port GUIDs, combined wire-to-water efficiency and
operating power factor. A `circulation_pump_design` result alone cannot supply
that evidence. Retain baseline design loads, failed attempts and circuit hardware.
Limit the comparison to single-phase steady operation. Check three-phase loads,
motor ratings, starting and protection separately.

## Pump revision and IFC exchange

For saved circulation pump iteration, follow docs/water/SELECTED_PUMP_IFC.md: water_coordination → circulation_pump_design → selected_pump_ifc → ifc_circulation_checks and ids_check. Read ../../mep-network-analysis/SKILL.md for the catalogue and hydraulic contract. Inherited model/selection inputs cannot be replaced. This chain updates curve properties, not manufacturer pump geometry. Keep physical clash checks and native drawing/plot review as separate required tasks when the brief calls for drawings. The synthetic runner alone is not a full assignment deliverable.

For inspecting an existing IFC inventory or adding source-backed text metadata to an existing pump, use ../../mep-ifc-mcp/SKILL.md. Its isolated official server has executed query/property evidence. Inventory is workflow kind ifc_query with an explicitly supplied isolated runtime. Source-bound pump text editing is workflow kind ifc_metadata and revised models require fresh downstream checks. Route physical modeling, calculations and drawings to existing domain adapters. The local 0.9.0 geometry kernel is blocked by application control, so advertised MCP plotting must not be selected as an available delivery path.

For a scoped equal-bore tee assembly, route to ../../mep-ifc-authoring/SKILL.md and docs/bim/IFC_TEE_TRIAL.md. Registered workflow kinds tee_assembly and tee_losses provide saved geometry and inherited signed-coefficient diagnostics. They support a sourced rigid placement but do not complete a branched hydraulic design or drawing deliverable. Preserve those remaining assignment requirements explicitly. Select other verified tools or implement the missing integration rather than narrowing the brief to the example.

## Electrical drawing prerequisites

When requirements include cable-product bend constraints, route to mep-electrical and docs/power/CABLE_BEND_LIMITS.md. Schedule three_phase_bend_limits on the intended numerical producer and exact saved IFC/binding/basis, then require its pass before drawing. Product/source/installed-or-pulling identity, diameter and radius datum must be explicit. Unknowns remain pending. Do not substitute geometry validity or numerical convergence for product selection, source interpretation or complete regional acceptance.

When electrical geometry must coordinate with building/MEP obstacles, use docs/power/CABLE_COORDINATION.md and three_phase_coordination as a same-model prerequisite before drawing. Preserve native solid/clearance and coverage failures. The earlier ideal-node shared-end fixture fails without a real sourced interface and must not receive an invented waiver. Generic source-box staging is available through ifc_obstacles, with a deliberate new IFC revision/binding/fresh study. Declared 30 mm demo targets are not code limits.

## Daylight preparation

For concept daylight input conversion use docs/lighting/HONEYBEE_SCENE.md and bsa.honeybee_scene with an explicit isolated Honeybee runtime. It rechecks native facade/source and creates saved HBJSON, upward grids and punched Radiance polygons. This is not annual simulation. Keep solver_ready=false while site/ground/weather/detailing and validated runtime/recipe are missing. Do not substitute electric-light illuminance or generated sensor files for sDA/ASE/DGP.

Honeybee input conversion is now unified workflow kind honeybee_scene: inherit an earlier concept_facade, supply only basis and explicit CLI --honeybee-python. Reject source/runtime overrides from plan content. Missing runtime stays pending without outputs. Retain original engineering work packages, native producer/source pins and full scene/annual acceptance gaps. Conversion pass is not a performance result.

## FDS temperature benchmark

For the pinned Windows FDS benchmark, start with examples/fds/plan.json and
the FDS section of docs/REUSE_SURVEY.md. Use a host-configured --fds-release
with the workflow CLI or MCP. The uniform probe may satisfy the stated point
temperature check at exported precision. Keep project CFD applicability and
design review linked to their own requirements and evidence.
