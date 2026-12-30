"""Reproduce a room-air candidate before issuing model or drawing records."""

from dataclasses import dataclass
from pathlib import Path

from bsa.candidate_evidence import require_same
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash

from bsa import workspace
from bsa.roomair import survey
from bsa.roomair.optimization import build, choices, metrics, replay

from .issue import LEGACY, SCHEMA
from .study import Study, project_file, project_levels


@dataclass(frozen=True)
class Inputs:
    schemas = (SCHEMA, LEGACY)
    report_schema = "bsa.dwelling-delivery/2"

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
            project_file(config, "room-air configuration"),
            project_file(model, "residential survey"),
            project_file(epw, "weather file"),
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
        levels = project_levels(model, brief, plans)
        require_same(before, self.snapshot(), "dwelling sources during replay")
        checks = result["details"]
        summary = dict(
            scope=checks["scope"],
            metrics=result["metrics"],
            units=engine.units,
            hours=checks["hours"],
            awake_room_hours=checks["awake_room_hours"],
            primary_pass=checks["primary_pass"],
            sensitivity_review=checks["sensitivity_review"],
            alternate_speed_review_l_s=checks["alternate_speed_review_l_s"],
            warnings=checks["warnings"],
        )
        notes = (
            "Annual design comparisons cover the served rooms and the specified weather only.",
            "Installed cooling is thermal capacity. Annual facility and HVAC electricity overlap.",
        )
        if "outdoor_air" in checks:
            summary["outdoor_air"] = checks["outdoor_air"]
            notes += ("Mechanical intake electricity is included. Separate supply distribution is outside these recirculating room plans.",)
        documents = {"performance.json": dict(schema="bsa.room-performance/1", zones=records)}
        return Study(
            model,
            brief,
            selected,
            records,
            levels,
            before,
            summary,
            result["failures"],
            notes,
            documents,
            "performance.json",
        )
