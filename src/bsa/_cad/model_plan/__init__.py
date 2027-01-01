"""Build a review drawing from host-neutral observations and independently checked duties."""

from dataclasses import asdict

from ..sheet_templates.canvas import Sheet
from . import circuit_key, cut
from .geometry import draw
from .interfaces import markers
from .labels import annotate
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
    details=False,
):
    sheet = Sheet(fit(model), identity, brief_hash, cut.layers(model, LAYERS))
    review = assessment["air"]
    schedule = table(model, review)
    schedule["interfaces"] = markers(model, review)
    if floor is not None:
        if model.architecture:
            raise ValueError("Choose one architectural source for the plan")
        from .architecture import register_floor

        register_floor(schedule, floor, floor_hash, assessment["floor"])
    if details:
        sheet.frame = circuit_key.prepare(model, sheet.frame, schedule)
    pending = draw(sheet, model, schedule)
    schedule.update(
        schema="bsa.model-plan-schedule/1",
        frame=model.frame,
        observation_sha256=identity,
        brief_sha256=brief_hash,
        sheet={k: v for k, v in asdict(register).items() if k not in ("hold", "sheet_style") or v},
        sheet_sha256=register_hash,
        rooms=[dict(uid=s.uid, number=s.number, name=s.name, area_m2=s.area_m2) for s in model.spaces],
        scope="Model coordinates in metres, section sizes in mm and air duties in L/s. Symbols are schematic. Review label and geometry omissions individually.",
    )
    if register.sheet_style:
        schedule["style_evidence"] = register.style_evidence()
    pages = 1
    if schedules or details:
        from ..model_schedules import index_plan

        pages = index_plan(sheet, model, schedule, assessment)
        if details:
            from .detail_index import index

            pages += index(model, schedule, pages + 1)
            circuit_key.draw(sheet, schedule)
        schedule["sheets"]["total"] = pages
    # The schedule assigns duct references in inlet order, independently of drawing order.
    annotate(sheet, schedule, **pending)
    length, bar = decorate(
        sheet, schedule, review, assessment["inventory"], register, register_hash, pages=pages
    )
    return sheet.spec(length, TITLE, register.drawing_no), schedule, bar
