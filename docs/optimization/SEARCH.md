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
