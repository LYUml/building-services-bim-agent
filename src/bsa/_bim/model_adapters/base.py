"""Trusted reader/writer interface. Adapter choice is never loaded from a document."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from ..readback import Model


@dataclass(frozen=True, slots=True)
class Host:
    blender: Path | None = None


@dataclass(frozen=True, slots=True)
class Observation:
    model: Model
    evidence: dict
    native: dict = field(default_factory=dict)
    limitations: tuple[str, ...] = ()


class Reader(Protocol):
    def __call__(self, source: Path, *, frame: str, host: Host) -> Observation: ...


class Writer(Protocol):
    def __call__(self, model: Model, target: Path, *, host: Host) -> None: ...


@dataclass(frozen=True, slots=True)
class Adapter:
    read: Reader
    extension: str | None
    write: Writer | None = None
    precision: dict[str, float] = field(default_factory=dict)
