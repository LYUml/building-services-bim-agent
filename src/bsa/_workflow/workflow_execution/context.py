"""Typed per-run information shared by task handlers."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from ..source_refs import file_hash as digest
from ..workflow_sources import local_path

if TYPE_CHECKING:
    from ..module_runtime import VerifiedResult


class Outcome(NamedTuple):
    """Execution status and the limited scope that was checked."""

    status: str
    scope: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Host:
    """Trusted options supplied by the caller, separate from the source plan."""

    energyplus: Path | None = None
    autocad: Path | None = None
    radiance_bin: Path | None = None
    ifcmcp_python: Path | None = None
    three_phase_python: Path | None = None
    graphviz: Path | None = None
    pdf2plot_python: Path | None = None
    honeybee_python: Path | None = None
    fds_release: Path | None = None
    module_providers: dict[str, str] = field(default_factory=dict)
    module_runtime: dict = field(default_factory=dict)
    disabled_module_providers: tuple[str, ...] | list[str] = ()


Hashes = dict[str, str]


def file_hashes(folder: Path) -> Hashes:
    return {str(f): digest(f) for f in folder.rglob("*") if f.is_file()}


def changed(hashes: Hashes) -> bool:
    return any(not Path(f).is_file() or digest(Path(f)) != sha for f, sha in hashes.items())


@dataclass(slots=True)
class ProducerPins:
    """Single-file and per-folder digests keyed by upstream task ID."""

    drainage_connection: Hashes = field(default_factory=dict)
    allocation: Hashes = field(default_factory=dict)
    duct_schedule: Hashes = field(default_factory=dict)
    duct_sheet: Hashes = field(default_factory=dict)
    three_phase: dict[str, Hashes] = field(default_factory=dict)
    three_phase_rule: dict[str, Hashes] = field(default_factory=dict)
    rectangular: dict[str, Hashes] = field(default_factory=dict)
    concept: dict[str, Hashes] = field(default_factory=dict)
    authoring: dict[Path, "VerifiedResult"] = field(default_factory=dict)


@dataclass(slots=True)
class VerifiedOutputs:
    """Output paths that must be rechecked between tasks and before reporting."""

    module: list[Path] = field(default_factory=list)
    thermal: list[Path] = field(default_factory=list)
    spatial_rule: list[Path] = field(default_factory=list)
    module_fan: list[Path] = field(default_factory=list)
    water_rule: list[Path] = field(default_factory=list)


@dataclass(frozen=True, slots=True, kw_only=True)
class Execution:
    source: Path
    plan: dict
    out: Path
    host: Host
    inputs: Hashes
    runtime_inputs: Hashes
    module_selection: dict
    requirements_inventory: dict | None = None
    reuse_record: dict | None = None
    knowledge_ownership: dict | None = None
    tasks: dict[str, dict] = field(default_factory=dict)
    evidence: dict[str, list[str]] = field(default_factory=dict)
    pins: ProducerPins = field(default_factory=ProducerPins)
    outputs: VerifiedOutputs = field(default_factory=VerifiedOutputs)

    @property
    def root(self) -> Path:
        return self.source.parent

    def local(self, relative: str) -> Path:
        return local_path(self.root, relative)

    def producer(self, task_id: str) -> dict:
        return next(t for t in self.plan["tasks"] if t["id"] == task_id)
