# Optimize building performance

Choose a performance model, define a common baseline and declare priorities
before evaluating designs. Start with the [finite search contract](SEARCH.md).
This is an engineering study. Its feasible set covers only the checks shown.

For unconnected rooms and obstacles, start with the
[route, topology and life cycle study](DISTRIBUTION.md). It uses the same
optimization and verification commands and generates complete candidate
networks before costing them.

## Run and replay

Use the HVAC environment with the pinned [Windows dependencies](../../locks/hvac-mcp-windows-py312.txt).
In a moved checkout, select a physical [work directory](../workflow/STORAGE.md).
Keep inputs and outputs in the host-selected project. The following examples
use repository sources and new directories under `runs`.

```powershell
$air = @('examples/optimization/air.json', '--model', 'examples/model-readback/model.json')
bsa optimize @air --out runs/air-study
bsa optimize @air --verify runs/air-study
bsa optimize examples/optimization/robust.json --model examples/model-readback/model.json --out runs/robust
```

For annual runs install [OpenStudio and EnergyPlus](../energy/ANNUAL_ENERGY.md)
and select the matching 25.2.0 executable. The optical variant also needs
[Radiance](../lighting/LIGHTING.md). For example, on the repository Windows host:

```powershell
$engine = (Get-Item tools/energyplus-25.2/*/energyplus.exe).FullName
$weather = (Get-Item examples/annual-energy/*.epw.gz).FullName
$annual = @('--annual','examples/optimization/annual-config.json','--epw',$weather,'--energyplus',$engine)
bsa optimize examples/optimization/annual.json @annual --out runs/annual-study
$joint = @('examples/optimization/coupled.json','--model','examples/optimization/supply.json')
bsa optimize @joint @annual --out runs/joint
$light = @('--optics','examples/optimization/optics.json','--ies','examples/lighting/synthetic-1000cd.ies','--radiance-bin','tools/radiance-6/bin')
bsa optimize @joint @annual @light --out runs/integrated
bsa optimize @joint @annual @light --verify runs/integrated
```

Replay takes the same input files and replaces `--out` with `--verify`.
MCP clients use `bsa_optimize_design(problem, out, ...)` or
`bsa_verify_optimization(problem, run_dir, ...)`. Paths are relative to the
selected project. The optional model, annual, epw, optics and ies fields
correspond to CLI inputs. Only the host can configure executables.
Restart an existing server after updating the installation.

### Evaluating independent trials in parallel

Run `bsa optimize @joint @annual @light --workers 3 --out runs/parallel`
to evaluate up to three designs at a time. The same flag works on
`--verify`. Both MCP operations accept the optional integer `workers`.
The default is one. Exact and factored studies allow one to eight worker processes.
Adaptive studies use one because the next move depends on the previous
result. A problem document cannot increase concurrency.

Parallel evaluation preserves baseline-first ordering, candidate IDs,
tie breaks and the saved decision. Each worker writes only its assigned
trial folders. Shared lighting layouts are calculated once by the parent
before starting workers. Verification can use a different worker count.
Retain sufficient space for the native files from every trial and memory
for each active engine. Python callers using multiple workers must guard
their entry point with `if __name__ == "__main__":` for spawned processes.

### Sharing identical annual inputs

[Independent sizing](../../examples/optimization/branches.json) offers four
diameters on each of five existing duct segments. With three lighting layouts
and two settings for each thermostat, this gives 12,288 decisions. The supply
tree, delivered flows, pressure control rule and building remain fixed.

```powershell
$branches = @('examples/optimization/branches.json','--model','examples/optimization/supply.json')
bsa optimize @branches @annual @light --workers 4 --out runs/branches
bsa optimize @branches @annual @light --workers 4 --verify runs/branches
```

The `factored` method requires the coupled evaluator. It saves an IFC and
pressure calculation per distinct air design under `air/`, a Radiance study
per specified layout under `lighting/` when applicable, and one run per
distinct thermal request under `annual/`. Follow each trial's two references
in `factorization.json` and the lighting choice in `search.json`. The annual
file may name another IFC with the same thermal inputs. Resolve the actual
ducts from the trial's **air** reference.

Each IFC is reopened and bound to the thermal rooms. Deduplication compares
canonical bytes of the resolved project, geometry, temperature band, engine
and weather hashes. Only the referenced IFC file identity is stripped from
the tagged geometry provenance. Room IDs, measured geometry, lighting loads,
schedules, fan pressure and efficiency must agree exactly. There is no
pressure rounding. The fixed intake delivers the same room flows regardless
of duct size. Duct heat exchange and leakage are outside this model.

