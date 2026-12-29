# Pump curves, screening and handoff

## Evaluate a fixed-speed curve and electrical input

For a fixed-speed liquid pump curve, read `docs/water/PUMPS.md` and use
`pump_operating_point`/`bsa.pump` only with an explicit single-terminal
fixed-total-pressure/free-flow assumption. Preserve the full source curve and separately
declare a positive solver bracket. Never cross an unsupported Reynolds transition or
extrapolate. Review residual/flow bounds, capacity, upper-bound velocity and selected
rerun. Source the equal pump-port elevation basis and fluid applicability. Only
explicitly combined wire-to-water efficiency permits an electrical-input estimate. Keep
pump-only efficiency, nameplate rating, starting current and the separate electrical
project distinct. Branch flow, controls, NPSH and complete acceptance remain pending.

To carry a passing pump estimate into a new electrical scenario and IFC properties, use
`docs/power/PUMP_ELECTRICAL.md`. Bind actual source-port/pump GUIDs and the electrical
device explicitly, replay source data and preserve the baseline load/hardware. Do not
copy the operating estimate over the canonical design input or infer motor rating/PF
from hydraulic power.

## Check duty and standby separately

For a sourced one-duty/one-standby tank-transfer design, use `bsa.plumbing_pump_set` /
workflow kind `plumbing_pump_set` and `docs/water/HK_PLUMBING_PUMPS.md`. Each role
solves its own route/curve at the common receiving boundary and must meet the same
target alone. Do not sum standby flow. Keep each input hash and role failure. This is an
explicit sequential-operating design mode, not proof of installed redundancy, controls,
parallel operation or IFC identity.

## Screen circulation pumps and handle a failed baseline

For a supplied finite single-pump circulation catalogue, use
`bsa.circulation_pump_design` and `docs/water/CIRCULATION_PUMP_DESIGN.md`. Require
sourced curves/preferences, thermal targets and pipe-rule bases. Keep baseline and every
rejection. Select only a combined pass and rerun it. Select nothing if every candidate
fails. Do not infer efficiency, extend a curve, or treat standalone screening as an
updated IFC pump design.

Pump catalogue screening is workflow kind `circulation_pump_design` with catalogue,
`thermal_basis`, `rule_basis`, pack, sources, and either project or `depends_on`
referencing earlier `water_coordination`. The inherited mode rechecks the saved
IFC/native bundle and derives the exact network before screening. Omit project. Both
modes preserve source/catalogue hashes. Use `water_network` with `depends_on`
referencing screening and omit project to inherit its verified selection. A gate alone
with unrelated explicit input does not establish correspondence.

Inherited screening requires a passing baseline by default. For intentional iteration,
set `allow_failed_baseline: true` only on `circulation_pump_design` inheriting
`water_coordination` and follow `docs/water/SELECTED_PUMP_IFC.md`. The adapter rechecks
saved geometry/native hashes and reevaluates raw results. Only
pressure/delivery/velocity target failures qualify while numerical, engine and curve
checks must pass. Original failure and aggregate `execution_pass` remain false. Explicit
`requires_pass` on the baseline still blocks search. A passing revised selection permits
new IFC and fresh checks, not retrospective baseline acceptance. For no-feasible results
retain every rejection and obtain a justified revised catalogue or design constraint.
Never extrapolate a curve or relax targets solely to obtain a pass.

## Write a selected curve to the bound model

To record a screened curve back onto a saved circulation IFC, use
`bsa.selected_pump_ifc` and `docs/water/SELECTED_PUMP_IFC.md`. Screening must use the
exact `water_binding` producer input. It preserves original files, writes curve
provenance to the bound pump GUID and rebinds a revised template. Workflow kind
`selected_pump_ifc` takes `depends_on` referencing screening that inherited
`water_coordination`. Template, binding and catalogue are inherited automatically.
Follow it with `ifc_circulation_checks` for fresh revised-model thermal/rule results and
`ids_check` for declared information requirements. Real pump shape, motor, NPSH, clash
and full acceptance remain pending.
