"""Save independent A3 sheets and bind the verified plots into a linked set."""

from . import plan_files
from .exchange_files import record


def issue(root, title, layouts, *, layers, files, verify):
    entries, links, records = [], [], []
    for stem, number, caption, content, inspect in layouts:
        spec, bar, jumps = content
        links.extend(jumps)
        name = stem + ".json"
        if name in files:
            raise ValueError("Duplicate sheet name " + stem)
        files[name] = record(root, name, spec, verify)
        drawing, plot, saved = plan_files.draw(
            root, stem, spec, bar, [], verify, layers=layers, inspect_geometry=inspect
        )
        files.update(saved)
        pdf = stem + ".pdf"
        entries.append((number + "   " + caption, pdf, files[pdf]))
        records.append(dict(number=number, stem=stem, drawing=drawing, pdf=plot, links=len(jumps)))
    name, digest = plan_files.bind(root, title, entries, verify, links=links)
    files[name] = digest
    return dict(file=name, pages=len(entries), sheets=records, links=len(links))
