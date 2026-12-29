"""Regenerate and verify a review sheet from the selected original observations."""

from pathlib import Path

from . import model_exchange, workspace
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


def _draw(root, spec, bar, verify):
    import ezdxf

    from . import drawing_document
    from .model_plan import pdf

    document = drawing_document.editable_content(spec)
    expected = pdf.render(spec)
    if verify:
        cad = artifact(root, "plan.dxf")
        proof = artifact(root, "plan.pdf")
        if expected != proof.read_bytes():
            raise ValueError("PDF differs from regenerated source plan")
    else:
        from ezdxf import zoom

        cad = root / "plan.dxf"
        proof = root / "plan.pdf"
        zoom.extents(document.modelspace(), factor=1.05)
        document.saveas(cad)
        with proof.open("xb") as stream:
            stream.write(expected)
    saved = ezdxf.readfile(cad)
    audit = saved.audit()
    if audit.errors or audit.fixes:
        raise ValueError("DXF audit failed on the saved model plan")
    native = drawing_document.compare_documents(document, saved)
    plot = pdf.inspect(proof, bar, spec["sheet"]["scale"])
    return native, plot, {"plan.dxf": file_hash(cad), "plan.pdf": file_hash(proof)}


def _execute(source, output, *, adapter, frame, brief, blender, verify):
    from .model_plan import compose

    root = Path(output).resolve()
    _prepare(root, verify)
    inspect = model_exchange.verify if verify else model_exchange.run
    inspection = root / "inspection"
    result = inspect(source, inspection, adapter=adapter, frame=frame, brief=brief, blender=blender)
    observation = artifact(inspection, "observation.json")
    quality = artifact(inspection, "quality.json")
    report = artifact(inspection, "report.json")
    hashes = load_json(report)["files"]
    if file_hash(observation) != hashes["observation.json"] or file_hash(quality) != hashes["quality.json"]:
        raise ValueError("Changed plan inputs")
    spec, schedule, bar = compose(
        read(observation), load_json(quality), hashes["observation.json"], adapter, result["brief_sha256"]
    )
    files = {
        "inspection/report.json": file_hash(report),
        "schedule.json": record(root, "schedule.json", schedule, verify),
        "plan.json": record(root, "plan.json", spec, verify),
    }
    drawing, plot, artifacts = _draw(root, spec, bar, verify)
    files.update(artifacts)
    summary = dict(
        schema="bsa.model-plan/1",
        adapter=adapter,
        frame=frame,
        counts=result["counts"],
        air=result["air"],
        air_checks=result["air_checks"],
        labels_placed=len(schedule["labels"]),
        notes=len(schedule["issues"]),
        drawing=drawing,
        pdf=plot,
        design_accepted=False,
        scope="Single-storey plan review. Source measurements and label notes are retained. No DWG or construction approval.",
    )
    record(root, "plan-report.json", dict(summary, files=files), verify)
    return dict(summary, artifacts=sorted([*files, "plan-report.json"]), replayed=verify)


def run(source, out, *, adapter, frame, brief=None, blender=None):
    return _execute(source, out, adapter=adapter, frame=frame, brief=brief, blender=blender, verify=False)


def verify(source, run_dir, *, adapter, frame, brief=None, blender=None):
    return _execute(source, run_dir, adapter=adapter, frame=frame, brief=brief, blender=blender, verify=True)
