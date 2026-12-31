# Design and control search

`bsa.optimization.solve(policy, evaluator)` accepts a trusted, in-process
evaluator. The evaluator declares named lists of option IDs, a baseline
choice for every variable, metric units and an evaluation method. An optional
callback `evaluate(id, choices)` can store artifacts or independently replay them.
Input documents cannot name Python implementations.

Every run starts at the baseline. A candidate is feasible only if its evaluator
reports no failures and every source-linked constraint passes. Missing metrics,
non-finite numbers, unknown units and execution errors abort the study. A failed
simulation is not evidence that a design violates an engineering limit.

For each objective use its value for minimization or the negative value for
maximization. A feasible point dominates another when no signed value is larger
and at least one is smaller. Keep every nondominated design, including equal
points. Rank only this set by the sum of each signed value times its positive
weight divided by its positive reference scale in the declared unit. Break ties
by evaluation order. Record the decision basis explicitly. The selected point
is a preference, not an approval or a universal optimum.

* **Exact** visits the finite product once and refuses an inadequate budget.
* **Factored** visits the same finite product with the fixed-intake coupled
  evaluator. It shares identical annual requests across duct and lighting
  choices. Independent pressure, geometry and illuminance failures still
  apply to each decision. See [the replay contract](STUDIES.md#sharing-identical-annual-inputs).
* **Adaptive** expands one-step neighbours in the supplied option order. It
  favours fewer violations and rotates between the weighted preference and each
  individual objective. A rejected point remains eligible as a parent to reach
  a disconnected feasible region. Parent IDs expose the search path.
  Order categorical options deliberately. A truncated front describes evaluated
  alternatives only. Exhausting the grid gives the same front as enumeration.

The budget includes the baseline. A run without feasible points has no selected
design. The independent all-pairs regression in
[the search tests](../../tests/test_optimization_search.py) covers ties,
constraints, mixed objective senses, adaptive feedback and incomplete searches.

## Computing the front

The [shared Pareto collector](../../src/bsa/_optimization/optimization/tradeoffs.py)
receives signed coordinates and an opaque candidate. For a fixed sequence of
all but the last coordinate, a larger last coordinate is dominated. Retain
every tie at its minimum. Once the evaluation budget is spent, scan the
remaining groups in lexicographic order. Adaptive feedback still uses each
individual observation as it arrives.

With two goals, a new group survives exactly when its second coordinate
strictly improves the running minimum. With three, a Fenwick tree records
the smallest third coordinate for prefixes of the second coordinate. The
query includes equal second coordinates because an earlier group already
improves at least one of the first two coordinates. Both scans take at most
O(n log n) time and O(n) storage for n eligible rows.

With four or more goals, earlier points already have an equal or better
first coordinate. For every remaining goal the collector indexes the
positions of retained points at or below each observed threshold. It
intersects these sets in blocks of up to 512 points. A design is discarded
only if one earlier point meets every threshold. Separate winners in
different coordinates cannot eliminate a design. Small groups of new
points are checked directly before indexing. The block size bounds
storage per point. Comparisons can still take quadratic time when most
designs trade off against one another.

The building workflow groups by annual energy first, then orders surviving
designs by reference cost, energy and service IDs. The general solver orders
survivors by policy score and candidate ID. Price scenarios, capital and
regret still use all eligible combinations, including those outside the
cost and energy front. [Independent tests](../../tests/test_optimization_pareto.py)
cover every subset of three binary objectives, shuffled observations, tied
coordinates and adjacent floating-point values.

## Sensitivity at a fixed set of observations

Before reselecting, the reader checks the artifact inventory and the ledger
digest. The [decision replay](../../src/bsa/_optimization/optimization/search.py)
regenerates the schedule and validates each observation once. It checks the
metric keys, numbers, units, evaluator findings and ordered constraint suffix
before feeding the independently computed feasibility and score back into the
traversal. It compares the parent, score, choices and other row fields in place,
then checks the rebuilt front and summary. This avoids constructing another
complete ledger. [Negative tests](../../tests/test_optimization_replay.py)
include missing trials, altered units, false flags and signed zero.

This replay treats measurements and the original evaluator findings as inputs.
Use the native verification command to recalculate the engineering evidence.

The [decision workflow](STUDIES.md#decide-which-goal-takes-precedence)
can fix discrete choices, impose additional metric bounds and rank by strict
priority order. The latter minimizes the tuple of signed objective values
in the specified order. Only the first differing component decides a pair.
The original study always retains its declared weighted objective.

Changing positive weights alone preserves the front. Changing a limit or
the objective list can change it. Rebuild the front from all admissible
observations under the new decision. Never infer a missing observation or
discard the original exclusions.

For the optional [per-room condition](STUDIES.md#protect-each-room-against-a-reference-design),
let `H(z,s,x)` be awake hours minus comfortable hours for room `z`, speed
case `s` and design `x`. For each room and requested speed require
`H(z,s,x) ≤ H(z,s,reference)`. Missing observations remain in the deficit.
A difference of one hour counts at full precision. This intersection can
exclude a design that meets an aggregate bound by offsetting a loss in one
room against improvements in others.

When only two signed objectives vary on that front, write their weighted
sum, up to positive scaling and a constant, as `r x + y`. Here `r` is the
ratio of weight per reference unit for x to that for y. Increasing x strictly
decreases y on the distinct front. The switch between adjacent supported
points is `(y1 - y2) / (x2 - x1)`. A monotone lower hull removes intermediate
points with increasing successive switch rates. Keep equal rates so a
collinear point remains visible at its single tie. Compute comparisons using
the reported decimal values as rational numbers. Present rates as decimal
strings, rounded to 16 significant digits. A null upper bound means unbounded.
Zero is excluded and shared boundaries are ties before evaluation-order
tie breaking. Rounding and engineering uncertainty limit interpretation
near a boundary. If fewer or more than two objectives vary, no intervals are
reported. The [tests](../../tests/test_optimization_tradeoffs.py) compare the
hull with all pairwise bounds on 60 randomized cases.

## Regret under uncertain priorities

For objective `i`, let `f_i(x)` be the signed quantity of a feasible design
and let `c_i` equal the declared weight divided by the reference scale.
A decision maker who knows the future priorities `p` could minimize
`sum_i p_i c_i f_i(x)`. Assume nonnegative priorities that sum to one.
Regret compares a choice made now with the best choice for those priorities.

```text
R(x) = max_p max_y sum_i p_i c_i (f_i(x) - f_i(y))
     = max_i c_i (f_i(x) - min_y f_i(y))
```

The two maxima commute. For each competitor the inner linear expression
is largest at a vertex of the priority simplex. Each individual optimum
is attained on the finite nondominated front. A dominated design can tie
an efficient design on its worst gap but can never improve it. Report
only efficient minimizers and use evaluation order to break their ties.
The [implementation](../../src/bsa/_optimization/optimization/regret.py)
compares rational values of the recorded decimals before formatting scores.
It evaluates the gaps directly, without first ranking by absolute weighted
levels. Repeated readings share a bounded cache local to one objective and
one decision. Equal displayed scores can hide distinct rational losses.
The list of optimal IDs includes only exact ties. For integer-valued
floats of magnitude at least 2^53, objective comparisons use the decimal
number written in the ledger. This keeps comparisons with integer readings
consistent with the gap calculation. Observed metrics remain unchanged.
The gap is dimensionless. It depends on the scales and the admitted set.
This calculation models priority uncertainty only. Physical uncertainty
needs a separate performance model or additional checks.

## Air speed scenarios

Let `d(z,s)` count awake hours outside the comfort band or unavailable
for room `z` at one of the two recorded relative air speeds `s`. The
room-air evaluator uses the same annual temperature histories at both
speeds. The following two scenarios hold each chosen speed for the year.

* One common speed gives a worst total of `max_s sum_z d(z,s)`.
* Independent choices by room give `sum_z max_s d(z,s)`. Every assignment
  is bounded by this sum, and choosing a worse speed in every room attains
  it. This covers all 128 assignments for seven rooms with two speeds.

The second value is at least the first. Neither models hourly switching,
probabilities, altered airflows or changes to fan power. The
[calculation](../../src/bsa/_optimization/optimization/comfort_scenarios.py)
uses integer counts after reconciling room identifiers, periods, air
speeds and annual fractions. The original study keeps its recorded
objectives. A [new decision](STUDIES.md#choose-a-comfort-objective-when-the-air-speed-is-uncertain)
can use the derived counts as objectives or upper limits.

### Variable speed in each awake hour

An optional [hourly check](STUDIES.md#test-independently-varying-speeds)
aligns the two comfort states for the same room and time. Let `A` and `B`
be the sets of failed or unavailable awake hours at the primary and
sensitivity speeds. Replacing the primary speed in up to `b` hours gives
an exact worst deficit of

```text
|A| + min(b, |B minus A|)
```

Each substitution adds at most one deficit. Only hours in which the
primary test passes and the alternate test fails can add a deficit.
Choosing those hours first and then stopping attains the bound. With
independent choices in each room, the worst total is the sum of the room
bounds. With unrestricted switching, each bound equals the size of the
union. The minimum room fraction follows from the largest deficit under
the common awake calendar.

Let `N` be the awake hours per room and `L` the largest integer deficit
that still meets the study's comfort fraction. A room that passes for
every assignment allows all `N` substitutions. Otherwise its allowance is
`L - |A|`. A negative allowance identifies a primary shortfall. The smallest
room allowance is the largest common budget each room can withstand
independently. An allowance is a worst-case bound. A particular schedule
can exceed it and still meet the target.

The [history reader](../../src/bsa/_optimization/optimization/comfort_history.py)
checks the native SQL digest, hourly column identities, units and calendar,
then calls the existing room comfort function with both stated speeds.
It reconciles inside, unavailable and total hours with the annual report.
The [calculation](../../src/bsa/_optimization/optimization/hourly_speed.py)
also checks the deficits against each room schedule. This test holds
temperatures, humidity and electricity fixed. It gives no probability,
airflow response, fan control law or guaranteed field performance.

## Shared setpoints across several decisions

For each priority rule, solve the constrained problem first. Suppose
the same set of rooms has compatible control modes and option IDs across
those decisions. For each room, list its selected setpoint in every
decision, in the same order. Within a shared group the resulting lists
must be identical. If two lists differ at any position, one common
command cannot reproduce both settings in that decision. Conversely,
one command per distinct list suffices to reproduce every chosen setting.
This proves the minimum number of command groups for the specified
selections when the only new restriction is equality.

If the original winners remain feasible and the ranking is fixed, no
remaining alternative can outrank them. For rules that recompute an
ideal point or regret after applying a constraint, rerank explicitly.
If optimal designs tie, retaining the chosen IDs can require more groups
than retaining their objective values. A sampled search can likewise
miss a better candidate. The argument does not determine a minimum
sensor count, an installation cost or a physical actuator layout.

The [seven-room example](../../benchmarks/optimization/README.md#how-many-common-setpoints-retain-all-three-choices)
uses a complete catalogue and three unique winners. The browser tests
each partition of five rooms, counting the partitions that preserve
each of the selected designs. Independent replay enforces equality
on the original candidates and recalculates feasibility and ranking.

## Diagnosing an empty intersection

After all required checks, each added bound and each option lock describes
a subset of the remaining candidate IDs. If their intersection is empty,
visit the bounds in input order, the locks in variable-name order and the
shared settings in the order of their groups.
Discard a condition whenever the remaining intersection is still empty.
Otherwise at least one row satisfies all the other remaining conditions.
That row continues to satisfy them as more conditions are discarded. At
the end, removing any single retained condition makes the reduced set
feasible. A different order can expose a different conflict. The number
of retained conditions need not be the smallest possible.

The [implementation](../../src/bsa/_optimization/optimization/conflicts.py)
represents the sets as bit masks, using a running prefix and saved suffix
intersections. A second pass obtains witnesses for each omission from the
reduced set and separately from the full request. The [tests](../../tests/test_optimization_conflicts.py)
check counts, membership and gaps by direct enumeration over 100 generated
decisions, including interacting limits and locks.

## Averaging over design change orders

A change to one variable can alter the benefit of the next change. For
example, new lighting changes internal heat gains and the electricity
needed by the thermal system. To explain the difference in one recorded
metric, hold identical inputs fixed and average each changed variable's
increment over every order. This is the
[Shapley value](https://doi.org/10.1515/9781400881970-018) applied to
the selected value minus the reference value. The
[permutation definition](https://wwwold.iit.cnr.it/staff/bruno.codenotti/lecture6p.pdf#page=1)
gives a direct calculation using only the saved observations.

For `n` changes let `v(S)` be the recorded metric with just the changes
in set `S` applied. For variable `i` and each set `S` excluding it, its
increment is `v(S ∪ {i}) − v(S)`. Exactly `|S|! (n−|S|−1)!` of the
`n!` orders put exactly those changes before `i`. Weight the increment by
`1 / (n × binomial(n−1, |S|))`. Each complete order telescopes to the
endpoint difference, so the averages reproduce that difference up to
roundoff. The smallest and largest increments describe order dependence.
They do not quantify weather, measurement or model uncertainty.

The [implementation](../../src/bsa/_optimization/optimization/effects.py)
scans the recorded choices, even if the theoretical product is large.
In `candidate_ids_by_mask` bit zero corresponds to the first entry in
`variables`. A set bit takes the selected option. Other bits retain the
reference. Only a fully observed, admissible set receives an allocation.
Results depend on how changes are grouped into variables. The calculation
explains a model comparison between specified endpoints. It cannot establish
measured savings or an installation sequence. [Tests](../../tests/test_optimization_effects.py)
independently enumerate every order for one to six interacting changes.
