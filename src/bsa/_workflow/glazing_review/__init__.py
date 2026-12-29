"""Model-bound net-glass survey. The optional study is always replayed independently."""

import shutil
from dataclasses import replace
from pathlib import Path

from .. import plan_files, work_area
from ..exchange_files import artifact, record
from ..exchange_session import directory, select
from ..model_adapters import Host
from ..model_adapters.catalogue import detect
from ..readback.glazing_schedule import measure
from ..source_refs import file_hash


def _save(root, selection, source_hash, schedule, register, register_hash, data, verify):
    from .pages import draw

    files = selection.save_source(root, verify)
    files["schedule.json"] = record(root, "schedule.json", schedule, verify)
    study = None
    if data:
        files["analysis.json"] = record(root, "analysis.json", data, verify)
        study = dict(
            sha256=data["study_sha256"],
            room=data["room"],
            points=len(data["sensors"]),
            hours=data["thermal"]["hours"],
            energyplus=data["energyplus"] is not None,
            warnings={k: len(v) for k, v in data["warnings"].items()},
        )
    book = draw(root, schedule, register, register_hash, data, files, verify)
    summary = dict(
        schema="bsa.glazing-set/1",
        **selection.summary(),
        source_sha256=source_hash,
        sheet_sha256=register_hash,
        drawing_no=register.drawing_no,
        north_clockwise_deg=register.north_clockwise_deg,
        north_basis=register.north_basis,
        rooms=len(schedule["rooms"]),
        unmeasured_rooms=schedule["unmeasured_rooms"],
        elevations=schedule["walls"],
        panes=schedule["panes"],
        net_glass_m2=schedule["net_glass_m2"],
        study=study,
        sheet_set=book,
        construction_issue=False,
        scope="Clear glass relative to measured room boundaries. Verify wall build-up, frames, structural openings, levels and site orientation before use.",
    )
    files["report.json"] = record(root, "report.json", dict(summary, files=files), verify)
    return dict(summary, artifacts=sorted(files), replayed=verify), files


def _execute(source, folder, *, frame, sheet, study, scenario, annual, epw, blender, verify):
    from .analysis import checked

    root = directory(folder, verify)
    register, register_hash = plan_files.read_register(sheet, frame, "G")
    if study is not None and register.north_clockwise_deg not in (None, 0):
        raise ValueError("The study assumes north along project +Y. Resolve the conflicting sheet register.")
    adapter = detect(source)
    path = Path(source).resolve()
    source_hash = file_hash(path) if path.is_file() else None
    selection = select(path, adapter=adapter, frame=frame, brief=None, host=Host(blender))
    model = selection.observation.model
    schedule = measure(model)
    data, warning = checked(
        path,
        model,
        schedule,
        source_hash,
        study=study,
        scenario=scenario,
        annual=annual,
        epw=epw,
        blender=blender,
        replay_only=verify,
    )
    if data and register.north_clockwise_deg is None:
        register = replace(register, north_clockwise_deg=0, north_basis="Study assumption: project +Y")
    inputs = [(path, source_hash), (sheet, register_hash)]
    if data:
        inputs.extend(
            ((Path(study) / "study.json", data["study_sha256"]), (scenario, data["scenario_sha256"]))
        )
        if epw:
            inputs.append((epw, data["weather_sha256"]))

    def issue(target):
        result = _save(target, selection, source_hash, schedule, register, register_hash, data, verify)
        if any(digest and file_hash(Path(file)) != digest for file, digest in inputs):
            raise ValueError("Glazing set inputs changed during review")
        return result

    if verify:
        summary, _ = issue(root)
        if warning:
            summary["legacy_geometry_warning"] = warning
        return summary
    with work_area.scratch() as job:
        draft = job / "drawings"
        draft.mkdir()
        summary, hashes = issue(draft)
        shutil.copytree(draft, root)
        for name, digest in hashes.items():
            if file_hash(artifact(root, name)) != digest:
                raise ValueError("Saved output changed while publishing: " + name)
    return summary


def run(source, out, *, frame, sheet=None, study=None, scenario=None, annual=False, epw=None, blender=None):
    return _execute(
        source,
        out,
        frame=frame,
        sheet=sheet,
        study=study,
        scenario=scenario,
        annual=annual,
        epw=epw,
        blender=blender,
        verify=False,
    )


def verify(
    source, run_dir, *, frame, sheet=None, study=None, scenario=None, annual=False, epw=None, blender=None
):
    return _execute(
        source,
        run_dir,
        frame=frame,
        sheet=sheet,
        study=study,
        scenario=scenario,
        annual=annual,
        epw=epw,
        blender=blender,
        verify=True,
    )
