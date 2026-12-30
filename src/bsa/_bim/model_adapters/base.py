"""Trusted reader/writer interface. Adapter choice is never loaded from a document."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from ..readback import Model
from ..readback.floor_context import FloorContext


@dataclass(frozen=True, slots=True)
class Host:
    blender: Path | None = None


@dataclass(frozen=True, slots=True)
class Observation:
    model: Model
    evidence: dict
    native: dict = field(default_factory=dict)
    limitations: tuple[str, ...] = ()
    floor: FloorContext | None = None


class Reader(Protocol):
    def __call__(self, source: Path, *, frame: str, host: Host) -> Observation: ...


class Writer(Protocol):
    def __call__(self, model: Model, target: Path, *, host: Host) -> None: ...


class Workplane(Protocol):
    """Native analysis surface IO without changing the ordinary model projection."""

    def write(self, model: Model, grid: dict, target: Path, *, host: Host) -> None: ...
    def reopen(self, model: Model, grid: dict, source: Path, *, host: Host) -> dict: ...


class Projection(Protocol):
    """Compare a partial format against its supported subset and declare omissions."""

    def __call__(self, source: Model, reopened: Observation) -> dict: ...


@dataclass(frozen=True, slots=True)
class TargetOptions:
    """Optional measured projection with a separately validated property set."""

    schema: str
    prepare: Callable[[Model, dict], tuple[Writer, Projection]]
    net_glazing: bool = False
    extension: str | None = None


@dataclass(frozen=True, slots=True)
class Adapter:
    read: Reader
    extension: str | None
    write: Writer | None = None
    precision: dict[str, float] = field(default_factory=dict)
    projection: Projection | None = None
    net_glazing: bool = field(default=False, kw_only=True)
    extra_inputs: tuple[str, ...] = ()
    description: str = field(kw_only=True)
    modules: tuple[str, ...] = ()
    host_check: Callable[[Host], Path] | None = None
    options: TargetOptions | None = field(default=None, kw_only=True)
    workplane: Workplane | None = field(default=None, kw_only=True)
    xml_root: str | None = None
    companions: Callable[[Model], Iterable[str]] | None = None

    @property
    def inputs(self):
        return (self.extension, *self.extra_inputs) if self.extension else ()
