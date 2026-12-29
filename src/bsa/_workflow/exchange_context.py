"""Choose either captured or caller-selected architecture and retain its source binding."""

from pathlib import Path

from . import workspace
from .readback import floor_review
from .readback.codec import load_json
from .readback.floor_context import FloorContext
from .source_refs import file_hash


def resolve(observation, context):
    if context is None:
        return observation.floor, None
    if observation.floor is not None:
        raise ValueError(
            "A captured floor context cannot be overridden. Select the verified source directly."
        )
    path = Path(context).resolve()
    if not workspace.allowed(path) or not path.is_file():
        raise ValueError("Select a floor context in the project")
    digest = file_hash(path)
    floor = FloorContext.read(load_json(path))
    if file_hash(path) != digest:
        raise ValueError("Changed floor context during inspection")
    return floor, digest


def describe(assessment):
    if "floor" not in assessment:
        return {}
    checks = assessment["floor"]
    fields = {name: checks[name] for name in ("rooms", "openings", "soffits", "alignment")}
    return dict(floor=dict(file="floor-context.json", **fields))


def compare(assessment, evaluated, changes, *, spaces_only):
    if "floor" not in assessment:
        return
    result = evaluated["floor"]
    changes["floor_reference"] = dict(
        matched_rooms=result["rooms"], max_room_offset_m=result["max_room_offset_m"], embedded_in_target=False
    )
    if not spaces_only:
        same = floor_review.decisions(assessment["floor"]) == floor_review.decisions(result)
        changes["floor_reference"]["same_terminal_alignment"] = same
        if not same:
            changes["status"] = "changed"
