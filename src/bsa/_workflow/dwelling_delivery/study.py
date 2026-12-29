"""The input contract for drawing a dwelling from a survey or a verified annual run."""

from dataclasses import dataclass
from pathlib import Path

from bsa import workspace
from bsa.roomair.projection import storeys

FRAME = "residential-enu"


@dataclass(frozen=True)
class Study:
    survey: dict
    brief: dict
    choices: dict
    records: list
    levels: tuple
    source: dict
    summary: dict
    failures: list
    limitations: tuple
    documents: dict
    schedule_file: str


def project_file(path, label):
    p = Path(path).resolve()
    if not workspace.allowed(p) or not p.is_file():
        raise ValueError("Select a project " + label)
    return p


def project_levels(model, brief, plan):
    levels = tuple(storeys(model, brief, plan, frame=FRAME))
    if not levels or len({f.source_id for f in levels}) != len(levels):
        raise ValueError("Missing or ambiguous dwelling floor")
    return levels
