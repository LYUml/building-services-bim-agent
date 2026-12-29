"""Write or independently replay single drawings and their combined A3 proof."""

from .exchange_files import artifact, record
from .source_refs import file_hash


def read_register(path, frame, default="M-01"):
    from pathlib import Path

    from . import workspace
    from .readback.codec import load_json
    from .sheet_templates import Register

    if path is None:
        return Register(drawing_no=default), None
    path = Path(path).resolve()
    if not workspace.allowed(path) or not path.is_file():
        raise ValueError("Select a sheet register in the project")
    digest = file_hash(path)
    result = Register.parse(load_json(path), frame)
    if file_hash(path) != digest:
        raise ValueError("Sheet register changed while reading")
    return result, digest


def draw(root, stem, spec, bar, placements, verify, *, layers, inspect_geometry=None):
    import ezdxf

    from . import drawing_document
    from .sheet_templates import cad as paperspace
    from .sheet_templates import dimensions, pdf

    document = drawing_document.editable_content(spec)
    paperspace.setup(document, spec["sheet"])
    expected = pdf.render(spec, layers)
    if verify:
        cad = artifact(root, (stem + ".dxf"))
        proof = artifact(root, (stem + ".pdf"))
        if expected != proof.read_bytes():
            raise ValueError("PDF differs from regenerated source plan")
    else:
        from ezdxf import zoom

        cad = root / (stem + ".dxf")
        proof = root / (stem + ".pdf")
        zoom.extents(document.modelspace(), factor=1.05)
        document.saveas(cad)
        with proof.open("xb") as stream:
            stream.write(expected)
    saved = ezdxf.readfile(cad)
    audit = saved.audit()
    if audit.errors or audit.fixes:
        raise ValueError("DXF audit failed on the saved model plan")
    native = drawing_document.compare_documents(document, saved)
    dimensions.inspect(document, saved, spec)
    if inspect_geometry is not None:
        native["geometry"] = inspect_geometry(saved)
    native["paper_space"] = paperspace.inspect(saved, spec["sheet"])
    plot = pdf.inspect(proof, bar, spec, placements)
    return native, plot, {(stem + ".dxf"): file_hash(cad), (stem + ".pdf"): file_hash(proof)}


def write_or_check(root, name, data, verify):
    if verify:
        path = artifact(root, name)
        if data != path.read_bytes():
            raise ValueError("Regenerated drawing set differs at " + name)
    else:
        path = root / name
        with path.open("xb") as stream:
            stream.write(data)
    return file_hash(path)


def bind(root, title, entries, verify, *, links=()):
    """Require the recorded input hash for each sheet before adding it."""
    from .sheet_templates import binding

    pages = []
    for label, filename, digest in entries:
        source = artifact(root, filename)
        if file_hash(source) != digest:
            raise ValueError("Sheet changed during PDF assembly")
        pages.append((label, source))
    name = "drawings.pdf"
    digest = write_or_check(root, name, binding.join(title, pages, links), verify)
    binding.inspect(artifact(root, name), pages, links)
    return name, digest


def _bind(root, stems, register, verify, files):
    titles = {
        "plan": "Air distribution plan",
        "schedule": "Air and space schedules",
        "detail": "Duct layout detail",
    }
    entries = []
    for i, stem in enumerate(stems):
        title = titles[stem.split("-")[0]]
        filename = stem + ".pdf"
        entries.append((f"{i + 1}   {title}", filename, files[filename]))
    title = register.drawing_no + " - Air distribution and schedules"
    name, digest = bind(root, title, entries, verify)
    files[name] = digest
    return name


def _details(root, model, schedule, register, verify, files, stems):
    from .model_details.page import LAYERS, compose
    from .model_plan import cut

    items = []
    for view in schedule.get("details", []):
        spec, bar, proof = compose(model, schedule, register, view)
        page = view["page"]
        if page != len(stems) + 1:
            raise ValueError("Incorrect duct sheet reference")
        stem = f"detail-{page:02d}"
        stems.append(stem)
        files[stem + ".json"] = record(root, stem + ".json", spec, verify)
        files[stem + "-index.json"] = record(root, stem + "-index.json", proof, verify)
        dxf, plot, artifacts = draw(
            root, stem, spec, bar, proof["labels"], verify, layers=cut.layers(model, LAYERS)
        )
        files.update(artifacts)
        items.append(
            dict(
                sheet=page,
                stem=stem,
                notes=len(proof["issues"]),
                drawing=dxf,
                pdf=plot,
                tagged=len(proof["tagged"]),
                unplaced=proof["unplaced"],
                dimensions=len(proof["dimensions"]),
            )
        )
    return items


def draw_set(root, model, schedule, register, verify, files):
    from .model_schedules.exports import tables
    from .model_schedules.page import compose
    from .sheet_templates import FRAME_LAYERS

    stems = ["plan"]
    sheets = []
    for page, sections in enumerate(schedule["sheets"]["pages"], 2):
        spec, bar, notes = compose(schedule, register, sections, page)
        stem = f"schedule-{page:02d}"
        stems.append(stem)
        files[stem + ".json"] = record(root, stem + ".json", spec, verify)
        dxf, plot, artifacts = draw(root, stem, spec, bar, [], verify, layers=FRAME_LAYERS)
        files.update(artifacts)
        sheets.append(dict(sheet=page, stem=stem, notes=notes, drawing=dxf, pdf=plot))
    details = _details(root, model, schedule, register, verify, files, stems)
    if len(stems) != schedule["sheets"]["total"]:
        raise ValueError("Sheet register and drawing set differ")
    csv = []
    for name, content in tables(schedule):
        files[name] = write_or_check(root, name, content, verify)
        csv.append(name)
    name = _bind(root, stems, register, verify, files)
    return dict(
        file=name,
        pages=len(stems),
        schedules=sheets,
        details=details,
        tables=csv,
        records=schedule["sheets"]["counts"],
        index_only=sum(len(s["notes"]) for s in sheets),
    )
