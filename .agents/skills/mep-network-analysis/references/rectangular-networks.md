# Rectangular air trees and bound model revisions

## Budget a declared network

For level prescribed-flow rectangular air trees, read
`docs/air/RECTANGULAR_AIR_NETWORKS.md` and select `bsa.rectangular_network` or workflow
kind `rectangular_network`. Require actual internal width/height, explicit sourced
`method_basis` assertions and local-velocity fitting coefficients. Use actual
rectangular area for velocity and hydraulic diameter for turbulent friction. Never
substitute round-equivalent area or circular laminar 64/Re. Positive Re<4000, nonlevel
nodes and unknown applicability are unsupported. This adapter has no saved geometry or
Hong Kong-rule binding. Retain fan operating point, acoustics, fire/smoke and complete
acceptance requirements separately.

For a modular air budget, use `module_analysis` with `fluids.rectangular-air-budget` and
a source-pinned `analysis.air.rectangular-tree` request. It reuses the existing
`rectangular_network` calculator/fluids 1.3.1. See `docs/platform/MODULES.md` and
`examples/modular-analysis-plan.json`. Preserve typed units, raw branch/node results and
separate completed/numerical-fail states. Only a numerical pass may satisfy
`requires_pass`. Do not change targets to hide failure. Declared lengths/K/applicability
are not saved-native geometry, fan selection or full engineering acceptance. Other
analysis-provider replacement is unverified.

## Bind the route to saved sections and bends

For source-model bound rectangular straight routes, use `rectangular_network_binding`
rather than manually copying width/height/length into pressure inputs. Read
`docs/air/RECTANGULAR_AIR_NETWORKS.md`. Omit node elevations and segment
dimensions/lengths, require exact source port-chain coverage, retain independent saved
wall/port checks and pressure failures. It does not revise the model from a catalogue
selection or resolve junction/fan/installation/regulatory acceptance.

For level rectangular straight/finite-90-degree-bend chains, read
`docs/air/RECTANGULAR_ELBOWS.md` and use `rectangular_network_binding`. Omit aggregate
`minor_k` when a bend is present. Require per-piece sourced excess K above centreline
Darcy friction. Preserve exact saved arc length, section-roll/opposed-normal joints and
native dimension/K/port checks. No circular fitting coefficient is inferred. Catalogue
bend redesign remains unsupported. Curved sheets have scoped native evidence in
`docs/air/RECTANGULAR_ELBOWS.md`. Real K/stations, fabrication and full acceptance
remain pending.

For saved-native rectangular binding, use `fluids.rectangular-ifc-budget` with
`analysis.air.rectangular-ifc-tree`. `module_analysis` may inherit `module_authoring`
using a project/binding-only template. The workflow binds its exact IFC and canonical
source. See `examples/modular-bound-analysis-plan.json` and `docs/platform/MODULES.md`.
Do not repeat dimensions/elevations or replace the model. Existing source derivation and
saved solid/profile/port/connection reconciliation must pass. `geometry_bound` means
source/native agreement. Installed truth, K, junction physics, fan selection and
complete acceptance remain pending.

## Screen dimensions and rerun the chosen model

For bounded rectangular duct sizing, use `bsa.rectangular_design` or workflow
`rectangular_network_design` with project/catalogue per
`docs/air/RECTANGULAR_AIR_NETWORKS.md`. Reuse the existing exhaustive finite search and
save/rerun the chosen rectangular input. Require sourced width/height/roughness/options,
a declared score and explicit fixed-route/local-K applicability across sizes. Preserve
no-feasible and unsupported candidates. Do not substitute the old circular
network/model-binding tools for `selected-network.json`. Geometry, fan, acoustics/fire
and Hong Kong acceptance remain separate.

After `rectangular_network_design`, use `rectangular_network` with `depends_on`
referencing that producer and omit project. The consumer reconstructs and verifies the
selected source candidate before fresh pressure analysis. Replacement inputs,
no-feasible selection and changed artifacts block. See
`docs/air/RECTANGULAR_AIR_NETWORKS.md` and `selected-plan.json`. This handoff is
geometry-free and does not establish spatial, fan or regulatory acceptance.

To propagate rectangular catalogue selection into native source-defined straight ducts,
use `rectangular_model_design` with project/model/binding/catalogue/geometry. Source
each option's wall thickness separately. Preserve route/K assumptions and rejected
spatial choices. Require stable identities, fixed endpoints and fresh native-bound
pressure reconciliation. Read `docs/air/RECTANGULAR_AIR_NETWORKS.md`. This does not
establish physical branch junctions, fan selection, clashes or Hong Kong acceptance.
