"""Write and audit editable native sheets before assembling their linked PDF."""

from functools import partial
from math import fsum, isclose

from .. import glazing_sheets, plan_files
from ..exchange_files import record
from ..glazing_sheets import audit
from .tables import tables


def draw(root, schedule, register, register_hash, analysis, files, verify):
    identity = files["observation.json"]
    book = glazing_sheets.layout(schedule, register, identity, register_hash, analysis)
    csv = []
    for name, content in tables(schedule, book):
        files[name] = plan_files.write_or_check(root, name, content, verify)
        csv.append(name)
    entries = []
    pages = []
    links = []
    for i, view in enumerate(book.views, 1):
        spec, bar, jumps = glazing_sheets.compose(book, view)
        links.extend(jumps)
        stem = f"sheet-{i:02d}"
        files[stem + ".json"] = record(root, stem + ".json", spec, verify)
        native, plot, saved = plan_files.draw(
            root,
            stem,
            spec,
            bar,
            [],
            verify,
            layers=glazing_sheets.LAYERS,
            inspect_geometry=partial(audit.inspect, view) if view.wall else None,
        )
        files.update(saved)
        number = book.number(view.key)
        title = number + "   " + view.title
        name = stem + ".pdf"
        entries.append((title, name, files[name]))
        pages.append(
            dict(
                number=number,
                title=view.title,
                stem=stem,
                room=view.room["uid"],
                dimensions=sum(e["kind"] == "dimension" for e in spec["entities"]),
                drawing=native,
                pdf=plot,
                links=len(jumps),
            )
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
