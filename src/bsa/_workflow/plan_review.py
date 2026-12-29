"""Regenerate and verify a review sheet from the selected original observations."""

from pathlib import Path

from . import model_exchange, plan_files, workspace
from .exchange_files import artifact, record
from .readback import read
from .readback.codec import load_json
from .source_refs import file_hash


def _prepare(root, verify):
    if verify:
        if (
            not workspace.allowed(root)
            or not root.is_dir()
            or not (root / "inspection").resolve().is_relative_to(root)
        ):
            raise ValueError("Select an existing plan review folder")
    elif workspace.intake_output(root) and not root.exists():
        root.mkdir(parents=True)
    else:
        raise ValueError("Select a fresh plan folder in project outputs")


def _register(path, frame):
    from .sheet_templates import Register

    if path is None:
        return Register(drawing_no="M-01"), None
    path = Path(path).resolve()
    if not workspace.allowed(path) or not path.is_file():
        raise ValueError("Select a sheet register in the project")
    digest = file_hash(path)
    result = Register.parse(load_json(path), frame)
    if file_hash(path) != digest:
        raise ValueError("Sheet register changed while reading")
    return result, digest


def _execute(source, output, *, adapter, frame, brief, sheet, blender, verify, context, schedules, details):
    from .model_plan import compose, cut
    from .model_plan.page import LAYERS

    register, register_hash = _register(sheet, frame)
    root = Path(output).resolve()
    _prepare(root, verify)
    inspect = model_exchange.verify if verify else model_exchange.run
    inspection = root / "inspection"
    result = inspect(
        source, inspection, adapter=adapter, frame=frame, brief=brief, blender=blender, context=context
    )
    observation = artifact(inspection, "observation.json")
    quality = artifact(inspection, "quality.json")
    report = artifact(inspection, "report.json")
    hashes = load_json(report)["files"]
    if file_hash(observation) != hashes["observation.json"] or file_hash(quality) != hashes["quality.json"]:
        raise ValueError("Changed plan inputs")
    floor = None
    if "floor-context.json" in hashes:
        from .readback.floor_context import FloorContext

        path = artifact(inspection, "floor-context.json")
        floor = FloorContext.read(load_json(path))
        if file_hash(path) != hashes["floor-context.json"]:
            raise ValueError("Changed plan floor context")
    model = read(observation)
    spec, schedule, bar = compose(
        model,
        load_json(quality),
        hashes["observation.json"],
        register,
        register_hash,
        result["brief_sha256"],
        schedules=schedules,
        details=details,
        floor=floor,
        floor_hash=hashes.get("floor-context.json"),
    )
    files = {
        "inspection/report.json": file_hash(report),
        "schedule.json": record(root, "schedule.json", schedule, verify),
        "plan.json": record(root, "plan.json", spec, verify),
    }
    drawing, plot, artifacts = plan_files.draw(
        root, "plan", spec, bar, schedule["labels"], verify, layers=cut.layers(model, LAYERS)
    )
    files.update(artifacts)
    summary = dict(
        schema="bsa.model-plan/1",
        adapter=adapter,
        frame=frame,
        drawing_no=register.drawing_no,
        sheet_sha256=register_hash,
        construction_issue=False,
        counts=result["counts"],
        air=result["air"],
        air_checks=result["air_checks"],
        **({"inlet_sections": result["inlet_sections"]} if "inlet_sections" in result else {}),
        labels_placed=len(schedule["labels"]),
        notes=len(schedule["issues"]),
        **({"floor": dict(result["floor"], file="inspection/floor-context.json")} if floor else {}),
        drawing=drawing,
        pdf=plot,
        design_accepted=False,
        scope="Single-storey plan review. Source measurements and label notes are retained. No DWG or construction approval.",
    )
    if schedules or details:
        summary["sheet_set"] = plan_files.draw_set(root, model, schedule, register, verify, files)
    record(root, "plan-report.json", dict(summary, files=files), verify)
    return dict(summary, artifacts=sorted([*files, "plan-report.json"]), replayed=verify)


def run(
    source,
    out,
    *,
    adapter,
    frame,
    brief=None,
    sheet=None,
    blender=None,
    context=None,
    schedules=False,
    details=False,
):
    return _execute(
        source,
        out,
        adapter=adapter,
        frame=frame,
        brief=brief,
        sheet=sheet,
        blender=blender,
        context=context,
        schedules=schedules,
        details=details,
        verify=False,
    )


def verify(
    source,
    run_dir,
    *,
    adapter,
    frame,
    brief=None,
    sheet=None,
    blender=None,
    context=None,
    schedules=False,
    details=False,
):
    return _execute(
        source,
        run_dir,
        adapter=adapter,
        frame=frame,
        brief=brief,
        sheet=sheet,
        blender=blender,
        context=context,
        schedules=schedules,
        details=details,
        verify=True,
    )
