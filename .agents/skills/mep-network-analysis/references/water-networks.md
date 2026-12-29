# Water graphs, loops and thermal transport

## Review a steady EPANET graph

For branching water flow, parallel pipes, loops or pressure-dependent demand, read
`docs/water/WATER_GRAPHS.md` and use `water_network`/`bsa.epanet` with the pinned
optional water runtime. Keep static head metres distinct from old total-pressure Pa.
Source routes independently from schematic coordinates. Require explicit global PDA law,
numerical budgets and full fixed-speed curves. Review native artifacts, reopened active
input, signed flows, continuity, reservoir boundaries, independent pipe-energy residuals
and pressure/delivery/velocity/pump targets. Source absolute/relative energy tolerances.
Never widen them to hide a failure. Review the declared legacy engine
gravity/viscosity/unit conventions. Relative viscosity <=0.001 is ambiguous and
rejected. Preserve converged-but-failing cases. Never infer electricity from native
default efficiency or claim a standalone graph is IFC-bound without the saved-model
adapter. Actual products/routes, physical correlation applicability and domain
acceptance stay pending.

For declared steady water/circulation graphs, use `module_analysis` with
`wntr.epanet-steady` and `analysis.water.steady-graph` per
`examples/modular-water-plan.json`. It wraps the existing WNTR 1.5.0/EPANET 2.2 worker.
Inspect native files, raw/report agreement and source/raw evaluator replay. Preserve
signed flow and static head in metres of water. A completed study with failing numerical
checks blocks dependent work. Worker failure has no hydraulic payload. Geometry, HK
rules, pump electricity and full acceptance remain unverified through this boundary. See
`docs/platform/MODULES.md`.

## Bind the saved route and finite elbows

For geometry-bound EPANET graphs, read `docs/water/WATER_BINDING.md` and use
`water_coordination`/`bsa.water_binding` on the saved IFC. Omit all bound
elevations/lengths/diameters from the hydraulic template. Require exact selected-system
element, port and connection coverage using GUIDs, actual hollow profiles, reversible
pipe ports and directed pump ports. Preserve signed per-piece flows and input/copied-IFC
hashes. Coincident zero-loss nodes must be explicit. Straight-only routes may use
sourced aggregate fitting K. Finite elbow routes require the per-piece loss contract
below. Finite separated node ports, unknown pieces and diameter changes cannot be
silently collapsed. Whole-building scope, detailed fittings, physical coordination and
visual/domain acceptance remain pending.

For finite elbows in saved EPANET routes, read the finite circular elbow section of
`docs/water/WATER_BINDING.md`. Require `fitting_sources` and exact `piece_losses`
coverage on every affected route, omit template aggregate `minor_k`, and verify saved K
metadata. Only supported source-parametric metre-based 90-degree hollow elbows qualify.
Physical node/fitting applicability and complete installation acceptance remain pending.

For a saved-native water graph, use `wntr.ifc-steady` with
`analysis.water.ifc-steady-graph`. `module_analysis` may inherit `module_authoring` with
a project/binding-only request. See `examples/modular-bound-water-plan.json`. Require
exact selected-system GUID/port/connection coverage and derive dimensions from native
hollow profiles. Reject repeated lengths, bores and elevations. Verify the copied IFC,
derived input, binding and raw numerical replay. Preserve static head and signed flow.
Source/native agreement does not accept physical nodes, K, products, clashes, HK rules
or a complete design. See `docs/platform/MODULES.md`.

## Check circulation and thermal duty

For zero-withdrawal pumped circulation read `docs/water/HVAC_CIRCULATION.md` and
explicitly select `EPANET steady circulation graph`. Require a sourced fixed-head
reference on one side connection, one fixed-speed pump and an explicit return path.
Check zero net reference exchange and positive circulation along with native
mass/energy/curve checks. The reference is not an expansion-vessel model.
Constant-property thermal duty and scoped saved-IFC/pipe-rule binding are supported by
the respective adapters. Achieved temperatures, terminal controls and full HVAC
acceptance remain pending.

For sourced thermal transport targets on circulation pipes, read
`docs/water/CIRCULATION_DUTY.md` and use `bsa.circulation_duty`. Require explicit
thermal power, density, specific heat, design temperature difference, flow direction and
fluid applicability sources. Preserve native hydraulic and thermal-flow failures
independently. Passing flow capacity does not prove heat exchanger performance, achieved
temperatures, complete load coverage or regulatory conformity.

Use workflow kind `circulation_duty` with project/basis and downstream `requires_pass`
gates for thermal transport. Known downstream `water_network`/`circulation_duty`
consumers must use identical hydraulic input bytes. Verify workflow integrity. This does
not bind IFC, equipment heat transfer or regulatory scope.
