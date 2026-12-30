# Roadmap

## Current stage

The Windows workflows cover [occupied rooms](workflow/OCCUPIED_ROOMS.md),
[shared air systems](workflow/SHARED_AIR.md) and [routed services](workflow/ROUTED_AIR.md).
Each guide describes its input requirements, supported design changes and
remaining checks. Use the [reuse survey](REUSE_SURVEY.md) to find maintained
algorithms, external engines and the evidence behind each integration.

[Building design](optimization/BUILDING.md) joins the eligible annual
supply and lighting alternatives to cold water trees and single-phase
radials. It uses hourly meters, electrical losses, EPANET, discounted costs
and measured IFC reservations. The independent mixed-integer check covers
the generated catalogues. Unmodelled levels and service systems remain open.

[Distribution design](optimization/DISTRIBUTION.md) generates supply routes,
feed assignments and branching topologies from measured obstacles and room
duties. The finite search combines duct sizing, controls and discounted
costs. The annual examples also couple lighting or room equipment to the
selected intake pressure. A conditional opening remains a review item.

[Design optimization](optimization/STUDIES.md) connects finite design choices,
pressure controls and building performance. The selected point depends on
the supplied objectives, constraints, candidate catalogue and operating cases.
The [worked studies](../benchmarks/optimization/README.md) cover independent
duct sizing with lighting and HVAC, room-by-room controls, pressure uncertainty,
strict priorities and regret under uncertain weights. The
[equipment comparison](optimization/STUDIES.md#compare-equipment-and-controls-together)
keeps product-specific mounting limits and can protect comfortable hours
in every served room against a reference design. A
[matched control study](../benchmarks/optimization/README.md#value-of-separate-controls)
can link or separate heating and cooling settings under the same annual
electricity ceiling. The [two-speed comparison](optimization/STUDIES.md#balance-the-two-speeds-or-protect-every-room)
can minimize the worst shortfall and calculate how much energy individual
comfort requirements need. A separate [hourly check](optimization/STUDIES.md#test-independently-varying-speeds)
uses aligned temperature histories to bound comfort if room air speed
varies during the year. [Controller studies](../benchmarks/optimization/README.md#controller-resolution-and-hourly-speed)
distinguish limiting available commands from simulating new setpoints.
The [shared setpoint check](optimization/SEARCH.md#shared-setpoints-across-several-decisions)
finds how many commands preserve several preferred designs while retaining
the original room controls. Recorded observations can also explain
conflicting limits and the metric changes from a named reference. Search bounds apply
to explicit finite catalogues. Site calibration, system topology, equipment
availability and construction readiness still require project evidence.

## Full goal

Preserve an end-to-end building-services workflow:

1. Extract requirements and source interpretations; retain missing inputs.
2. Author editable AutoCAD/BIM models, diagrams, details, annotations and sheets.
3. Perform source-backed electrical, HVAC, lighting, water and energy analysis.
4. Optimize whole-building performance across disciplines. Vary system design
   and controls together, retain the baseline, exclude constraint violations,
   expose Pareto alternatives and identify the limits of the search. Rebuild
   the selected model and recalculate performance from its saved geometry.
5. Revise designs with dependency tracking and independently verified reuse.
6. Reconcile drawings, calculations, equipment information and reports.
7. Verify native reopening/plots and return explicit engineering review items.

Measured values, assumptions and targets stay separate. Bring feasible licensed engineering
algorithms into BSA as attributed source modules with native drawing regression checks. Pin and
provision larger shared engines. Use the user's installed Revit and AutoCAD for their native formats.

## Required architecture and reuse


1. Prioritize MOOSAS for architectural geometry transformation,space recognition/
   zoning,analysis-model exchange and energy/daylight/radiation/airflow workflows.
   Prefer direct calls or licence-compatible code reuse of mature modules over
   rewriting their engines. Pin versions,retain author/licence/NOTICE/modification
   records and execute compatibility tests. Latest upstream documentation is not
   evidence of an installed or executed capability.
2. Keep public data contracts and task orchestration independent of application,
   engine,jurisdiction and course. Version units,coordinate frames,IDs,source and
   assumption records,diagnostics and execution/acceptance states explicitly.
3. Keep AutoCAD,Revit and IFC as replaceable authoring/read/write adapters.
   Native MEP objects,connectors and DWG/RVT delivery belong to the corresponding
   adapter. MOOSAS space modelling is not native MEP installation modelling.
4. Use independent,replaceable performance adapters around MOOSAS or other
   verified upstream engines. Test,disable and replace modules independently.
   Host paths/environments belong in configuration;core code must not depend
   on private coursework paths or execute commands selected by a brief.
5. Keep Hong Kong as the first independent replaceable jurisdiction pack.
   Editions,applicability and official sources remain separate from modelling
   and calculation. MOOSAS templates are neither HK regulations nor measured
   project facts.
6. Separate intake,professional design,analysis,checking/iteration and delivery.
   Different assignments reuse project configuration and their own sources.
   Avoid accumulating course-specific helpers as the primary architecture.

Completion requires source-linked editable artifacts, native reopening and visual review where applicable, cross-project reuse and a demonstrated component substitution.

## Remaining engineering work

| Area | Remaining boundary |
| --- | --- |
| Optimization | Demonstrate coupled design and control on measured buildings. Extend coordinated floor searches to vertical distribution, plant alternatives, equipment maps, lifecycle carbon and uncertainty. Distinguish a complete finite search from sampled alternatives. |
| Shared data | Broaden air/electrical/lighting projections while preserving other typed domain contracts; refine conservative dependency consumers |
| Knowledge | Curate more applicable primary sources with edition/page/conditions; retrieval alone does not establish applicability |
| CAD/BIM | Extend layouts/annotations and source geometry; retain GIS/site, room-program and shading gaps, broader native Revit networks and delivery beyond the [verified two-pipe elbow](../adapters/revit/README.md#create-and-reopen-a-native-two-pipe-elbow-route), and installation/product verification |
| HVAC | Complete source-backed full pressure, fitting/equipment losses, physical joints, manufacturer applicability and fan/motor/operating constraints |
| Water/electrical | Extend supported networks, real equipment, protection/coordination and model-driven handoff within explicit source/rule boundaries |
| Lighting/energy | Retain optical/geometry/weather applicability; sparse photometric coordinates and new simulations require their separate checks |
| CFD | Keep existing mesh/solver/convergence evidence and unresolved physical validation; CFD is not a coursework delivery prerequisite |
| Regulations | Expand scoped rule coverage without inferring whole-project statutory compliance or inventing clauses |
| Distribution | Validate additional platforms/package layouts and broader real projects before expanding supported release claims |

Domain construction choices, raw failed controls, product/curve limitations and
unresolved obligations remain in their focused guides and evidence. A successful
local study does not clear an entire real network or certify installation.

## Working rules

Work from existing project results. Keep coursework in the selected project. Preserve
source originals, failed baselines, engineering limits and upstream notices.
Use [workflow/START_USING.md](workflow/START_USING.md) for operations and
[the module guide](platform/MODULES.md) for implementation boundaries.
Keep temporary jobs and test installations in the [work area](workflow/STORAGE.md).
