"""Run-wide evidence, including original task declarations when available."""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class Evidence:
    root: Path
    report: dict
    issues: list[str] = field(default_factory=list)
    original_plan: dict = field(default_factory=dict)
    declared: dict[str, dict] = field(default_factory=dict)
