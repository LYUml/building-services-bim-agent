"""Plan inputs accumulate as validators inspect earlier producers in plan order."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class ValidationContext:
    root: Path
    plan: dict
    inputs: set[Path]
    verify_workflow: Callable[[Path], dict] = field(kw_only=True)
    prior: dict[str, dict] = field(default_factory=dict)


Rule = Callable[[dict, ValidationContext], None]
