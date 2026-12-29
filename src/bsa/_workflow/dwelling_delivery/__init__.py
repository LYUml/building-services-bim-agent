"""Turn a replayed dwelling design into checked engineering models and A3 plans."""

from bsa.candidate_evidence import Inventory, require_same
from bsa.exchange_files import artifact, record
from bsa.readback.codec import load_json

from bsa import candidate_evidence, exchange_session
from bsa.roomair.optimization.metrics import UNITS

from . import floors, mounting
from .inputs import Inputs

LEGACY = "bsa.dwelling-evidence/1"
SCHEMA = "bsa.dwelling-evidence/2"


def _prior(root):
    # Reject links and unexpected files before any native reader sees the directory.
    path = artifact(root, candidate_evidence.INDEX)
    if path != root / candidate_evidence.INDEX:
        raise ValueError("Redirected delivery index")
    data = load_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict) or not data["files"]:
        raise ValueError("Missing delivery inventory")
    if data.get("schema") not in (SCHEMA, LEGACY):
        raise ValueError("Unsupported dwelling evidence schema")
    return Inventory(data["schema"], tuple(data["files"])).verify(root)


def _summary(study, levels, readings):
    report = study.result
    checks = report["details"]
    failures = list(report["failures"])
    review = []
    for floor in levels:
        for name, item in floor["targets"].items():
            failures.extend(name + " / " + x for x in item.get("failures", ()))
        review.extend(floor["floor"] + " / " + x for x in floor["drawing"]["review"])
    circuits = [c for item in readings for c in item["circuits"]]
    gaps = [
        dict(zone=c["zone"], **c["clearance"]["nearest_fabric"])
        for c in circuits
        if c["clearance"]["nearest_fabric"]
    ]
    return dict(
        schema="bsa.dwelling-delivery/1",
        inputs_sha256=study.source,
        candidate=study.choices,
        scope=checks["scope"],
        metrics=report["metrics"],
        units=UNITS,
        hours=checks["hours"],
        awake_room_hours=checks["awake_room_hours"],
        primary_pass=checks["primary_pass"],
        sensitivity_review=checks["sensitivity_review"],
        alternate_speed_review_l_s=checks["alternate_speed_review_l_s"],
        warnings=checks["warnings"],
        rooms=len(circuits),
        **{
            k: sum(f[k] for f in levels)
            for k in ("architectural_parts", "survey_sources", "members", "ports", "joints")
        },
        minimum_clear_m=min(c["clearance"]["clear_m"] for c in circuits),
        closest_reservation=min(gaps, key=lambda q: q["gap_m"]) if gaps else None,
        floor_pages=sum(f["drawing"]["pages"] for f in levels),
        floors=levels,
        failures=failures,
        drawing_review=review,
        design_accepted=False,
        construction_issue=False,
        limitations=[
            "Annual design comparisons cover the served rooms and the specified weather only.",
            "Installed cooling is thermal capacity. Annual facility and HVAC electricity overlap.",
            "Indoor boxes and round collar positions reserve space. Check transitions, filters and manufacturer data.",
            "Outdoor plant, refrigerant, drainage, ventilation, power and access require separate coordination.",
            "No DWG plot, as-built condition or construction release has been verified.",
        ],
    )


def _process(candidate, destination, settings, *, verify, include_book, **paths):
    if type(include_book) is not bool:
        raise ValueError("Choose a boolean book option")
    root = exchange_session.directory(destination, verify)
    inputs = Inputs.select(candidate, root, **paths)
    prior = _prior(root) if verify else None
    saved = load_json(root / candidate_evidence.INDEX) if verify else None
    legacy = verify and saved["schema"] == LEGACY
    if verify and (include_book != ("drawings.pdf" in saved["files"]) or (legacy and include_book)):
        raise ValueError("Use the book option from the original issue")
    study = inputs.reproduce()
    if not verify:
        root.mkdir(parents=True, exist_ok=False)
    files = ["delivery.json", "performance.json"]
    record(root, "performance.json", dict(schema="bsa.room-performance/1", zones=study.records), verify)
    levels = []
    placements = []
    readings = []
    for number, level in enumerate(study.levels, 1):
        floor, checks, placement, artifacts = floors.process(
            root, study, number, level, settings, verify, legacy=legacy
        )
        placements.append(placement)
        levels.append(floor)
        readings.append(checks)
        files.extend(artifacts)
    summary = _summary(study, levels, readings)
    report = mounting.collect(placements, legacy=legacy)
    if not legacy:
        record(root, "installation.json", report, verify)
        files.append("installation.json")
        summary.update(schema="bsa.dwelling-delivery/2", installation=report["summary"])
    if include_book:
        from . import book

        summary["book"], extra = book.compose(root, study, summary, readings, placements, verify)
        files.extend(extra)
    record(root, "delivery.json", summary, verify)
    require_same(study.source, inputs.snapshot(), "dwelling inputs during issue")
    inventory = Inventory(LEGACY if legacy else SCHEMA, tuple(files))
    if verify:
        digest = inventory.verify(root)
        if digest != prior:
            raise ValueError("Delivery changed during verification")
    else:
        digest = inventory.seal(root)
    return dict(
        summary,
        installation=report["summary"],
        replayed=verify,
        inventory_sha256=digest,
        files=len(files) + 1,
    )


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
    return _process(
        candidate,
        out,
        settings,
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
    return _process(
        candidate,
        run_dir,
        settings,
        include_book=book,
        config=config,
        model=model,
        epw=epw,
        energyplus=energyplus,
        verify=True,
    )
