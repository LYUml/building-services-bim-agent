"""Bind Blender survey coordinates to measured shells without installing packages in Blender."""

from dataclasses import replace

from ...readback import Glazing, Model, Space, from_document, to_document
from ...readback.footprints import require_separate
from ...readback.model import point
from ...readback.room_shell import measure_shell


def _rooms(rows, frame, native):
    spaces = []
    outlines = []
    for row in rows:
        uid = row["uid"]
        shell = measure_shell([[point(p) for p in face] for face in row["faces"]])
        if shell.height is None:
            raise ValueError("A Blender survey room needs a uniform height: " + uid)
        outlines.append(shell.footprint)
        spaces.append(
            Space(
                uid=uid,
                name=uid,
                number=None,
                loops_m=shell.loops(),
                height_m=shell.height,
                area_m2=shell.footprint.area,
            )
        )
        native[uid] = dict(kind="space", object=uid, faces=len(row["faces"]), measured_volume_m3=shell.volume)
    require_separate(spaces, outlines)
    return Model(frame=frame, elements=(), spaces=tuple(spaces))


def bind(result, frame):
    """Only the trusted parent has the pinned polygon engine."""
    native = result["native"]
    model = (
        _rooms(result.pop("survey"), frame, native) if "survey" in result else from_document(result["model"])
    )
    panes = []
    for row in result.pop("net_faces"):
        pane = Glazing.measured(row["uid"], row["vertices"], model.spaces, space_uid=row["host"])
        panes.append(pane)
        native[pane.uid] = dict(
            kind="glazing", object=row["object"], space_uid=pane.space_uid, measured_net_m2=pane.area_m2
        )
    if panes:
        result["evidence"]["measured_glazing_faces"] = len(panes)
    result["model"] = to_document(replace(model, glazing=tuple(panes)))
    return result
