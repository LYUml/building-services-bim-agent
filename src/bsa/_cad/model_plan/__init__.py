"""Build a review drawing from host-neutral observations and independently checked duties."""

from dataclasses import asdict

from ..sheet_templates.canvas import Sheet
from .geometry import draw
from .interfaces import markers
from .layout import TITLE, decorate
from .page import LAYERS, fit
from .schedule import table


def compose(
    model,
    assessment,
    identity,
    register,
    register_hash,
    brief_hash,
    *,
    floor=None,
    floor_hash=None,
    schedules=False,
):
    sheet = Sheet(fit(model), identity, brief_hash, LAYERS)
    review = assessment["air"]
    schedule = table(model, review)
    schedule["interfaces"] = markers(model, review)
    if floor is not None:
        from .architecture import register_floor

        register_floor(schedule, floor, floor_hash, assessment["floor"])
    geometry = draw(sheet, model, schedule)
    schedule.update(geometry)
    schedule.update(
        schema="bsa.model-plan-schedule/1",
        frame=model.frame,
        observation_sha256=identity,
        brief_sha256=brief_hash,
        sheet=asdict(register),
        sheet_sha256=register_hash,
        rooms=[dict(uid=s.uid, number=s.number, name=s.name, area_m2=s.area_m2) for s in model.spaces],
        scope="Model coordinates in metres, section sizes in mm and air duties in L/s. Symbols are schematic. Review label and geometry omissions individually.",
    )
    pages = 1
    if schedules:
        from ..model_schedules import index_plan

        pages = index_plan(sheet, model, schedule, assessment)
    length, bar = decorate(
        sheet, schedule, geometry, review, assessment["inventory"], register, register_hash, pages=pages
    )
    return sheet.spec(length, TITLE, register.drawing_no), schedule, bar
