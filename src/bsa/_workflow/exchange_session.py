"""One source read, one independent schedule and repeatable writes to selected targets."""

from dataclasses import dataclass
from pathlib import Path

from . import exchange_context, inlet_sections, workspace
from .exchange_files import artifact, record
from .model_adapters import ADAPTERS, Host, Observation, read_model
from .observed_air import review
from .readback import floor_review, to_document
from .readback.codec import load_json
from .readback.comparison import compare
from .readback.floor_context import FloorContext
from .readback.quality import inventory
from .source_refs import file_hash


@dataclass(frozen=True)
class Selection:
    adapter: str
    observation: Observation
    assessment: dict
    host: Host
    criteria: dict | None
    brief_hash: str | None
    floor: FloorContext | None

    def summary(self):
        assessment = self.assessment
        counts = assessment["inventory"]
        return dict(
            adapter=self.adapter,
            frame=self.observation.model.frame,
            brief_sha256=self.brief_hash,
            air=_status(assessment),
            air_checks=(assessment["air"] or {}).get("checks"),
            counts={
                k: counts[k]
                for k in ("elements", "ports", "spaces", "reciprocal_pairs", "glazing", "net_glass_m2")
                if k in counts
            },
            gaps={
                k: len(counts[k])
                for k in (
                    "open_ports",
                    "invalid_references",
                    "unresolved_references",
                    "duplicate_marks",
                    "missing_element_fields",
                    "missing_port_fields",
                )
            },
            limitations=self.observation.limitations,
            **exchange_context.describe(assessment),
            **inlet_sections.summary(assessment.get("inlet_sections")),
            design_accepted=False,
        )

    def save_source(self, root, verify):
        observation, assessment = self.observation, self.assessment
        files = {
            "observation.json": record(root, "observation.json", to_document(observation.model), verify),
            "quality.json": record(root, "quality.json", assessment, verify),
        }
        if self.floor:
            key = "floor-context.json"
            files[key] = record(root, key, self.floor.document(), verify)
        return files


def directory(root, verify):
    root = Path(root).resolve()
    if verify:
        if not workspace.allowed(root) or not root.is_dir():
            raise ValueError("Select a saved model exchange directory")
    elif not workspace.intake_output(root) or root.exists():
        raise ValueError("Select a fresh output directory under runs or the selected project")

    return root


def select(source, *, adapter, frame, brief, host, context=None):
    criteria, brief_hash = _criteria(brief)
    observation = read_model(adapter, source, frame=frame, host=host)
    floor, digest = exchange_context.resolve(observation, context)
    assessment = _assess(observation, criteria, floor)
    if digest:
        assessment["floor"]["input_sha256"] = digest

    return Selection(adapter, observation, assessment, host, criteria, brief_hash, floor)


def _source_warnings(observation, model):
    """Keep losses visible even when a downstream file cannot represent them."""
    from collections import Counter

    if observation.evidence.get("quantity_conflicts"):
        yield "Source quantities conflict with geometry. Review the original quality.json before analysis."
    counts = Counter(p.space_uid for p in model.glazing)
    for room in model.spaces:
        row = observation.native.get(room.uid, {})
        if row.get("skylights"):
            yield f"{room.uid} has skylights outside this geometry projection."
        if row.get("glazing", counts[room.uid]) != counts[room.uid]:
            yield f"{room.uid} has windows without matched net glass. Resolve them in the original model."


def select_rooms(source, rooms):
    """Keep the complete source checks separate from the requested geometry only."""
    from .readback.room_selection import project

    model, report = project(source.observation.model, rooms)
    report["limitations"].extend(_source_warnings(source.observation, model))
    observed = Observation(
        model,
        dict(source_adapter=source.adapter, room_uids=report["room_uids"]),
        limitations=(*source.observation.limitations, *report["limitations"]),
    )
    selected = Selection(
        source.adapter, observed, _assess(observed, None, None), source.host, None, None, None
    )
    return selected, report


def _criteria(path):
    if path is None:
        return None, None
    path = Path(path).resolve()
    if not workspace.allowed(path) or not path.is_file():
        raise ValueError("Select a permitted, separate air duty schedule")
    digest = file_hash(path)
    data = load_json(path)
    if not isinstance(data, dict) or file_hash(path) != digest:
        raise ValueError("Invalid or changed air duty schedule")
    return data, digest


def _assess(observation, brief, floor):
    result = dict(
        evidence=observation.evidence,
        native=observation.native,
        limitations=observation.limitations,
        inventory=inventory(observation.model),
        air=review(observation.model, brief) if brief is not None else None,
    )
    if floor:
        result["floor"] = floor_review.check(observation.model, floor)
    sections = inlet_sections.calculate(observation.model)
    if sections:
        result["inlet_sections"] = sections
    return result


def _status(assessment):
    return (assessment["air"] or {}).get("status", "not_requested")


def _decisions(assessment):
    if not assessment["air"]:
        return []
    return [
        (item["check"], item["components"], item["status"])
        for branch in assessment["air"]["branches"]
        for item in branch["findings"]
    ]


def convert(root, target, selection, verify, files, *, configured=None):
    source, assessment = selection.observation, selection.assessment
    brief, host = selection.criteria, selection.host
    adapter = configured or ADAPTERS[target]
    name = "model" + adapter.extension
    if not verify:
        adapter.write(source.model, root / name, host=host)
    path = artifact(root, name)
    files[name] = file_hash(path)
    reopened = read_model(target, path, frame=source.model.frame, host=host)
    if file_hash(path) != files[name]:
        raise ValueError("Converted file changed during inspection")
    evaluated = _assess(reopened, None if adapter.projection else brief, selection.floor)
    files["reopened.json"] = record(root, "reopened.json", to_document(reopened.model), verify)
    files["reopened-quality.json"] = record(root, "reopened-quality.json", evaluated, verify)
    changes = (
        adapter.projection(source.model, reopened)
        if adapter.projection
        else compare(source.model, reopened.model, precision=adapter.precision)
    )
    if brief is not None and not adapter.projection:
        changes["same_air_decisions"] = _decisions(assessment) == _decisions(evaluated)
        if not changes["same_air_decisions"]:
            changes["status"] = "changed"
    exchange_context.compare(assessment, evaluated, changes, spaces_only=bool(adapter.projection))
    if assessment.get("inlet_sections") and not adapter.projection:
        inlet_sections.compare(assessment["inlet_sections"], evaluated.get("inlet_sections"), changes)
    files["comparison.json"] = record(root, "comparison.json", changes, verify)
    return dict(
        file=name,
        status=changes["status"],
        differences=len(changes["differences"]),
        **({"omitted": changes["omitted"]} if changes.get("omitted", {}).get("glazing") else {}),
        air="not_applicable" if adapter.projection else _status(evaluated),
        air_checks=(evaluated["air"] or {}).get("checks"),
        limitations=reopened.limitations,
    )
