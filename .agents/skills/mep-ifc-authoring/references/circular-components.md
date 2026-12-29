# Round walls, elbows and equal-bore tees

## Author a straight wall

For actual straight round wall bodies, read `docs/air/CIRCULAR_GEOMETRY.md`. Opt into
the explicit mixed geometry scope and `body_shape: straight circular wall`, with
separately sourced internal/outside diameters and opposite end-face-centre ports. The
saved IFC must pass hollow-profile, oriented connected mesh/bore, annular volume, bounds
and outward-port-axis checks. Preserve the distinction between an analytic IFC wall and
its approximate QA mesh, and between this generic straight body and manufacturer/fitting
geometry. Never infer a circular body or wall parameter from electrical ratings or a
single bounding dimension.

## Bind elbows to actual ports and arc lengths

For finite circular 90-degree elbows read `docs/air/CIRCULAR_ELBOWS.md`. Require
explicit bore/outside/radius/centre/signed axes and actual end-face ports. The Body is a
source-parametric tessellated wall with a separate exact circular Axis, not an analytic
swept Body. Keep native oriented-mesh, bore, independent volume and source-index checks.
Constant-density directed tree routes may derive physical arc length and explicitly
sourced K for losses in excess of centreline friction per piece. Reject aggregate K
duplication. Saved EPANET routes support these finite elbows through
`docs/water/WATER_BINDING.md`. Broader fittings, product and viewer acceptance remain
unresolved. Require a separate saved-model clash check.

Circular elbows use compact native IfcTriangulatedFaceSet storage per
`docs/bim/IFC_MESH_STORAGE.md`. Legacy polygonal meshes remain readable. Preserve exact
source coordinates/indices and full native/bore/volume/EXPRESS checks. Do not lower
geometric resolution, waive checks or infer viewer/DWG acceptance from the smaller file
or a successful network-only reconciliation.

For a saved smooth minor circular duct bend, use `round_bend_quantities` per
`docs/air/THREE_DIMENSIONAL_OUTLETS.md`. Require explicit metre/radian conventions, a
hollow radial profile, independent Axis and actual owned caps. The 80-branch candidate
assumes a terminal drop. Record the 81 graph components and missing equipment and bend
pressures. Geometry is not installed flex approval.

## Check contacts on the saved elbow

The finite elbow `examples/circular-elbow/coordination-plan.json` runs saved-IFC clash
checking after the pressure binding. Source new contact regions and clearances for each
actual project. Never inherit this synthetic policy as a code rule. Require full
geometry/solid coverage and both nonempty outside-to-full clearance proofs for the two
example joints. Regression controls must reject unchanged-port wall intrusion and a
close bore obstacle while accepting a small object inside the empty curved bore. The
numerical example does not establish product, viewer or installation acceptance.

## Place one tee and draw the selected revision

For a single equal-bore hollow tee with three butt-ended straight stubs, use
`tee_assembly` in `docs/bim/IFC_TEE_TRIAL.md`, not the envelope BIM adapter.
`examples/tee-trial/plan.json` and `placed-plan.json` are synthetic software fixtures.
Supply sourced tee/pipe dimensions and a canonical `project_uuid`. Optional sourced
rigid placement uses `origin_m` and a right-handed 3x3 rotation. Keep all 13
product/port GUIDs stable for revisions. Require saved wall/bore/volume, placement,
world endpoint, port topology and material-intersection checks. Use `tee_drawing`
inheriting `tee_assembly` for the local X/Z outside-outline diagram and GUID schedule,
then `ifc_native`. The example in `examples/tee-trial/drawing-plan.json` gates both on a
same-model `tee_split` check. Inspect the actual printed PDF after native reopening. The
path still lacks a multi-tee schema, manufacturer joint detail and general network
solution. For coefficients, use
[mep-network-analysis](../../mep-network-analysis/SKILL.md). Do not claim placement
support in this separate adapter changes the envelope adapter's limits.

For `tee_selection` delivery, `tee_drawing` inherits the selected producer and verifies
catalogue/source/artifact correspondence before resolving its model/specs. Preserve
`selected_paths` checks. No replacement spec or IFC is permitted. The labelled local
diagram contains T1/P1/P2/P3 callouts and model-derived overall/reach dimensions.
LINE/TEXT dimensions are not associative CAD DIMENSION entities. Regenerate after model
revisions. Read actual PDF pixels and keep geometric dimensions distinct from
installation allowances.
