"""Closed, non-budgetable import boundary for the finite decision solver."""

from .boundary import Boundary

ROOTS = (
    "bsa.optimization.search",
    "bsa.optimization.policy",
    "bsa.optimization.regret",
    "bsa.optimization.tradeoffs",
    "bsa.design_inputs",
)
KERNEL = Boundary("solver", ROOTS)
SURFACE = KERNEL.surface
violations = KERNEL.violations
