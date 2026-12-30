# Design and operation

Use `bsa_optimize_design` or `bsa optimize`. Read
`docs/optimization/STUDIES.md` and the selected example under
`examples/optimization`. Preserve the original baseline. Separate project
sources, fixed constraints, uncertain scenarios and design choices. Record
the decision maker's objective directions, weights and unit scales. If these
are illustrative, disclose that the selection is conditional.

For annual supply, lighting, water and power together use
`bsa_optimize_building` and `bsa_verify_building_optimization` or
`bsa optimize-building`. Follow `docs/optimization/BUILDING.md`. Inspect
the room and circuit load boundary, service levels, hourly peak, control
side access, water pressure, tariffs and installation budget. Keep all
eligible options for coordination. Report the weight, any ties and the
limits of a finite catalogue certificate. Recheck linked annual evidence
separately when the integrated command uses a saved air study.

For a building without an existing network, read
`docs/optimization/DISTRIBUTION.md`. Choose the distribution evaluator,
declare room duties, admissible levels, connection reserves, obstacles,
opening policy, equipment limitations and the cost horizon. Inspect the
original and the equipment-filtered grid where applicable. Distinguish a
complete sweep of generated designs from coverage of all paths. Reopen
the issued IFC and check measured run lengths, pressures, cash flows and
retained interferences.

Check the source tree, space mapping and duty schedule first. Bind terminal
flows to the actual ventilation schedule. In a coupled case pass fan pressure
to the annual engine once. For electric lighting service checks provide optical
layouts and the matching IES. A lower lighting density alone does not prove
maintained illuminance. Keep comfort, energy and feasibility separate.

Inspect `search.json`, failed trials and the Pareto candidates in `report.html`.
Use `bsa_verify_optimization` or `bsa optimize --verify` with the same files
for independent full replay. State whether the entire finite catalogue was
searched. Never call a truncated front a global optimum. Preserve warnings and
unmet targets. If no feasible solution exists, identify the binding failures
without quietly relaxing them. Review the selected native artifacts before
any delivery. A projected IFC does not certify installation.

For new priorities on the same observations use `bsa_reselect_design` or
`bsa reselect` with a separate decision file. Retain the original hard checks.
Report any additional limits, the original and new selections and the coverage.
This command does not run the engineering solvers. A new physical scenario,
changed input or relaxation of original requirements needs a separate study.

Inspect `attainment` for a simultaneous optimum and the gap to each
individual best in its own unit. Use `priority_order` if one objective
must take precedence and `fixed_choices` to retain specific option IDs.
For factored studies distinguish logical trials from native jobs. Follow
`selection_evidence` to the correct ducts, lighting and annual artifacts
after re-selection. A previous drawing may describe a different decision.

For fixed-axis FDXM dwelling studies, apply the installation bound using
`bsa reselect RUN --indoor-height-model SURVEY` or the MCP
`indoor_height_model` field. Distinguish thermal performance from available
mounting space. Check the chosen room circuit against the saved native model
with `bsa readback dwelling`. Retain every hold, including those shown in
the optional `--book` schedules and sections.
