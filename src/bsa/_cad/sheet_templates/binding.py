"""Join verified single-page drawings with local navigation and compare the printed content."""

from dataclasses import dataclass
from io import BytesIO
from math import dist

PT = 72 / 25.4


@dataclass(frozen=True, slots=True)
class Jump:
    """Zero-based page references, lower-left paper rectangle in millimetres."""

    page: int
    target: int
    area: tuple


def _add(writer, links):
    from pypdf.annotations import Link

    n = len(writer.pages)
    for link in links:
        if not (0 <= link.page < n and 0 <= link.target < n and link.page != link.target):
            raise ValueError("Invalid drawing cross-reference")
        box = writer.pages[link.page].mediabox
        x, y, u, v = rect = tuple(t * PT for t in link.area)
        if not (box.left <= x < u <= box.right and box.bottom <= y < v <= box.top):
            raise ValueError("Drawing link outside paper")
        writer.add_annotation(link.page, Link(rect=rect, target_page_index=link.target, border=(0, 0, 0)))


def join(title, pages, links=()):
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    writer.add_metadata({"/Title": title, "/Author": "Building Services Agent"})
    for i, (name, path) in enumerate(pages):
        reader = PdfReader(path)
        if len(reader.pages) != 1 or reader.pages[0].annotations:
            raise ValueError("Expected a single sheet without annotations")
        writer.add_page(reader.pages[0])
        writer.add_outline_item(name, i)
    if links:
        _add(writer, links)
    stream = BytesIO()
    writer.write(stream)
    return stream.getvalue()


def inspect(path, pages, links=()):
    from pypdf import PdfReader

    saved = PdfReader(path)
    if len(saved.pages) != len(pages) or len(saved.outline) != len(pages):
        raise ValueError("Incomplete drawing set")
    refs = {p.indirect_reference.idnum: i for i, p in enumerate(saved.pages)}
    for i, ((name, source), page, bookmark) in enumerate(zip(pages, saved.pages, saved.outline, strict=True)):
        original = PdfReader(source).pages[0]
        if (
            name != bookmark.title
            or saved.get_destination_page_number(bookmark) != i
            or original.mediabox != page.mediabox
            or original.cropbox != page.cropbox
            or original.rotation != page.rotation
            or original.user_unit != page.user_unit
            or original.get_contents().get_data() != page.get_contents().get_data()
            or original.extract_text() != page.extract_text()
        ):
            raise ValueError("PDF assembly changed printed content or bookmark on " + name)
        expected = [link for link in links if link.page == i]
        actual = page.annotations or ()
        if len(expected) != len(actual):
            raise ValueError("Drawing link count differs on " + name)
        for link, ref in zip(expected, actual, strict=True):
            item = ref.get_object()
            if (
                item.get("/Subtype") != "/Link"
                or "/A" in item
                or refs.get(item["/Dest"][0].idnum) != link.target
                or dist(link.area, [float(t) / PT for t in item["/Rect"]]) > 0.01
            ):
                raise ValueError("Wrong drawing cross-reference on " + name)
