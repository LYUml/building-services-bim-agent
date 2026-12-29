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


def _draw(root, spec, bar, placements, verify):
    import ezdxf

    from . import drawing_document
    from .model_plan import pdf
    from .sheet_templates import cad as paperspace

    document = drawing_document.editable_content(spec)
    paperspace.setup(document, spec["sheet"])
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
    native["paper_space"] = paperspace.inspect(saved, spec["sheet"])
    plot = pdf.inspect(proof, bar, spec, placements)
    return native, plot, {"plan.dxf": file_hash(cad), "plan.pdf": file_hash(proof)}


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


def _execute(source, output, *, adapter, frame, brief, sheet, blender, verify, context):
    from .model_plan import compose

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
    spec, schedule, bar = compose(
        read(observation),
        load_json(quality),
        hashes["observation.json"],
        register,
        register_hash,
        result["brief_sha256"],
        floor=floor,
        floor_hash=hashes.get("floor-context.json"),
    )
    files = {
        "inspection/report.json": file_hash(report),
        "schedule.json": record(root, "schedule.json", schedule, verify),
        "plan.json": record(root, "plan.json", spec, verify),
    }
    drawing, plot, artifacts = _draw(root, spec, bar, schedule["labels"], verify)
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
        labels_placed=len(schedule["labels"]),
        notes=len(schedule["issues"]),
        **({"floor": dict(result["floor"], file="inspection/floor-context.json")} if floor else {}),
        drawing=drawing,
        pdf=plot,
        design_accepted=False,
        scope="Single-storey plan review. Source measurements and label notes are retained. No DWG or construction approval.",
    )
    record(root, "plan-report.json", dict(summary, files=files), verify)
    return dict(summary, artifacts=sorted([*files, "plan-report.json"]), replayed=verify)


def run(source, out, *, adapter, frame, brief=None, sheet=None, blender=None, context=None):
    return _execute(
        source,
        out,
        adapter=adapter,
        frame=frame,
        brief=brief,
        sheet=sheet,
        blender=blender,
        context=context,
        verify=False,
    )


def verify(source, run_dir, *, adapter, frame, brief=None, sheet=None, blender=None, context=None):
    return _execute(
        source,
        run_dir,
        adapter=adapter,
        frame=frame,
        brief=brief,
        sheet=sheet,
        blender=blender,
        context=context,
        verify=True,
    )
