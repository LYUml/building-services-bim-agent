# Design and operation

Use `bsa_optimize_design` or `bsa optimize`. Read
`docs/optimization/STUDIES.md` and the selected example under
`examples/optimization`. Preserve the original baseline. Separate project
sources, fixed constraints, uncertain scenarios and design choices. Record
the decision maker's objective directions, weights and unit scales. If these
are illustrative, disclose that the selection is conditional.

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
