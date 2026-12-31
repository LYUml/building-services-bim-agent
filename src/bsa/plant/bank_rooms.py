"""Prepare one surveyed and scoped floor for shared-air design."""

from bsa.roomair import survey
from bsa.split_system import room_scope, survey_rooms
from .bank_branches import (
    PANELS as PANELS,
    conditions as conditions,
    exposed as exposed,
    groups as groups,
    layout as layout,
    partitions as partitions,
    rate as rate,
    terminal as terminal,
)


def intake(data, b):
    if "shared_air" not in b or "room_program" not in b or b.get("split"):
        raise ValueError("Specify a shared air brief and room programme")
    scope, report = room_scope.classify(data, b)
    if report["issues"]:
        raise ValueError("Unresolved room selection " + str(report["issues"][:3]))
    model = survey_rooms.architecture(data, b, scope)
    room_scope.record_envelope(model, report)
    levels = survey.prepare(model, b, scoped=True)
    if len(levels) != 1:
        raise ValueError("Select one occupied floor for shared air")
    model.update(zones=survey.flatten(levels), ifc_scope=report)
    survey_rooms.verify_glazing(data, model, cfg=b["ifc"])
    return model, levels[0]
