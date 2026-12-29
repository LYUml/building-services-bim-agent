"""Reconstruct the installation and check the saved run against a clean execution."""

from bsa import annual_series, candidate_evidence
from bsa.candidate_evidence import require_same
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash

from .. import annual

NATIVE = (
    "climate.epw",
    "in.idf",
    "expanded.idf",
    "model.idf",
    "eplusout.sql",
    "eplusout.err",
    "eplusout.end",
    "engine.log",
    "completion.json",
)
DOCUMENTS = ("source.json", "plan.json", "annual.json", "zones.csv", "result.json")
ARTIFACTS = candidate_evidence.Inventory(
    "bsa.roomair-evidence/1", (*DOCUMENTS, *("base/" + n for n in NATIVE))
)


def check(root, job, rooms, plan, brief):
    require_same(plan, load_json(root / "plan.json"), "room-air design")
    expected = load_json(job / "annual.json")
    received = load_json(root / "annual.json")
    if set(received) != set(expected):
        raise ValueError("Unexpected room-air scenarios")
    annual.replay_base(root, rooms, plan["rooms"], brief, received)
    for name in ("zones.csv", "base/in.idf", "base/model.idf", "base/expanded.idf", "base/climate.epw"):
        if file_hash(root / name) != file_hash(job / name):
            raise ValueError("Independent room-air run differs for " + name)
    if annual_series.read(root / "base/eplusout.sql") != annual_series.read(job / "base/eplusout.sql"):
        raise ValueError("Saved room-air meter or time series differs from independent run")
    # SQL and native logs contain engine run timestamps. Completion and original
    # SQL hashes are checked separately against both sets of files.
    for folder in (root, job):
        proof = load_json(folder / "base/completion.json")
        if (
            not proof["completion_verified"]
            or proof["engine_sha256"] != load_json(job / "source.json")["inputs"]["engine"]
        ):
            raise ValueError("Unverified room-air engine")
    for trial in (expected, received):
        trial["base"].pop("sql_sha256")
    require_same(expected, received, "room-air annual checks")
    require_same(load_json(job / "result.json"), load_json(root / "result.json"), "room-air result")
