# Prescribed-flow circular trees, sizing and rerouting

## Check the flow and pressure assumptions

Read `docs/networks/NETWORKS.md` before interpreting pressures. Use
`python -m bsa.network <project.json> --out <new-run>` or the `network` workflow
adapter. Install the optional network dependency. Source every flow, internal diameter,
route length, roughness, fitting K, fluid property and allowable velocity/pressure. Do
not derive a route length from unrelated coordinates or manufacture a regulation table
value.

This adapter supports only connected directed trees with prescribed withdrawals,
constant-density Newtonian fluid and fully filled circular sections. It rejects
transitional Reynolds numbers and loops. Do not map a closed chilled-water loop,
partially filled drain, pressure-dependent sprinkler network or rectangular laminar duct
into it merely to obtain a result.

The pressure contract is total (static plus velocity), common-reference, with elevation
potential separate. Convert a supplied static requirement only when velocity/basis are
justified. Otherwise retain it as unresolved. Level air examples do not validate
vertical ambient/stack pressure treatment. Use fittings K referenced to each local
segment velocity. Do not confuse a Darcy factor with a Fanning factor.

Review segment calculations and node margins, source-required pressure and critical
path. Failed targets must remain failed or trigger a versioned design iteration. A
passing budget does not prove passive flow splitting, balancing, a fan/pump operating
point, motor electrical power, cavitation, acoustics or code compliance. Keep these
gates explicit.

## Bind the model and check a saved route

For geometry-linked work, read `docs/networks/NETWORK_BINDING.md` and use the
`network_coordination` adapter or `bsa.network_binding`. Keep elevations, length and
internal diameter out of the network input. Derive these from explicitly bound model
ports and source-backed diameter properties. Require connected straight axis-aligned
port-centre chains and saved IFC reconciliation. Do not derive circular diameter from an
envelope width. The standalone synthetic network fixtures remain independent unless
explicitly bound.

Keep IDs aligned with actual schedules and models. Geometric binding does not prove
circular product solids, junction shape, fitting K, clashes, balancing or professional
acceptance. Preserve those gates separately.

For fresh prescribed-flow analysis of an existing or metadata-revised straight hollow
IFC route, use workflow kind `ifc_network` with project/model/binding and exactly one
ifc or `depends_on`. It reuses source reconstruction, saved profile/port reconciliation
and the existing pressure solver. Read `docs/bim/IFCMCP_TRIAL.md`. Require same-model
downstream drawing gates. Retain failed targets. This adapter excludes elbows and does
not infer products, pump curves or full compliance.

## Size a fixed route and revise IFC

For bounded sizing/design iteration, read `docs/networks/NETWORK_DESIGN.md` and use
`network_design` or `bsa.network_design`. Require a sourced finite catalogue and
explicit allowed options for every segment, objective and search bound. Keep
demands/routes/K/limits fixed under a sourced size-invariance assumption. Never relax
acceptance to make a choice pass. Preserve the baseline, all failed/error candidates and
the selected rerun. If no option qualifies, report the failure and request revised
source or design constraints. A finite-catalogue material-score optimum is not a
cost/carbon estimate or full engineering optimum. Explicitly update/reconcile BIM after
sizing. Do not infer outside dimensions from internal diameters.

For authored-model iteration, read `docs/networks/NETWORK_MODEL_DESIGN.md` and use
`network_model_design`. Require a shared canonical project UUID and separately sourced
outside-envelope catalogue. Preserve world endpoints and original model data. Retain
space-containment rejection reasons before hydraulic ranking. Verify saved IFC
internal/outside dimensions, stable device/port IDs and the model-derived pressure
rerun. This supports fixed straight centrelines and bounding envelopes, not automatic
rerouting, fitting resizing or collision acceptance.

## Compare alternative paths

For candidate planar rerouting read `docs/networks/ROUTE_SEARCH.md`. `route_model`
compiles declared finite-grid paths with finite bends into hollow IFC and pressure
inputs. `route_optimize` additionally selects minimum dissipative pressure at fixed bore
and prescribed flow. Require sourced obstacles, grid, OD, bore, radius, containing
space, elevation and separate K for losses in excess of centreline friction values.
Retain the length baseline and failed targets. Use a downstream `ifc_clash` task with
reviewed actual contact-port GUIDs and sourced exclusion regions. Search rectangles do
not prove saved IFC obstacle correspondence or self-clearance. The example coordination
plan checks represented pipe pieces only. Broader spatial, product, native drawing and
visual acceptance remain separate.
