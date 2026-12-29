# Fan operating points, screening and recovery

## Use the exact circular pressure result

For a material-checked circular local chain, use `route_pressure` with explicit
outer-boundary, roughness and source/interface loss decisions. Read extended pressure in
`docs/air/EXTENDED_ROUTE_PRESSURE.md`. To solve a supplied total-pressure fan curve, use
`circular_fan_operating_point` depending on that exact passing pressure producer. Read
circular fan in `docs/air/CIRCULAR_FAN.md`. Keep the original airflow as the minimum
duty and retain weak/unbracketed curves. Convergence alone does not release drawing. The
current fan contract requires level external common-reference stations, matching fluid
properties and a turbulent bounded curve domain. Air power is separate from motor
electrical input. Native fan equipment, flow metadata, real product applicability and
full engineering acceptance remain pending.

For finite circular fan catalogues, use `circular_fan_selection` on that pressure
producer, then `circular_fan_operating_point` on the selection with no replacement
curve. See catalogue screening in `docs/air/CIRCULAR_FAN_SELECTION.md`. Inspect retained
candidates and `unresolved_preference`. A preferred unresolved mechanical identity
blocks selection. Preferences are declared choices. Do not infer cost, motor power or
product suitability from numerical eligibility.

For a failed circular fan selection, check the diagnosed task scope and the
workflow-pinned `fan-selection.json`. When screening evidence is absent, resolve the
original execution failure before revising the catalogue. A completed screening with no
eligible candidate can enter declared catalogue recovery. Independent actions can
proceed. Reconsider the fan after a fresh replay produces its screening evidence. Verify
the saved chain using `bsa delivery verify-recovery` or MCP `bsa_verify_recovery`. See
`docs/workflow/RECOVERY_CONTROLLER.md`.

## Check a rectangular path and a finite catalogue

For a single level rectangular path with a supplied fixed-speed fan TOTAL-pressure
curve, use `bsa.rectangular_fan` or workflow `rectangular_fan_operating_point` with
explicit project/curve. Read `docs/air/RECTANGULAR_FAN.md`. Preserve bounded
interpolation/root/flow/velocity/domain checks and saved rerun. Static curves, inferred
density/speed correction, electrical power from air power are unsupported. A
`depends_on` field referencing `rectangular_network_binding` or
`rectangular_model_design` inherits exact saved duct-path geometry/study, rejects
replacement inputs and rechecks source/native correspondence before solving. Fan
equipment itself remains unbound. Free-flow operating results do not replace original
design airflow in HK rules. Native fan/product/control/full acceptance remains pending.

For the existing single-path fan consumer, `rectangular_fan_operating_point` may depend
on a passing bound `module_analysis` and an explicit total-pressure curve. Use
`examples/modular-fan-plan.json` and `docs/platform/MODULES.md`. The `network_input`
artifact must be declared. Do not guess provider paths or repeat network values. Replay
point/trace/targets and the operating-network rerun. Convergence cannot clear failed
capacity. Missing sign brackets must not extrapolate. Air power cannot populate motor
electrical input or HK fan-power evidence. Synthetic curves do not select actual
equipment. Mechanical/stable/installation/product review remains.

For finite fan-curve comparison use `rectangular_fan_selection` with an earlier native
rectangular producer and sourced catalogue, per `docs/air/RECTANGULAR_FAN.md`. Preserve
every candidate rejection, declared preference/lexical tie order, exact same
route/terminal/K and selected saved rerun. If no candidate qualifies, block downstream
review. To consume the chosen curve use `rectangular_fan_operating_point` with
`depends_on` referencing `rectangular_fan_selection` with no project/curve. Preserve
`selected_input` source/artifact/native checks and fresh candidate/ranking/operating
reconstruction. Do not trust status flags or rewritten hashes. This selects a curve
scenario, not authenticated vendor hardware, electrical power or full Hong Kong
acceptance.

## Check the mechanical limits of real candidates

For real fan intake, inspect `sources/products/tcf-bc-sw-122.json` and
`docs/workflow/PRODUCT_INTAKE.md`. It is research, not a numeric solver catalogue.
Require construction-class speed limits, source/uncertainty-checked numerical points,
installation/stable-region applicability and separate real motor electrical evidence
before product acceptance. Use `fan_mechanical_limits` with `depends_on` referencing
`rectangular_fan_selection` with record/pdf/basis for the reviewed source-specific
maximum-speed check. Require it as a downstream pass prerequisite. Unknown class stays
pending and overspeed fails. Independent pinned-PDF extraction rejects changed record
limits. To rank candidates by mechanical eligibility, supply the catalogue mechanical
record/pdf/classes for every candidate per `docs/air/RECTANGULAR_FAN.md`. Overspeed
excludes a candidate. An unknown class on a preferred candidate keeps selection pending.
A lower-ranked candidate of unknown class cannot displace a confirmed preferred choice.
Selected handoff reconstructs mechanical eligibility. Chart speed lines alone cannot
authorize a class. Preserve unresolved quantities rather than digitizing by eye into
exact points.
