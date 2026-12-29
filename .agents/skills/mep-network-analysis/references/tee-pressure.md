# Tee losses, prescribed flows and flow split

## Inspect the source and coefficient convention

When replacing synthetic fitting data with manufacturer inputs, read
`docs/workflow/PRODUCT_INTAKE.md` and inspect the source-pinned record under
`sources/products`. Keep nominal size, pipe OD, bore and fitting envelope separate.
Equivalent pipe length cannot be inserted as K or converted to the current tee-face
contract without sourced reference-pipe/velocity and pressure-station applicability. A
research record with unresolved fields is not a `tee_selection` candidate.

For the supported saved tee assembly, read `docs/bim/IFC_TEE_TRIAL.md` and use workflow
`tee_losses` with basis and `depends_on` referencing an earlier `tee_assembly`. Model
and source specs are inherited. Replacements are forbidden. The pinned fluids
correlation diagnostic accepts either main-leg inlet, two positive prescribed outlet
flows and sourced density/correlation assumptions. Retain signed coefficients referenced
to combined inlet velocity and source-linked inlet/outlet GUIDs. Do not clamp negative
run coefficients, treat K times dynamic pressure as terminal pressure, inject these
directly into nonnegative local-velocity segment losses, or collapse finite ports to a
zero-loss node. Full network balance, fitting friction/reference stations, product
applicability and passive flow split remain unresolved. A passing diagnostic cannot
satisfy a required hydraulic design.

## Choose a pressure budget or a split calculation

For sourced complete tee-face coefficients, `tee_pressure` budgets prescribed outlet
flows and `tee_split` solves an interior split bracket at fixed total flow with
adjustable source pressure. Both inherit an earlier `tee_assembly` and require basis.
`tee_split` additionally requires control. Read `docs/bim/IFC_TEE_TRIAL.md`. In split
mode, the basis inlet pressure is available capacity and outlet target pressures are
exact boundary values. Original run/branch flow inputs are replaced. Constant
coefficients need a declared interval applicability source. Optional `coefficient_table`
supplies sourced, strictly ordered fraction/`k_run`/`k_branch` rows. Interpolation
replaces both constant K values and cannot extrapolate beyond the table. A bracketed
table solution does not prove uniqueness. Unbracketed endpoints do not prove absence of
interior roots. No-root, residual, source-capacity, velocity and net-dissipation
failures cannot release declared consumers, and checked consumers must use the same IFC
producer. Neither mode automatically adopts Crane diagnostic coefficients or represents
a pump-curve solution.

## Screen sizes and issue the chosen revision

For bounded bore/OD iteration, use workflow `tee_selection` with catalogue and
`docs/bim/IFC_TEE_TRIAL.md`. Each candidate supplies geometry and loss sources. Common
duty, placement, topology and solver acceptance cannot change to obtain a pass. Keep all
candidate failures and require selected regeneration/re-solve. Selection follows
declared preference, not inferred cost. If no candidate qualifies, block delivery.
`examples/tee-trial/selection-plan.json` hands the selected IFC/specs to `tee_drawing`
and `ifc_native`. Do not draw the original rejected model.
