"""Build a review drawing from host-neutral observations and independently checked duties."""

from .geometry import draw
from .interfaces import markers
from .layout import decorate
from .page import Sheet, fit
from .schedule import table


def compose(model, assessment, identity, adapter, brief_hash):
    sheet = Sheet(fit(model), identity, brief_hash)
    review = assessment["air"]
    schedule = table(model, review)
    schedule["interfaces"] = markers(model, review)
    geometry = draw(sheet, model, schedule)
    length, bar = decorate(sheet, schedule, geometry, review, model, assessment["inventory"], adapter)
    schedule.update(geometry)
    schedule.update(
        schema="bsa.model-plan-schedule/1",
        frame=model.frame,
        observation_sha256=identity,
        brief_sha256=brief_hash,
        rooms=[dict(uid=s.uid, number=s.number, name=s.name, area_m2=s.area_m2) for s in model.spaces],
        scope="Model coordinates in metres, section sizes in mm and air duties in L/s. Symbols are schematic. Review label and geometry omissions individually.",
    )
    return sheet.spec(length), schedule, bar
