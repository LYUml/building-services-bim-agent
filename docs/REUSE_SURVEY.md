# Reuse survey

Use the [drawing tool inventory](research/DRAWING_UPSTREAM_AUDIT.md) to check which
capabilities BSA maintains and which need a host. The records below give the source,
revision or hash, integration decision, checks run and limits of each result.
See [third-party notices](../THIRD_PARTY.md) for attribution and licences.

| Engineering task | Evidence and decisions |
| --- | --- |
| [Room layouts, outlets and DX services](research/ROUTED_ROOMS.md) | Outlet coverage, equipment selection, service routes and revisions |
| [Ventilation and air handling](research/VENTILATION.md) | Pressure budgets, filters, ventilation openings, heat and moisture |
| [Operating conditions and the envelope](research/OPERATING_CONDITIONS.md) | Winter capacity, operating schedules, controls and room boundaries |
| [Editable networks and floor drawings](research/NATIVE_NETWORKS.md) | Native branches, transitions, fittings, labels and physical connectivity |
| [Shared air and split systems](research/SYSTEM_SELECTION.md) | System choice, gravity drains, return air, issue packages and revisions |
| [Native model verification](research/NATIVE_REVIEW.md) | Connector direction, terminal duties, hydronic services, schedules and warnings |
| [Performance analysis and independent review](research/PERFORMANCE.md) | Annual simulation, fan response, operating points and controls |
| [Outdoor installations and field checks](research/FIELD.md) | Noise, weather, airflow measurements, service clearance and placement |
| [Building cases and retrieval](research/BUILDING_CASES.md) | Residential systems, roof plant, design cases and evidence for reuse |
| [Tool selection and project data](research/PLATFORM.md) | Drawing tools, IFC, project identity, analysis inputs, MCP and release handling |
| [Engineering calculations and upstream sources](research/ENGINEERING.md) | Airflow, CFD, water, lighting, electrical checks and earlier upstream evaluations |
| [Commands and engineering workflows](research/WORKFLOWS.md) | Design iteration, source binding, multi-service workflows and output checks |
| [CAD and BIM adapters](research/CAD_BIM.md) | Revit, IFC, DWG readback, bridge selection and native floor delivery |

Add new findings to the relevant task record. Keep source code, example data and
standards permissions separate. Record the location of the maintained code or
adapter and the regression result. Put temporary output in the [work area](workflow/STORAGE.md).

## Air duty review and tool registration

The [module review](platform/MODULARITY.md) separates existing per-terminal
checks from model traversal. The calculation uses the original BSA comparison
in L/s. Physical path tracing retains the existing attributed implementation
in `_bim/port_paths`. No new numerical algorithm, SDK or external dependency
was introduced. The MCP boundary uses the same pinned Python SDK and fixed worker
operations. The review records the differential checks and remaining host limits.

## Signed Horizun Revit bridge trial candidate

The [Revit bridge record](research/CAD_BIM.md#signed-horizun-revit-bridge-trial-candidate)
covers the pinned host adapter, trial results and installation constraints.

## Survey orientation, thermal enclosures and leaders on reopened plans

The [survey corrections](research/PERFORMANCE.md#survey-orientation-thermal-enclosures-and-leaders-on-reopened-plans)
document the model inputs and checks used by the outdoor siting comparison.
