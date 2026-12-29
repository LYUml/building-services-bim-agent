"""Write or independently replay single drawings and their combined A3 proof."""

from io import BytesIO

from .exchange_files import artifact, record
from .source_refs import file_hash


def draw(root, stem, spec, bar, placements, verify, *, layers):
    import ezdxf

    from . import drawing_document
    from .sheet_templates import cad as paperspace
    from .sheet_templates import pdf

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
    native["paper_space"] = paperspace.inspect(saved, spec["sheet"])
    plot = pdf.inspect(proof, bar, spec, placements)
    return native, plot, {(stem + ".dxf"): file_hash(cad), (stem + ".pdf"): file_hash(proof)}


def _content(root, name, data, verify):
    if verify:
        path = artifact(root, name)
        if data != path.read_bytes():
            raise ValueError("Regenerated drawing set differs at " + name)
    else:
        path = root / name
        with path.open("xb") as stream:
            stream.write(data)
    return file_hash(path)


def _bind(root, stems, register, verify, files):
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    writer.add_metadata(
        {
            "/Title": register.drawing_no + " - Air distribution and schedules",
            "/Author": "Building Services Agent",
        }
    )
    for i, stem in enumerate(stems):
        source = artifact(root, stem + ".pdf")
        if file_hash(source) != files[stem + ".pdf"]:
            raise ValueError("Sheet changed during PDF assembly")
        reader = PdfReader(source)
        if len(reader.pages) != 1:
            raise ValueError("Expected a single sheet")
        writer.add_page(reader.pages[0])
        title = {
            "plan": "Air distribution plan",
            "schedule": "Air and space schedules",
            "detail": "Duct layout detail",
        }[stem.split("-")[0]]
        writer.add_outline_item(f"{i + 1}   {title}", i)
    stream = BytesIO()
    writer.write(stream)
    name = "drawings.pdf"
    files[name] = _content(root, name, stream.getvalue(), verify)
    saved = PdfReader(artifact(root, name))
    if len(saved.pages) != len(stems):
        raise ValueError("Incomplete drawing set")
    for stem, page in zip(stems, saved.pages, strict=True):
        source = PdfReader(artifact(root, stem + ".pdf")).pages[0]
        if (
            source.mediabox != page.mediabox
            or source.get_contents().get_data() != page.get_contents().get_data()
            or source.extract_text() != page.extract_text()
        ):
            raise ValueError("PDF assembly changed printed content on " + stem)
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
        files[name] = _content(root, name, content, verify)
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
