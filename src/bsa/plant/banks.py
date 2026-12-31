"""Default shared supply and extract design for a named, aligned IFC office floor."""

import json
from pathlib import Path

from bsa import workspace
from bsa.split_system.ifc_survey import survey
from bsa.issue_files import digest, save
from . import bank_rooms, system_choice
from .bank_plan import (
    NoServiceRoute as NoServiceRoute,
    balance as balance,
    choose_bank as choose_bank,
    controls as controls,
    plan as plan,
    validate_products as validate_products,
)
from .bank_routes import (
    coordinate as coordinate,
    coordinated_services as coordinated_services,
    rank as rank,
)


def inputs(model, brief, out):
    d = Path(out).resolve()
    if not workspace.intake_output(d) or d.exists():
        raise ValueError("Use a new project output")
    return (*load_source(model, brief), d)


def load_source(model, brief):
    files = [Path(p).resolve() for p in (model, brief)]
    if not all(workspace.allowed(p) for p in files):
        raise ValueError("Select project inputs")
    hashes = list(map(digest, files))
    b = json.loads(files[1].read_text(encoding="utf-8-sig"))
    data = survey(files[0], hashes[0])
    if hashes != list(map(digest, files)):
        raise ValueError("Changed building or brief")
    data["brief_sha256"] = hashes[1]
    original = b
    split_screen = None
    if "shared_alternative" in b:
        b, split_screen = system_choice.alternative(data, original)
    m, level = bank_rooms.intake(data, b)
    if split_screen:
        system_choice.bind(m["ifc_scope"], split_screen, original)
    if "separate_exhaust" in b["shared_air"]:
        from bsa.split_system import ifc_exhaust

        ifc_exhaust.bind(
            files[0], data, m["ifc_scope"], b["shared_air"]["separate_exhaust"]
        )
        if hashes != list(map(digest, files)):
            raise ValueError("Changed exhaust survey or brief")
    return m, level, b, hashes


def run(model, brief, out, *, weather=None):
    m, level, b, hashes, d = inputs(model, brief, out)
    result = plan(m, b, hashes)
    details = {}
    if "simulation" in b or weather is not None:
        from . import bank_feedback

        study = d.with_name(d.name + ".study")
        if not workspace.intake_output(study):
            raise ValueError("Use a new project comparison folder")
        exe = bank_feedback.prepare(b, weather)
        result, record = bank_feedback.compare(
            m, b, hashes, result, study, weather, exe
        )
        if result is None:
            return bank_feedback.hold(study)
        if list(map(digest, (model, brief))) != hashes:
            raise ValueError("Shared air inputs changed")
        details = dict(
            comparison=str(study / "comparison.json"), selected=record["selected"]
        )
    d.parent.mkdir(exist_ok=True, parents=True)
    save(d, result)
    from . import bank_exhaust

    return dict(
        plan=str(d),
        **system_choice.summary(m),
        **bank_exhaust.summary(result),
        **details,
        zones=len(m["zones"]),
        flow_m3h=result["metrics"][0],
        units=len(result["banks"]),
        outlets=sum(
            r["count"] for bank in result["banks"] for r in bank["rooms"].values()
        ),
        construction_approved=False,
    )
