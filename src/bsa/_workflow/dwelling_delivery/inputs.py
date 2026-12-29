"""Reproduce a room-air candidate before issuing model or drawing records."""

from dataclasses import dataclass
from pathlib import Path

from bsa.candidate_evidence import require_same
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash

from bsa import workspace
from bsa.roomair import survey
from bsa.roomair.optimization import build, choices, metrics, replay
from bsa.roomair.projection import storeys

FRAME = "residential-enu"


@dataclass(frozen=True)
class Study:
    survey: dict
    brief: dict
    choices: dict
    result: dict
    records: list
    levels: tuple
    source: dict


def _select(path, label):
    p = Path(path).resolve()
    if not workspace.allowed(p) or not p.is_file():
        raise ValueError("Select a project " + label)
    return p


@dataclass(frozen=True)
class Inputs:
    root: Path
    config: Path
    model: Path
    epw: Path
    energyplus: Path

    @classmethod
    def select(cls, candidate, out, *, config, model, epw, energyplus):
        root = Path(candidate).resolve()
        if (
            not workspace.allowed(root)
            or not root.is_dir()
            or root.is_relative_to(out)
            or out.is_relative_to(root)
        ):
            raise ValueError("Use separate project folders for the original candidate and delivery")
        if not energyplus or not Path(energyplus).is_absolute():
            raise ValueError("Provide the trusted host EnergyPlus executable by absolute path")
        result = cls(
            root,
            _select(config, "room-air configuration"),
            _select(model, "residential survey"),
            _select(epw, "weather file"),
            Path(energyplus).resolve(),
        )
        if any(p.is_relative_to(out) for p in (result.model, result.config, result.epw, result.energyplus)):
            raise ValueError("Select original inputs outside the delivery folder")
        return result

    def snapshot(self):
        return dict(
            evidence=replay.ARTIFACTS.verify(self.root),
            config=file_hash(self.config),
            model=file_hash(self.model),
            epw=file_hash(self.epw),
            energyplus=file_hash(self.energyplus),
        )

    def reproduce(self):
        before = self.snapshot()
        options = load_json(self.config)
        engine = build(options, model=self.model, epw=self.epw, energyplus=self.energyplus)
        request = load_json(self.root / "source.json")
        selected = request.get("choices")
        result = engine.verify(selected, self.root)
        brief, _ = choices.resolve(options, selected)
        model = load_json(self.model)
        plans = load_json(self.root / "plan.json")
        rooms = survey.flatten(survey.prepare(model, brief))
        recovered, records = metrics.score(
            rooms, plans, load_json(self.root / "annual.json"), options["warning_policy"]
        )
        require_same(result, recovered, "annual result and printed room data")
        levels = tuple(storeys(model, brief, plans, frame=FRAME))
        if not levels or len({f.source_id for f in levels}) != len(levels):
            raise ValueError("Missing or ambiguous dwelling floor")
        require_same(before, self.snapshot(), "dwelling sources during replay")
        return Study(model, brief, selected, result, records, levels, before)
