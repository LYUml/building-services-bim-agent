"""Issue each floor from an actual saved model and retain the checks by format."""

from dataclasses import dataclass
from pathlib import Path

from bsa.candidate_evidence import require_same
from bsa.exchange_files import artifact, record
from bsa.model_adapters import ADAPTERS, ENGINEERING_TARGETS, TARGETS
from bsa.readback.codec import load_json
from bsa.sheet_templates import Register

from bsa import model_conversion, plan_review, readback
from bsa.roomair import installation
from bsa.roomair.projection import audit

from . import mounting
from .inputs import FRAME


@dataclass(frozen=True)
class Options:
    targets: tuple
    drawing_source: str
    blender: Path | None = None
    date: str | None = None

    @classmethod
    def select(cls, targets, *, draw_from=None, blender=None, date=None):
        if not isinstance(targets, (tuple, list)) or not targets or any(t not in TARGETS for t in targets):
            raise ValueError("Choose supported model outputs")
        if len(targets) != len(set(targets)):
            raise ValueError("Choose each model output once")
        native = [t for t in targets if t in ENGINEERING_TARGETS]
        if not native or (draw_from is not None and draw_from not in native):
            raise ValueError("Choose a saved engineering format for the drawings")
        return cls(tuple(sorted(targets)), native[0] if draw_from is None else draw_from, blender, date)


def register(building, level, number, date):
    sheet = dict(
        schema="bsa.plan-sheet/1",
        frame=FRAME,
        drawing_no=f"M-{100 + number}",
        project="RESIDENTIAL AIR DISTRIBUTION",
        project_no=building["building"],
        level="FLOOR " + level.source_id,
        north_clockwise_deg=0,
        north_basis=building["units"],
    )
    if date is not None:
        sheet["date"] = date
    Register.parse(sheet, FRAME)
    return sheet


def _proof(root, report, level):
    sheets = report["sheet_set"]
    tags = set()
    notes = []
    if report["notes"] or sheets["index_only"]:
        notes.append("Review plan or schedule annotations")
    if report["air"] != "pass":
        notes.append("Supply air check " + report["air"])
    for page in sheets["details"]:
        evidence = load_json(artifact(root, page["stem"] + "-index.json"))
        if page["notes"] or page["unplaced"]:
            notes.append("Review detail sheet " + str(page["sheet"]))
        tags.update(item["uid"] for item in evidence["labels"])
    ids = {e.uid for e in level.model.elements}
    missing = sorted(ids - tags)
    if missing:
        notes.append("Missing enlarged component references: " + ", ".join(missing))
    schedule = load_json(artifact(root, "schedule.json"))
    if level.model.architecture and not schedule.get("architectural_cut"):
        raise ValueError("Missing architectural cut in plan")
    return dict(
        file="drawings/drawings.pdf",
        number=report["drawing_no"],
        pages=sheets["pages"],
        detail_pages=len(sheets["details"]),
        tagged=len(ids & tags),
        missing=missing,
        review=notes,
        cut=schedule.get("architectural_cut", {}).get("counts", {}),
        index={row["number"]: row["sheets"] for row in schedule.get("room_circuits", [])},
        labels=report["labels_placed"],
    )


def process(root, study, number, level, options, verify, *, legacy):
    """Number folders locally so no floor name from a survey ever chooses a path."""
    name = f"floor-{number:02d}"
    folder = root / name
    if not verify:
        folder.mkdir()
    sheet = register(study.survey, level, number, options.date)
    files = ["model.json", "duties.json"]
    for path, content in zip(files, (readback.to_document(level.model), level.duties), strict=True):
        record(folder, path, content, verify)
    convert = model_conversion.verify if verify else model_conversion.run
    common = dict(brief=folder / "duties.json", frame=FRAME, blender=options.blender)
    dest = folder / "models"
    conversion = convert(folder / "model.json", dest, adapter="exchange", targets=options.targets, **common)
    if not conversion["complete"]:
        failed = [k for k, t in conversion["targets"].items() if t["status"] in ("failed", "changed")]
        raise ValueError(f"Review {name}/models/conversion.json for {', '.join(failed)} before issuing")
    files.extend("models/" + p for p in conversion["artifacts"])
    placements = {}
    readings = {}
    exports = {}
    for key, item in conversion["targets"].items():
        path = dest / key
        data = dict(file="models/" + item["file"], status=item["status"], air=item["air"])
        adapter = ADAPTERS[key]
        if adapter.companions:
            files.extend(f"models/{key}/{name}" for name in adapter.companions(level.model))
        if adapter.projection:
            omission = load_json(artifact(path, "comparison.json"))["omitted"]
            if omission.get("architecture", 0) != len(level.model.architecture):
                raise ValueError("Missing architectural exclusion on room-only projection")
            data["omitted"] = omission
        else:
            saved = readback.read(artifact(path, "reopened.json"))
            result = audit.check(level, saved, study.brief)
            placements[key] = installation.check(level, saved, result, study.brief)
            check = f"circuits-{key}.json"
            record(folder, check, result, verify)
            files.append(check)
            data.update(circuits=check, failures=result["failures"])
            readings[key] = result
        exports[key] = data
    key = options.drawing_source
    mount = mounting.assemble(level, placements, key)
    if mount["hold"] and not legacy:
        sheet["hold"] = mount["hold"]
    record(folder, "sheet.json", sheet, verify)
    files.append("sheet.json")
    draw = plan_review.verify if verify else plan_review.run
    target = artifact(folder, exports[key]["file"])
    plot = folder / "drawings"
    report = draw(target, plot, adapter=key, sheet=folder / "sheet.json", details=True, **common)
    files.extend("drawings/" + p for p in report["artifacts"])
    files.extend("drawings/inspection/" + p for p in ("observation.json", "quality.json"))
    # The planner reopens its selected file independently of the converter.
    require_same(
        load_json(artifact(dest / key, "reopened.json")),
        load_json(artifact(plot / "inspection", "observation.json")),
        "drawing and model readbacks",
    )
    summary = _proof(plot, report, level)
    proof = readings[key]
    results = dict(
        floor=level.source_id,
        folder=name,
        rooms=[c["zone"] for c in proof["circuits"]],
        members=proof["members"],
        ports=proof["ports"],
        joints=proof["joints"],
        architectural_parts=sum(proof["architectural_parts"].values()),
        survey_sources=proof["survey_sources"],
        targets=exports,
        drawing_source=key,
        drawing=summary,
    )
    return results, proof, mount, [name + "/" + p for p in files]
