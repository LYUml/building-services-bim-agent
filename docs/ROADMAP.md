# Roadmap

## Current stage

BSA supports [room units](workflow/OCCUPIED_ROOMS.md), [shared air systems](workflow/SHARED_AIR.md)
and [routed services](workflow/ROUTED_AIR.md) on Windows.
[Distribution design](optimization/DISTRIBUTION.md) generates and sizes routes from
room duties and measured obstructions. [Building design](optimization/BUILDING.md)
compares supply air, lighting, water and power layouts together.

[Optimization](optimization/STUDIES.md) covers equipment and control choices,
annual performance, comfort limits and uncertainty. Results apply to the
alternatives and operating conditions evaluated. Field calibration, equipment
availability and installation still require project evidence.

## Full goal

1. Extract requirements, document interpretations and flag missing inputs.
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

## Architecture and reuse

- Keep [module contracts](workflow/MODULAR_ARCHITECTURE.md) independent of applications, engines, jurisdictions and individual projects.
- Prefer [MOOSAS](workflow/MOOSAS_MODULE_MAP.md) for geometry, space recognition, analysis model exchange and supported energy, daylight, radiation and airflow studies.
- Keep AutoCAD, Revit and IFC adapters replaceable. Verify native MEP objects and connections in the relevant host.
- Maintain Hong Kong as a separate rule pack with explicit editions, source references and applicability conditions.
- Record source pins, licences, compatibility tests and substitution evidence in the [reuse survey](REUSE_SURVEY.md).

## Remaining engineering work

| Area | Remaining boundary |
| --- | --- |
| Optimization | Demonstrate coupled design and control on measured buildings. Extend coordinated floor searches to vertical distribution, plant alternatives, equipment maps, lifecycle carbon and uncertainty. Distinguish a complete finite search from sampled alternatives. |
| Shared data | Broaden air/electrical/lighting projections while preserving other typed domain contracts and refine conservative dependency consumers |
| Knowledge | Curate more applicable primary sources with edition/page/conditions. Retrieval alone does not establish applicability |
| CAD/BIM | Extend layouts, annotations, site geometry, room programs and shading. Test native Revit networks beyond the [two-pipe elbow](../adapters/revit/README.md#create-and-reopen-a-native-two-pipe-elbow-route) and verify equipment and installation constraints. |
| HVAC | Complete source-backed full pressure, fitting/equipment losses, physical joints, manufacturer applicability and fan/motor/operating constraints |
| Water/electrical | Extend supported networks, real equipment, protection/coordination and model-driven handoff within explicit source/rule boundaries |
| Lighting/energy | Retain optical/geometry/weather applicability. Sparse photometric coordinates and new simulations require their separate checks |
| CFD | Keep existing mesh/solver/convergence evidence and unresolved physical validation. CFD is not a coursework delivery prerequisite |
| Regulations | Expand scoped rule coverage without inferring whole-project statutory compliance or inventing clauses |
| Distribution | Validate additional platforms/package layouts and broader real projects before expanding supported release claims |

Domain construction choices, raw failed controls, product/curve limitations and
unresolved obligations remain in their focused guides and evidence. A successful
local study does not clear an entire real network or certify installation.
