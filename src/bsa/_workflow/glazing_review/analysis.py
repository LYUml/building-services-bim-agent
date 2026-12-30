"""Require a replay of the study made from this exact model before adding analysis sheets."""

import csv
from contextlib import ExitStack
from pathlib import Path

from .. import moosas_study, workspace
from ..exchange_files import artifact, record
from ..moosas_case import periods, review
from ..readback import to_document
from ..readback.codec import load_json
from ..source_refs import file_hash
from . import envelope


def _evidence(root, hashes):
    for name, digest in hashes.items():
        if file_hash(artifact(root, name)) != digest:
            raise ValueError("Study product changed while reading: " + name)


def _measured_room(schedule, request):
    case = request["scenario"]
    geometry = request["geometry"]
    if (
        case.get("glazing_source") != "model"
        or geometry.get("glazing_source") != "model"
        or case["north"] != "+Y"
        or case["frame"] != schedule["frame"]
    ):
        raise ValueError("Performance sheets require a study bound to measured glass")
    if len(schedule["rooms"]) != 1 or schedule["unmeasured_rooms"]:
        raise ValueError("Performance sheets require exactly one room")
    room = schedule["rooms"][0]
    if room["uid"] != geometry["room_uid"] or room["uid"] != case["space_uid"]:
        raise ValueError("Study refers to a different room")
    return room


def _data(root, digest, schedule, report):
    request = load_json(artifact(root, "inputs.json"))
    result = load_json(artifact(root, "results.json"))
    room = _measured_room(schedule, request)
    case = request["scenario"]
    daylight = result["daylight"]
    air, thermal = result["airflow"], result["thermal"]
    engine = report.get("energyplus")
    with ExitStack() as stack:

        def rows(name):
            stream = stack.enter_context(artifact(root, name).open(encoding="utf-8-sig", newline=""))
            return csv.DictReader(stream)

        sensors = review.sensors(room, rows("daylight.csv"), daylight, case["daylight"])
        energy = periods.rollup(
            thermal,
            engine,
            rows("hourly.csv"),
            rows("monthly.csv"),
            rows("energyplus/hourly.csv") if engine else None,
        )
    return dict(
        schema="bsa.glazing-study/1",
        study_sha256=digest,
        scenario_sha256=report["scenario_sha256"],
        weather_sha256=report["weather_sha256"],
        room=room["uid"],
        north=case["north"],
        basis=case["basis"],
        template=case["template"],
        city=request["weather"]["city"],
        sky=case["daylight"],
        daylight=daylight,
        sensors=sensors,
        paths=review.paths(room, request, air),
        airflow={
            **case["airflow"],
            **{k: air[k] for k in ("inflow_m3_h", "outflow_m3_h", "mass_imbalance_kg_s", "zone_pressure_pa")},
        },
        thermal={k: thermal[k] for k in ("hours", "heating_cop", "cooling_cop", "latent_enabled")},
        **energy,
        **envelope.schedule(room, request, engine),
        energyplus=engine,
        warnings=report["warnings"],
        limitations=report["limitations"],
        design_accepted=False,
    )


def checked(
    source, model, schedule, source_hash, *, study, scenario, annual, epw, blender, replay_only=False
):
    if type(annual) is not bool:
        raise ValueError("Annual check must be true or false")
    if study is None and scenario is None and epw is None and not annual:
        return None, None
    if study is None or scenario is None:
        raise ValueError("Provide both the saved study folder and the original scenario")
    root = Path(study).resolve()
    if not workspace.allowed(root) or not root.is_dir():
        raise ValueError("Select a project study directory")
    manifest = artifact(root, "study.json")
    digest = file_hash(manifest)
    replay = moosas_study.verify(
        source, scenario, root, frame=model.frame, annual=annual, blender=blender, epw=epw
    )
    if replay.get("legacy_geometry_warning") and not replay_only:
        raise ValueError(replay["legacy_geometry_warning"])
    if replay["source_sha256"] != source_hash:
        raise ValueError("Original model differs from the study")
    report = load_json(manifest)
    record(root, "observation.json", to_document(model), True)
    hashes = {**report["files"], "study.json": digest}
    _evidence(root, hashes)
    data = _data(root, digest, schedule, report)
    _evidence(root, hashes)
    return data, replay.get("legacy_geometry_warning")
