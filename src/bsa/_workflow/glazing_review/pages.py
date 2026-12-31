"""Write and audit editable native sheets before assembling their linked PDF."""

from functools import partial
from math import fsum, isclose

from .. import glazing_sheets as sheets
from .. import linked_sheets, plan_files
from ..glazing_sheets import audit
from .tables import tables


def _views(book):
    for i, view in enumerate(book.views, 1):
        inspector = partial(audit.inspect, view) if view.wall else None
        yield f"sheet-{i:02d}", book.number(view.key), view.title, sheets.compose(book, view), inspector


def draw(root, schedule, register, register_hash, analysis, files, verify):
    identity = files["observation.json"]
    book = sheets.layout(schedule, register, identity, register_hash, analysis)
    csv = []
    for name, content in tables(schedule, book):
        files[name] = plan_files.write_or_check(root, name, content, verify)
        csv.append(name)
    entries, links, pages = linked_sheets.plot(root, _views(book), layers=sheets.LAYERS, files=files, verify=verify)
    for page, view in zip(pages, book.views, strict=True):
        page.update(
            title=view.title,
            room=view.room["uid"],
            dimensions=page["drawing"]["entity_types"].get("DIMENSION", 0),
        )
    net = fsum(page["drawing"]["geometry"]["net_m2"] for page in pages if "geometry" in page["drawing"])
    if not isclose(net, schedule["net_glass_m2"], abs_tol=1e-8, rel_tol=1e-9):
        raise ValueError("Total net glass in the saved DXFs differs from the model")
    title = register.drawing_no + " - Net glazing and room review"
    name, digest = plan_files.bind(root, title, entries, verify, links=links)
    files[name] = digest
    return dict(
        file=name,
        dxf_net_glass_m2=net,
        pages=len(pages),
        links=len(links),
        sheets=pages,
        tables=csv,
        dimensions=sum(p["dimensions"] for p in pages),
    )
