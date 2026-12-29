"""Issue model, evidence and drawing files independently of the sizing source."""

from bsa.candidate_evidence import Inventory, require_same
from bsa.exchange_files import artifact, record
from bsa.readback.codec import load_json

from bsa import candidate_evidence, exchange_session

from . import floors, mounting

LEGACY = "bsa.dwelling-evidence/1"
SCHEMA = "bsa.dwelling-evidence/2"


def prior(root, accepted=(SCHEMA, LEGACY)):
    # Reject links and unexpected files before any native reader sees the directory.
    path = artifact(root, candidate_evidence.INDEX)
    if path != root / candidate_evidence.INDEX:
        raise ValueError("Redirected delivery index")
    data = load_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict) or not data["files"]:
        raise ValueError("Missing delivery inventory")
    if data.get("schema") not in accepted:
        raise ValueError("Unsupported dwelling evidence schema")
    return Inventory(data["schema"], tuple(data["files"])).verify(root)


def _summary(study, levels, readings):
    failures = list(study.failures)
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
        **study.summary,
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
            *study.limitations,
            "Indoor boxes and round collar positions reserve space. Check transitions, filters and manufacturer data.",
            "Outdoor plant, refrigerant, drainage, ventilation, power and access require separate coordination.",
            "No DWG plot, as-built condition or construction release has been verified.",
        ],
    )


def process(source, destination, settings, *, producer, verify, include_book, **paths):
    if type(include_book) is not bool:
        raise ValueError("Choose a boolean book option")
    root = exchange_session.directory(destination, verify)
    inputs = producer.select(source, root, **paths)
    before = prior(root, producer.schemas) if verify else None
    saved = load_json(root / candidate_evidence.INDEX) if verify else None
    legacy = verify and saved["schema"] == LEGACY
    if verify and (include_book != ("drawings.pdf" in saved["files"]) or (legacy and include_book)):
        raise ValueError("Use the book option from the original issue")
    study = inputs.reproduce()
    if not verify:
        root.mkdir(parents=True, exist_ok=False)
    files = ["delivery.json", *study.documents]
    for name, document in study.documents.items():
        record(root, name, document, verify)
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
        summary.update(schema=producer.report_schema, installation=report["summary"])
    if include_book:
        from . import book

        summary["book"], extra = book.compose(root, study, summary, readings, placements, verify)
        files.extend(extra)
    record(root, "delivery.json", summary, verify)
    require_same(study.source, inputs.snapshot(), "dwelling inputs during issue")
    inventory = Inventory(LEGACY if legacy else producer.schemas[0], tuple(files))
    if verify:
        digest = inventory.verify(root)
        if digest != before:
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