The baseline and selected design also have independent, direct runs using
their own IFCs. Verification rebuilds the entire assignment, checks the native
jobs, combines all findings, and compares the direct runs. The trial count
includes combinations rejected by any check. `recalculated_count` counts
logical decisions. The `factorization` summary gives the separate model counts.
Budgets allow up to 50,000 combinations, 10,000 air designs and 10,000
different annual requests. Ordinary exact and adaptive runs allow 10,000 trials.

## Inspect a result

* Open `report.html` locally. Select a point or table row, change axes and
  filter by feasibility. The displayed change is candidate minus baseline.
  A negative value benefits a minimization goal and harms a maximization goal.
* `search.json` contains every decision, adaptive parent, raw metric, unit,
  failure, Pareto ID and ranking policy. An infeasible baseline is still shown.
  A change against a failed baseline is not evidence of a compliant saving.
* `C00001` is always the baseline. The selected ID points to its own artifacts.
  Open the matching IFC, pressure ledger, native annual files or room plan.
  A report is not an approval, procurement recommendation or drawing issue.
* Each new run rechecks the baseline and the selected point, once if identical.
  Verification recomputes **every** evaluated candidate, the search path, front
  and report. It checks the entire file inventory against `manifest.json`.
  Use the same software revision, solver builds, input files and numerical
  environment. Hashes detect changes and do not authenticate provenance.
* CLI search exits 2 if nothing is feasible. A replay can verify that outcome.
  A solver, input or evidence error stops the study. Keep any partial directory
  for diagnosis. A complete run needs the final manifest.

## Change the decision without repeating a simulation

Keep the original engineering evaluation when exploring new priorities.

```powershell
bsa reselect runs/integrated examples/optimization/decision.json
```

MCP exposes the read-only operation as
`bsa_reselect_design(run_dir, preferences)`. Omitting the file uses the
current policy. A [decision file](../../examples/optimization/decision.json)
specifies a source, one or more objectives and a list of additional constraints.
Use metric names and units from the ledger. Optionally bind the decision to one
run with `ledger_sha256`, the SHA-256 of the original `search.json`.

When comparing several decisions, check the same inventory once.

```powershell
bsa reselect runs/ternary --also examples/optimization/dwelling-regret.json examples/optimization/dwelling-pressure.json
```

The first result uses the original policy or the optional positional decision
file. Each extra file produces its own result in `comparisons`, in argument
order. The first result determines the CLI exit code. Inspect `selected_id`
in every result. A valid decision with no eligible choice can appear alongside
successful ones. All decisions share the inventory, requested mounting checks
and optional benchmark budget. Each decision starts with its own priorities
and additional conditions. MCP accepts `also` as a list of relative paths
on `bsa_reselect_design`. Evidence is reused only within this request. A
changed file or a mismatched ledger prevents returning the comparison.

Use the optional `fixed_choices` mapping to keep a design decision unchanged
and optimize the remaining choices. For example, add
`"fixed_choices": {"duct.oa1": "D200", "duct.west": "D140"}` to a decision
for the independent sizing example. Keys and option IDs must exactly match
`variables` in the ledger. This filter also affects the feedback in budget
comparisons, with every visit still counting toward the budget. The response
gives the number of remaining trials per variable option (`eligible_by_option`)
and the number of originally admissible trials rejected by each extra condition
(`additional_exclusion_counts`). One trial can fail several checks. A zero
count in an incomplete search does not rule out untested combinations.

To keep several available options per variable, use `allowed_choices`.
For example, a project may have access to only two of four diameters.

```json
{"allowed_choices": {"duct.oa1": ["D160", "D200"]}}
```

Each list must be nonempty and contain distinct declared option IDs.
Unlisted variables retain the full range. Fixed settings, allowed lists
and equalities must hold together. If the requirements conflict, the
decision reports the conflict. The original exclusions still apply.
See the [controller example](../../examples/optimization/dwelling-available.json).
For existing observations, it retains only commands that lie on a
hypothetical 0.5°C grid. It cannot infer how a nearby command would
perform. For example, 22.8°C is excluded, and a new 22.5°C setting
requires a separate run.

For a factored study, the `selection_evidence` paths locate the actual IFC,
pressure ledger, lighting summary when applicable, annual metrics and hourly
series relative to the study. Results obtained through a shared annual job
carry `shared: true`. The original drawing package still represents its
original selection. Check the new choice against its own evidence.

