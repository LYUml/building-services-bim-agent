"""Run-wide evidence, including original task declarations when available."""

from dataclasses import dataclass, field
from pathlib import Path
from collections.abc import Callable


@dataclass(slots=True)
class Evidence:
    root: Path
    report: dict
    issues: list[str] = field(default_factory=list)
    original_plan: dict = field(default_factory=dict)
    declared: dict[str, dict] = field(default_factory=dict)
    validate_plan: Callable | None = None
