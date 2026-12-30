"""Open only the six coordinated source files. Keep the input directory read-only."""

from dataclasses import dataclass
from pathlib import Path

from bsa.air_coordination.model import Level
from bsa.air_coordination.review import rebuild
from bsa.model_adapters import Host, ifc
from bsa.readback.codec import load_json
from bsa.readback.comparison import compare
from bsa.source_refs import file_hash

from bsa import exchange_files, readback, workspace

FILES = ("combined.ifc", "combined.json", "duties.json", "clearance.csv", "sleeves.csv")
REPORT = "coordination.json"


@dataclass(frozen=True, slots=True)
class Source:
    root: Path
    level: Level
    hashes: dict
    report: dict
    solids: dict | None


def inventory(root):
    if (
        not workspace.allowed(root)
        or not root.is_dir()
        or {p.name for p in root.iterdir()} != {*FILES, REPORT}
    ):
        raise ValueError("Select the six-file coordination issue in the project")
    return {k: file_hash(exchange_files.artifact(root, k)) for k in (*FILES, REPORT)}


def reopen(root, *, solids):
    if type(solids) is not bool:
        raise ValueError("Expected a boolean solids option")
    hashes = inventory(root)
    original = load_json(root / REPORT)
    if not isinstance(original, dict) or original.get("files") != {k: hashes[k] for k in FILES}:
        raise ValueError("Original coordination files do not match their hashes")
    expected = readback.read(root / "combined.json")
    path = root / "combined.ifc"
    observed = ifc.read(path, frame=expected.frame, host=Host())
    comparison = compare(expected, observed.model, precision=ifc.PRECISION)
    if (
        comparison["status"] != "preserved"
        or comparison != original.get("comparison")
        or original.get("ifc") != observed.evidence
        or original.get("model_sha256") is None
    ):
        raise ValueError("Coordination IFC differs from the measured exchange")
    duties = load_json(root / "duties.json")
    tables = {name: (root / name).read_bytes() for name in FILES if name.endswith(".csv")}
    try:
        level = rebuild(observed.model, original, duties, tables)
    except (KeyError, AttributeError, IndexError, TypeError, StopIteration) as exc:
        raise ValueError("Incomplete coordination evidence") from exc
    native = None
    if solids:
        from bsa.model_adapters.ifc import air_solids

        native = air_solids.measure(path, level)
    if inventory(root) != hashes:
        raise ValueError("Coordination source changed during readback")
    return Source(root, level, hashes, original, native)