This command checks the artifact inventory and reconstructs the original
search order, exclusions, scores and front from the recorded values. It then
reconsiders **every originally feasible trial**, including those dominated
under the old objectives. All original failures stand. An empty intersection
returns no selection and CLI status 2. The result records the original and
revised policies, coverage, eligible count, new front IDs, selection and
changes from the baseline. Neither the report nor any candidate is rewritten.
Use `--verify` to check solver evidence. A recorded decision alone does not
recreate the engineering calculations. A new objective can also give a
different adaptive search path if evaluated from scratch.

Read `attainment` to see whether one feasible design achieves the best
value in every objective at once. The best value in each coordinate must
occur somewhere on a finite Pareto front. Each objective reports one such
witness, its value and the nonnegative gap from the selection in the original
unit. A minimized objective uses selected minus best. A maximized objective
uses best minus selected. The joint list retains ties. `trade_off` means
the individual optima cannot all be attained together in the indicated
scope. For a partial search, that scope is only the observed alternatives.
The comparisons use unrounded results, even near solver precision.

The example minimizes electricity with additional limits of 1 K·h on occupied
degree-hours and 500 lx minimum at the sampled points. Six trials remained
and C00002 used the least electricity. This epsilon-constraint approach
can select points that a positive weighted sum misses on a nonconvex front.
The two limits are illustrative and apply only to this study.

### Compare common and independent setpoints

Use `equal_choices` to make a set of variables take the same option ID
while leaving the common setting open to optimization. For example, the
[common cooling decision](../../examples/optimization/dwelling-uniform-cooling.json)
adds this field to compare both groups at a shared cooling temperature.

```json
{"equal_choices": [["cooling.remaining", "cooling.warm_limit"]]}
```

```powershell
bsa reselect runs/seasonal-zones examples/optimization/dwelling-uniform-cooling.json --compare-to C00896 --indoor-height-model inputs/building.json
```

The example binds the electricity ceiling to the recorded C00896 value on
this grid. Recalculate the reference for any other study. Option IDs must
have the same meaning in the variables you choose to link. Equality compares
IDs directly, regardless of their position in the options list. It does
not infer equivalence from a dimension, label or unit. Linked variables
may still take different values from other groups.

For an existing system, combine `equal_choices` with `fixed_choices`
to hold one of the shared options. When combined with `allowed_choices`,
each connected group can use only IDs available to every member. The `choice_filter` record counts
the possible assignments after both restrictions, the number evaluated
and the remaining number after original checks, requested mounting screens
and room protection. The decision's `feasible_count` includes additional
metric limits too. Groups can overlap. The size calculation intersects
the allowed IDs across each connected group and multiplies the resulting
counts. A contradictory lock can give an empty set. None of these
restrictions modifies the original search history.

