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

## Sensitivity at a fixed set of observations

The [decision workflow](STUDIES.md#decide-which-goal-takes-precedence)
can fix discrete choices, impose additional metric bounds and rank by strict
priority order. The latter minimizes the tuple of signed objective values
in the specified order. Only the first differing component decides a pair.
The original study always retains its declared weighted objective.

Changing positive weights alone preserves the front. Changing a limit or
the objective list can change it. Rebuild the front from all admissible
observations under the new decision. Never infer a missing observation or
discard the original exclusions.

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
