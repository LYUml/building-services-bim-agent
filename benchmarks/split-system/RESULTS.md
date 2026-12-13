# Paired split retrofit results

**Release withheld.** Commit `9f0a16c0d8bc080ac8705866419575a03cbdf155` froze [this protocol](PROTOCOL.md), the brief, route planner, four architectural review components, two acoustic derivatives, scoring and native checks. The candidate was 0.1.0b7. Its source ZIP SHA-256 was `9bb7000982bd0eb379aa5b10575159996eece5eb7f72ae6429a704daa2c169fe`. No formal distribution was published.

The [Swiss Dwellings v3](https://zenodo.org/records/7788422) study used seven perimeter rooms in three previously unused buildings on separate sites. Both arms saw the exact same bytes of each architectural input, including the neutral facade options, and the same work order. The commercial-only pool had a single qualifying building. Mixed use here describes the building, with office rooms selected for retrofit. Weather, ventilation, gains, brackets and downstream drainage are comparison assumptions. Heights may be source defaults. No real installation, proprietary source building file or site traverse was provided.

Each of six ephemeral Codex CLI 0.177.1 sessions ran gpt-6.2-sol in a separate working directory. The BSA arm had the installed design command available, the stock arm had a matched Python environment without BSA. All three assisted sessions invoked the command and supplied their own choices, including refinement below the planner's 5 mm increment. Neither arm controlled the hosts. A common unmodified MCP operator issued each locked proposal. The judge saw no arm mapping. Visual inspection used a second random order and was locked before unmasking.

| Use / building / site | Rooms | Hard checks per arm | BSA / stock engineering points | BSA / stock seconds | Final BSA / stock |
| --- | ---: | ---: | ---: | ---: | --- |
| Commercial 18264 / 11707 | 2 | 25 / 25 | 82.508990 / 82.508841 | 184.89 / 234.36 | Pass / Pass |
| Mixed 17964 / 11433 | 2 | 25 / 25 | 92.110689 / 92.110692 | 208.75 / 269.31 | Pass / Pass |
| Housing 5320 / 3442 | 3 | 36 / 36 | 84.404327 / 84.411758 | 133.23 / 192.11 | Fail / Pass |

All primary decisions passed their 86 project checks per arm. The raw equal-weight means were 86.341335 and 86.343764. Two ties and one loss at two decimal places give zero strict BSA wins. The installer passed. BSA passed two of three overall issues. Faster design does not satisfy the quality gate.

## Discrepancy retained

The original post-reopen verifier halted on dwelling Z001 in slot B. The two estimators counted 1,516 and 1,517 points of 1,570 inside the loaded reach. One sample was within about 10^-15 m of the radius. Flow differed by less than 10^-12 L/s and trim by less than 10^-12 Pa. The delta of 0.00063694 exceeded the locked 0.0002 comparison tolerance. Before unmasking, the supplementary verifier was changed to retain this discrepancy as a failed check and continue through every remaining drawing and meter. Input, host and scoring code, results and tolerances stayed fixed. No resubmission. This numerical discontinuity cannot substantiate a difference in real airflow.

Both arms chose almost identical line sets, noise and operating points. Each delivered 70 editable mechanical objects, 28 air connections and 42 pipe connections. All six saved RVTs were reopened in Revit and all twelve native DWGs were reopened through AutoCAD. The survey, geometry, schedules, coordinates, pipe lengths, falls, IDs, rating tables, SQL meters and hashes were compared independently. All twelve plotted sheets and six ten-page reports were visually inspected. Each dedicated Revit job exited with code 0. Performance was recalculated using 18 EnergyPlus runs of 8,760 hours each. The three proposed annual facility totals were 7,251.014, 3,715.928 and 6,631.729 kWh for each arm. These values refer only to the scoped rooms. All seven primary comfort screens passed per arm. The generic model reported coil airflow per watt warnings. Results are conditional. Three lower-speed warnings per arm remain in the BCF records. Cooling sound reached 42.55, 39.73 and 46.42 dBA at the worst same-level window centres. Modelled fan output near 141.3 L/s under increased resistance is a forecast.

[Post-freeze diagnostics](sensitivity.json) cover 0 to 10 Pa filter allowance and all combinations of independent -20/0/+20 mm placement changes. They do not adjust the score. Each arm retained 9/9, 6/9 and 27/27 feasible offset combinations. In the mixed building the first indoor unit was placed at the inner bound of its allowed depth. Three changes violated that bound. The feasible score bands overlap in every building.

## Installation and reproduction

An isolated deployment with no Python, pip, Node, Git or BSA on initial PATH ran Setup.cmd once with fresh local and roaming folders. The installer sample reopened 8 rooms, 47 schedule members and two plots. The first split issue automatically restored the pinned 243,429,348 byte EnergyPlus archive. An additional installed-package regression ran 59 passing tests and skipped two. The label test detected an external module instead of the bundled source. A separate generic annual workflow required OpenStudio outside the split module. The missing dependency was reproduced before testing 3.11.0 in a separate folder. Both host tests then passed. The subsequent setup change is outside this frozen candidate.

See [machine-readable evidence](evidence.json) for the per-room metrics, visual notes, anonymous checks and output digests. `python benchmarks/split-system/verify_evidence.py` recomputes the decision. Add `--paired $dir` to check the six original submissions and native readbacks. `python benchmarks/split-system/sensitivity.py $dir $out` reproduces the separate diagnostics. Keep the private run tree outside the source repository.