See the [matched control comparison](../../benchmarks/optimization/README.md#value-of-separate-controls)
for a comparison with the same temperature options in all four cases.

### Explain a change in performance

To compare the selected design with a recorded ID from the same study,
use `--compare-to` or the MCP argument `compare_to`. This option also
applies to every decision supplied through `--also`. It leaves the
ranking, original baseline and hard checks intact.

```powershell
bsa reselect runs/branches --compare-to C00001 --also examples/optimization/energy-first.json
bsa reselect runs/seasonal --compare-to C00256 --indoor-height-model inputs/building.json
```

For every changed variable, take either the reference setting or the
selected setting. For six changes this gives 64 combinations. If all
are present and pass the study checks, any required mounting screens
and enabled room protections, `effects` gives the average contribution
of each change over all orders. It also gives the smallest and largest
change across those orders. If some combinations are missing or fail
a check, the response reports the coverage and withholds the allocation.
No intermediate result is interpolated.

The `eligible_count` inside `effects` counts combinations that meet the
additional limits and locks too. Others can help explain the difference
but remain outside the choice set. For paired equipment use the ID of
the combined study. The returned `origins` locate the contributing
observations in their source studies. See the
[method](SEARCH.md#averaging-over-design-change-orders) and
[worked example](../../benchmarks/optimization/README.md#which-changes-reduced-electricity).

### Understand a decision with no feasible design

```powershell
bsa reselect runs/branches examples/optimization/energy-conflict.json
```

An empty selection returns `infeasibility`. The command above intentionally
exits with status 2. Original exclusions, requested equipment checks and
individual room protections stay in force. If no designs survive these
checks, the diagnostic reports `original_checks` or `required_screens` and
leaves the conflict list empty.

Otherwise it identifies one irreducible set of extra limits or fixed
choices. Each member has two checks.

* `other_conflict_conditions` keeps the other members of that set. The
  count is always positive. The recorded design shows that those members
  can be met together.
* `all_other_conditions` keeps every other requirement in the decision.
  If it is null, changing just that one condition cannot restore feasibility.

For numerical bounds each check reports the nearest attainable value,
the gap in the stated unit and a candidate attaining it. For a fixed
choice it shows a possible alternative. The checks never apply a change
or return a violating design as a selection. Several independent conflicts
may exist. In a budget-limited search these conclusions concern only the
observed trials. See the [three-way example](../../benchmarks/optimization/README.md#conflicting-requirements)
and the [method](SEARCH.md#diagnosing-an-empty-intersection).

### Decide which goal takes precedence

For a strict order, add `priority_order` listing every objective once.
For example, the [energy-first decision](../../examples/optimization/energy-first.json)
minimizes annual electricity first. Only designs with **equal unrounded
electricity** compete on straight duct surface area. It keeps the two
illustrative limits above. Use a metric limit instead if a small loss on
the first objective would be acceptable.

```powershell
bsa reselect runs/branches examples/optimization/energy-first.json --benchmark-budget 48
```

This is a lexicographic comparison over the new feasible front. Each
objective retains its declared unit and min/max direction. The positive
weight and scale fields remain part of the common input schema but have no
effect on this ordering. Exact ties after the last priority use the original
trial order. The result has no scalar score, gap or exchange rate. A budget
test uses the same priority order for feedback and reports the first differing
priority and raw changes. Final rankings may still depend on the chosen goals,
assumptions and numerically small differences in simulated quantities.

### Decide when priorities may change

Use `"criterion": "minimax_regret"` in a decision file if the eventual
relative importance of the objectives is uncertain. For example, after
running the [individual room studies](../../benchmarks/optimization/README.md),
run the following comparison.

```powershell
bsa reselect runs/ternary examples/optimization/dwelling-regret.json --benchmark-budget 36
```

For each eligible design, measure the gap to each individual best value,
multiply by its stated weight and divide by its scale. Pick the efficient
design with the smallest maximum gap. This [minimax rule](SEARCH.md#regret-under-uncertain-priorities)
covers every nonnegative mixture of the scaled priorities. It still depends
on the chosen scales. Use the weight and scale fields to specify meaningful
units of loss. Leave out `priority_order` when using `criterion`.

`regret.scaled_gaps` gives the dimensionless losses of the selection.
`worst_objectives` identifies the limiting axes and `efficient_optimal_ids`
lists all tied efficient choices. See `attainment` for differences in physical
units. The search budget comparison visits designs using the ordinary weighted
and individual objective queues. It selects within that sample using only
sample optima. The score gap then measures the difference between the two
choices against the **full** catalogue optima. A zero score within a tiny
sample need not remain zero when other options are considered.

### How sensitive is the selection?

Run `bsa reselect runs/air-study` to see the original priorities. When exactly
two objectives vary across the current front, `exchange_rates` gives the
intervals where each supported point can minimize the weighted sum. The rate
is the amount of the second quantity one would trade for a unit improvement
in the first. For example, 500 kWh per 100 fewer awake room-hours implies
5 kWh per room-hour. This expresses a preference, not an energy conversion.

The [algorithm](SEARCH.md) keeps coincident options and identifies ties at
switching rates. Review `unsupported_ids` too. They are nondominated, yet
no strictly positive weights make them first on this front. For those
alternatives, consider a budget on one objective and minimize the other.
The [residential example](../../benchmarks/optimization/README.md) demonstrates
both choices and includes a Chinese offline viewer.

### How many simulations did the search need?

Use an exhausted catalogue to test a smaller search budget retrospectively.

```powershell
bsa reselect runs/integrated --benchmark-budget 24
bsa reselect runs/integrated examples/optimization/decision.json --benchmark-budget 24
```

The MCP equivalent is `bsa_reselect_design` with `benchmark_budget=24`.
The main result still uses every observation. The optional `benchmark`
object follows the adaptive search from the same baseline. Each query
reveals just the requested row. Original exclusions and any new limits
guide the search. The full front supplies the reference after the run.
The benchmark rejects incomplete catalogues and runs no physical solver.

The budget includes the baseline. Trial IDs refer to the source catalogue
even when visited in another order. `first_optimal_trial` counts from one
and includes any tied optimum on the reference front. `score_gap` is the
sampled minimum minus the reference weighted score. It uses the units of
the scaled score. An empty feasible sample has
no gap. Check `recovered_pareto_ids` separately. The lowest score can be
found long before all useful trade-offs have been observed.

For context, `uniform_optimum_probability` gives the probability of
including a reference optimum when taking the baseline and drawing the
remaining trials uniformly without replacement. If the baseline is a
winner the probability is one. Otherwise, with catalogue size N, budget
B and K tied optimum designs, the probability is
`1 - C(N - 1 - K, B - 1) / C(N - 1, B - 1)`. With no feasible reference
it is undefined. A retrospective comparison gives no stopping guarantee
for a new project.

## Which quantities change?

### Air distribution and pressure control

[Air input](../../examples/optimization/air.json) and
[stress cases](../../examples/optimization/robust.json) use a separate duty
schedule and a [model exchange](../bim/MODEL_EXCHANGE.md) or a readable
IFC. Use a single level, one directed round-duct supply tree, one straight
segment between nodes and complete reciprocal ports. Group IDs may control
one or many ducts. Each baseline diameter must agree with the observed bore.
A trial resizes duct and adjacent ports, leaving centre lines, duties and
connectivity fixed. BSA writes and reopens the IFC, compares it to the intended
exchange, checks each straight sweep and reconciles intermediate flows.
Equipment and fitting bodies, fabrication, insulation, wall openings and
clearances require separate design.

The existing circular network solver evaluates prescribed flows. Straight
duct area is the sum of πDL. Supply total pressure covers the critical path,
local losses referenced to segment velocity, terminal residual and the
specified reserve. Pressure margin is the source ceiling minus the command.
Fixed control holds the design command in each bin. Reset recalculates it
at the stated flow fraction. Electrical power in W is flow in m³/s times
total pressure in Pa divided by total efficiency. Bin kWh use only declared
hours. No fan curve or flow redistribution is inferred.

Optional `stress` cases keep the same installed sizes and policy. Each declares
a multiplier on aggregate local K, total efficiency and available fan pressure.
A fixed command cannot adapt to the scenario. Reset can respond up to the
scenario ceiling. Network and control checks must pass in every case. Use
`worst_fan_bin_kwh`, `worst_fan_design_w` and `worst_pressure_margin_pa` for
bounds over nominal and stressed conditions. Nominal metrics retain their
original meaning. This is finite-scenario robustness, without probabilities.

### Annual and coupled performance

[Annual input](../../examples/optimization/annual.json) varies the electrical
lighting density and heating and cooling setpoints of a [finite PTAC model](../energy/ANNUAL_EVALUATOR.md).
The three-room example uses the supplied Chicago TMY3 weather and an independent
occupied temperature band. Occupied degree-hours are summed across zones.
Keep them distinct from thermostat unmet hours, comfort survey data and PMV.
Treat small differences near solver precision with caution. Heating and
cooling thermal kWh are never added to the facility electricity meter.

[Coupled input](../../examples/optimization/coupled.json) adds supply sizes.
Every outdoor terminal must lie in its assigned box room and the zone totals
must match the scheduled intake design flow. Room numbers match thermal IDs.
BSA reopens the candidate IFC, binds its complete space solids to EnergyPlus,
and passes the pressure ledger's design command and efficiency into the intake
fan model. These replace template fan inputs even for the joint baseline.
The fan uses the annual schedule at fixed rise. Its energy is already metered.
PTAC recirculation remains separate. A standalone air bin model, reset policy
or additional stress set cannot silently replace this annual operating model.

With [optics](../../examples/optimization/optics.json), the declared layouts
**replace** both template lighting options and their reference density.
The baseline changes. Compare against the baseline in the same study.
Each local array occupies the centres of equal grid cells. Fixture count
times IES input watts divided by floor area must produce the same W/m² in
every room for each option. Radiance uses the actual angular distribution,
not watts, for direct and reflected illuminance. Every room must pass the
mean, minimum, uniformity and numerical stability screens. Layouts are
independent of HVAC choices here, so each optical result is calculated once
per layout and replayed separately. Inspect the per-room scenes, sensor CSVs,
raw engine outputs and checks below `lighting/L*/R*/`.

The test IES is synthetic. Closed diffuse rooms have no daylight or obstacles.
Optical grids do not certify glare, code compliance or maintained lighting in
a real installation. The IFC projects rooms and the air network. Luminaire
positions are in optical scenes and the thermal equipment is in OSM and IDF.

### Surveyed dwelling

Use [the residential evaluator](../energy/ROOMAIR_OPTIMIZATION.md) for an
eligible normalized survey, with its own catalogue, loads and comfort
criteria. Supply the original project inputs in a separate workspace. The
raw survey and EPW are not part of the repository.

```powershell
$rooms = @('examples/optimization/roomair.json','--annual','examples/optimization/roomair-config.json')
$local = @('--model',"$env:BSA_PROJECT_ROOT/building.json",'--epw',"$env:BSA_PROJECT_ROOT/Zurich.epw")
bsa optimize @rooms @local --energyplus $engine --out "$env:BSA_PROJECT_ROOT/trials"
bsa optimize @rooms @local --energyplus $engine --verify "$env:BSA_PROJECT_ROOT/trials"
```

The example evaluates a global thermostat pair and equipment rank for each
trial. A lower temperature can save electricity and still fail the per-room
comfort criterion. The separate air-speed sensitivity remains visible even
when it is outside the primary constraints. The served-room electricity and
awake room-hours do not represent unserved spaces or measured utility bills.

### Check mounting height before using a performance preference

For the fixed-axis FDXM layout add the original normalized survey to a
read-only decision. The same option is available through MCP as
`bsa_reselect_design(run_dir, indoor_height_model="building.json")`.

```powershell
bsa reselect "$env:BSA_PROJECT_ROOT/trials" --indoor-height-model "$env:BSA_PROJECT_ROOT/building.json"
```

This checks the input hash, room IDs, heights and selected products, then
rebuilds the air axis for every saved plan. The additional condition is
applied to the ranking and any budget benchmark. Prior failures remain.
The `indoor_height` record lists products, margins and the manufacturer
source per study. Its remaining count precedes any extra user bounds.
A negative margin excludes the trial. A nonnegative upper bound still
requires review of the actual casing datum, structure, access and services.
An unknown product or variable mounting geometry stops this fixed-axis check.

On the seven-room Swiss Dwellings example, the model assumes a 2,600 mm
room height, which can come from defaults. The air axis is 2,380 mm above
the room floor. Even the upper bound for the casing underside is only
min(2,380, 2,600 − 200) = 2,380 mm. The [Daikin FDXM guide, page 21](https://www.daikin.eu/content/dam/document-library/Installer-reference-guide/ac/split/fdxm-f3/FDXM-F3.FDXM-F9_Installer%20reference%20guide_4PEN550955-1D_English.pdf#page=21)
gives a 2,500 mm minimum. The shortfall is at least 120 mm in all seven
rooms. Every tested FDXM on these axes is excluded. There is no verified
overhead space. A thermostat change cannot make this installation fit.
Keep the original performance comparison separate and use the
[model and drawing checks](../energy/ROOMAIR_DELIVERY.md) for the chosen
candidate. Do not issue the current layout for installation.

### Compare equipment and controls together

Two complete room-air runs can share a decision when the survey, weather,
engine, control grid, loads, thermal assumptions, limits and objective policy
match. The [worked example](../../benchmarks/optimization/README.md#matched-equipment)
compares a common equipment family across all seven rooms. It does not
enumerate mixed-family installations. Supply both study directories and the
original survey. The equivalent MCP parameters are `alternative_roomair` and
`indoor_height_model` on `bsa_reselect_design`.

```powershell
$pair = @('--alternative-roomair', 'runs/low-static', '--indoor-height-model', 'runs/swiss-inputs/building.json')
bsa reselect runs/binary @pair
bsa reselect runs/binary examples/optimization/dwelling-pressure.json @pair
```

The decision checks both inventories and reconstructs each search. It adds
`system` as a variable, retains all prior failures and checks every layout
against its own installation evidence. Use `"fixed_choices": {"system": "AC026"}`
or `"FDXM"` to test a particular family. The combined digest binds the two
ordered ledgers and their mounting checks. Combined IDs belong only to this
decision. Use `equipment_comparison.selection.study` and `.candidate_id`
to find the actual source folder for model generation. The response also
maps the original choice, each front point and each objective bound.

For AC026, the screen checks the modelled unit height, both clear duct runs,
access and pressure against the [equipment assumptions](../energy/ROOMAIR_DELIVERY.md).
The optional 5 Pa allowance applies to the spare pressure at the assumed
design point. Failing it does not determine the maximum available fan
pressure. Use these results for layout and control decisions only. The
generic heat-pump curves cannot establish a brand efficiency advantage.
The survey lacks confirmed ceiling, access, refrigerant and commissioning
data. A passing candidate still requires field review.

### Protect each room against a reference design

An upper limit on total discomfort can still let one bedroom get worse.
In a room-air decision, use the optional
[`room_comfort` condition](../../examples/optimization/dwelling-protect.json)
to impose separate upper limits by room and air speed. For instance, with
the two complete studies above, minimize electricity subject to each room
retaining at least its comfortable hours under uniform heating at 23°C.

```powershell
bsa reselect runs/binary examples/optimization/dwelling-protect.json @pair
```

Set `room_comfort.reference` to the full choice mapping of one evaluated
design that passes the original constraints and any requested mounting
checks. Include `system` only for paired studies. Set `checks` to
`["primary"]`, `["sensitivity"]` or `["primary", "sensitivity"]`. These
scenarios use the relative air speeds in the study, 0.1 and 0.2 m/s in
this example. They are independent comfort calculations for each room.

For every requested room and speed the new design must have no more hours
outside the comfort limits or unavailable than the reference. Room
assignments, periods and performance totals are checked against the plan,
zone schedule and annual results. The reference remains fixed under new
weights, option locks and other additional limits. Those further conditions
can exclude the reference and even leave no selection.

The result's `room_comfort` record includes the original counts and the
selected changes at **both** speeds, even if only one speed is protected.
The comparison counts apply after original failures and mounting screens,
before further decision conditions. See `feasible_count` for the final
intersection. The reference may be known in advance for a budget test.
The test assumes its performance is already available.

### Vary both heating and cooling

The [seasonal examples](../../benchmarks/optimization/README.md#heating-and-cooling-together)
keep the building, AC026 system, weather and hard comfort requirements
fixed. In the most detailed example, each of seven rooms can choose its
heating temperature. Two separate groups can each choose a cooling
temperature. The group assignments are explicit. Changing any thermostat
requires a fresh annual calculation with that combination. The two group
partitions may differ. See the
[room-air evaluator](../energy/ROOMAIR_OPTIMIZATION.md) for the underlying
load and setpoint checks.

The viewer offers two useful decisions on a completed study. One minimizes
electricity with per-room protection. The other caps annual electricity at
the exact simulated use for uniform heating at 23°C and cooling at 24.5°C,
then minimizes primary outside or unavailable room-hours, breaking ties by
electricity. The cap applies to that study alone. This preset allows changes
in the distribution of comfort within the original room limits. Check both
air-speed columns and each room's change before using the selection.

### Choose a comfort objective when the air speed is uncertain

In the viewer, select how to count outside or unavailable room-hours
before applying the electricity cap. In the CLI or MCP, use any of the
following metrics as an objective or an additional limit. The unit is
`h`, summed over served rooms.

| Metric | What it counts |
| --- | --- |
| `awake_discomfort_h` | Primary speed in every room |
| `sensitivity_discomfort_h` | Second speed in every room |
| `worst_common_speed_discomfort_h` | Larger of the two building totals |
| `worst_independent_speed_discomfort_h` | Larger count in each room, summed across rooms |

```powershell
bsa reselect runs/seasonal examples/optimization/dwelling-speed.json --indoor-height-model inputs/building.json
```

The [example](../../examples/optimization/dwelling-speed.json) prioritizes
the last measure and breaks ties by annual electricity. It has no energy
cap. To reproduce a capped decision, export it from the viewer. That file
includes the simulated reference consumption and the original study digest.
The two speeds are fixed for the year. Each draws on the same temperature
histories. Each room's original minimum comfort requirement still applies.
Use `room_comfort` as well if no room may lose comfortable hours against a
specific design. The [calculation](SEARCH.md#air-speed-scenarios) distinguishes
uncertain room conditions from uncertainty about priorities.

### Balance the two speeds or protect every room

Under the same electricity ceiling, there are three different questions.

* To minimize the worse **total**, minimize `worst_common_speed_discomfort_h`.
* To minimize the larger **gap** from each speed's own best outcome, use
  `criterion: minimax_regret` with `awake_discomfort_h` and
  `sensitivity_discomfort_h`, each with unit scale and unit weight. Both
  benchmarks are recalculated after exclusions and extra limits. The gaps
  are in room-hours.
* To assign relative importance to the outcomes, omit the criterion and
  choose positive weights on those two metrics. The weights describe
  priorities. Both totals still represent a full year.

In the 3,200-choice example, use
[`dwelling-speed-regret.json`](../../examples/optimization/dwelling-speed-regret.json)
for the second question. The viewer links `#seasonal-zones/speed-regret`
and `#seasonal-zones/mix` load the second and third. The weight control
uses integer shares from 1 to 99 percent. The displayed intervals also
cover shares between slider positions. The displayed endpoints are rounded.

A total may hide a loss in one room. To find the minimum energy needed
to preserve the improvement with **no primary loss in any room**, keep
the uniform design as the room reference, set the improved total as an
upper limit and release the annual electricity cap. The
[second example](../../examples/optimization/dwelling-protect-totals.json)
also caps the higher-speed total. Individual higher-speed outcomes may
still get worse. Set `room_comfort.checks` to `["primary", "sensitivity"]` to protect both speeds.

```powershell
bsa reselect runs/seasonal-zones examples/optimization/dwelling-speed-regret.json --indoor-height-model inputs/building.json --compare-to C00896 --also examples/optimization/dwelling-protect-totals.json
```

These two files use observed limits from one survey, weather file and
equipment study. Replace the limits and reference for other studies. The
[worked comparison](../../benchmarks/optimization/README.md#balancing-the-two-speed-outcomes)
shows the selections, their losses and the effect of reimposing the cap.

### Test independently varying speeds

The optional [hourly analysis](SEARCH.md#variable-speed-in-each-awake-hour)
reopens the EnergyPlus SQL for the same room-air study. It pairs the two
comfort decisions hour by hour and asks what could happen if either of
the stated speeds could occur in any room at any awake hour. The original
study, power and airflow are unchanged. Select any of these metrics in a
decision file to request the calculation.

| Metric | Unit | Typical use |
| --- | --- | --- |
| `worst_hourly_speed_discomfort_h` | h | Minimize the largest possible total across all room-hours |
| `min_hourly_speed_comfort_fraction` | 1 | Maximize the lowest room fraction or impose a minimum such as 0.8 |
| `hourly_speed_allowance_h` | h | Maximize or bound the number of hours per room that may change to the alternate speed while protecting the original target |

For example, run four questions in a single read of the 3,200 trials.

```powershell
$study = "$env:BSA_PROJECT_ROOT/seasonal-zones"
$examples = 'examples/optimization'
bsa reselect $study "$examples/dwelling-hourly-maximin.json" --also "$examples/dwelling-hourly-allowance.json" "$examples/dwelling-hourly-protection.json" "$examples/dwelling-hourly-comfort.json"
```

The first decision prioritizes the weakest room without an electricity
cap. The other three use the C00896 annual electricity cap. The second maximizes
the common allowance, then prioritizes primary comfort and electricity.
The last two require 80% comfort in every room under unrestricted switching.
The third minimizes annual electricity. The fourth prioritizes the primary
comfort total and then electricity. Either can return an empty set. The
[controller studies](../../benchmarks/optimization/README.md#controller-resolution-and-hourly-speed)
show how to test this requirement again with a different set of commands.
The [duration example](../../examples/optimization/dwelling-hourly-cost.json)
prices a 285-hour guarantee in each room under that cap. An alternative
[decision](../../examples/optimization/dwelling-hourly-gains.json) asks
for the lowest electricity at which every room passes the hourly test
and both fixed-speed totals decrease by at least one room-hour relative
to the uniform reference. It has no electricity cap. Adjust these values
to your project's reference. Any required target or energy ceiling must
be declared explicitly.
The [primary-only improvement](../../examples/optimization/dwelling-hourly-improve.json)
keeps the hourly floor but only requires the primary total to improve
before minimizing electricity. To test how much independent control
each of these priorities requires, use the [fixed grouping comparison](../../benchmarks/optimization/README.md#how-many-common-setpoints-retain-all-three-choices).
Choose a partition in the viewer to bind physically compatible setpoints
with `equal_choices`. Export and replay the decision against its original
study. Rooms still have separate sensors and control loops.

The original static speed metrics remain available in these decisions.
Each `hourly_speed` record shows the selected and baseline hours, including
the number of failures shared by both speed cases. The CLI and the MCP
worker share computed profiles **within** the same request. Rechecking a
large study can take minutes. Use the same supported engine outputs as
the original study. This calculation uses no additional building simulation.

See the [recorded example results and independent checks](../../benchmarks/optimization/README.md).
