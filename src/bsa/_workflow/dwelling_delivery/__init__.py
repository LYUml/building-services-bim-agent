"""Reopen a verified annual candidate and issue coordinated residential floor drawings."""

from . import floors, issue
from .inputs import Inputs
from .issue import LEGACY as LEGACY
from .issue import SCHEMA as SCHEMA

_prior = issue.prior


__all__ = ["run", "verify", "LEGACY", "SCHEMA"]


def run(
    candidate,
    out,
    *,
    config,
    model,
    epw,
    energyplus,
    targets,
    draw_from=None,
    blender=None,
    date=None,
    book=False,
):
    settings = floors.Options.select(targets, draw_from=draw_from, blender=blender, date=date)
    return issue.process(
        candidate,
        out,
        settings,
        producer=Inputs,
        include_book=book,
        config=config,
        model=model,
        epw=epw,
        energyplus=energyplus,
        verify=False,
    )


def verify(
    candidate,
    run_dir,
    *,
    config,
    model,
    epw,
    energyplus,
    targets,
    draw_from=None,
    blender=None,
    date=None,
    book=False,
):
    settings = floors.Options.select(targets, draw_from=draw_from, blender=blender, date=date)
    return issue.process(
        candidate,
        run_dir,
        settings,
        producer=Inputs,
        include_book=book,
        config=config,
        model=model,
        epw=epw,
        energyplus=energyplus,
        verify=True,
    )
