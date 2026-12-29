"""Independent design-duty input for the common room model and drawing workflow."""

from dataclasses import dataclass
from pathlib import Path

from bsa.candidate_evidence import require_same
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash

from bsa.roomair.optimization import sizing

from . import floors, issue
from .study import Study, project_file, project_levels


@dataclass(frozen=True)
class Layout:
    schemas = ("bsa.dwelling-layout-evidence/1",)
    report_schema = "bsa.dwelling-layout/1"

    model: Path
    config: Path
    settings: Path | None

    @classmethod
    def select(cls, model, out, *, config, settings_file):
        source = cls(
            project_file(model, "residential survey"),
            project_file(config, "room-air configuration"),
            project_file(settings_file, "room control selection") if settings_file is not None else None,
        )
        if any(p.is_relative_to(out) for p in source.paths.values()):
            raise ValueError("Select original inputs outside the delivery folder")
        return source

    @property
    def paths(self):
        result = dict(model=self.model, config=self.config)
        if self.settings is not None:
            result["settings"] = self.settings
        return result

    def snapshot(self):
        return {key: file_hash(path) for key, path in self.paths.items()}

    def reproduce(self):
        before = self.snapshot()
        model = load_json(self.model)
        config = load_json(self.config)
        selected = None
        if self.settings is not None:
            selected = load_json(self.settings)
            if not isinstance(selected, dict):
                raise ValueError("Expected a complete object of control selections")
        brief, selected, plan, records, summary, failures = sizing.prepare(model, config, selected)
        levels = project_levels(model, brief, plan)
        notes = (
            "Design loads and thermal capacities cover the selected rooms without diversity.",
            "No annual simulation, weather validation, electricity or occupied-hour comfort assessment.",
        )
        documents = {
            "design.json": plan,
            "loads.json": dict(schema="bsa.room-sizing/1", zones=records, annual_simulated=False),
        }
        require_same(before, self.snapshot(), "layout inputs during design")
        return Study(
            model, brief, selected, records, levels, before, summary, failures, notes, documents, "loads.json"
        )


def run(model, out, *, config, targets, settings=None, draw_from=None, blender=None, date=None, book=False):
    options = floors.Options.select(targets, draw_from=draw_from, blender=blender, date=date)
    return issue.process(
        model,
        out,
        options,
        producer=Layout,
        config=config,
        settings_file=settings,
        include_book=book,
        verify=False,
    )


def verify(
    model, run_dir, *, config, targets, settings=None, draw_from=None, blender=None, date=None, book=False
):
    options = floors.Options.select(targets, draw_from=draw_from, blender=blender, date=date)
    return issue.process(
        model,
        run_dir,
        options,
        producer=Layout,
        config=config,
        settings_file=settings,
        include_book=book,
        verify=True,
    )
