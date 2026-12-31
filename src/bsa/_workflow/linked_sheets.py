"""Save independent A3 sheets and bind the verified plots into a linked set."""

from . import plan_files
from .exchange_files import record


def plot(root, layouts, *, layers, files, verify):
    """Reopen each sheet before any whole-set checks or PDF assembly."""
    entries, links, records = [], [], []
    for stem, number, caption, (spec, bar, jumps), inspect in layouts:
        links.extend(jumps)
        name = stem + ".json"
        if name in files:
            raise ValueError("Duplicate sheet name " + stem)
        files[name] = record(root, name, spec, verify)
        drawing, proof, saved = plan_files.draw(
            root, stem, spec, bar, [], verify, layers=layers, inspect_geometry=inspect
        )
        files.update(saved)
        pdf = stem + ".pdf"
        entries.append((number + "   " + caption, pdf, files[pdf]))
        records.append(dict(number=number, stem=stem, drawing=drawing, pdf=proof, links=len(jumps)))
    if verify:
        # Other workflows may own additional files in the same project.
        for path in root.glob("sheet-*"):
            if path.name in files or not path.stem.removeprefix("sheet-").isdigit():
                continue
            if path.suffix.lower() in (".json", ".dxf", ".pdf") and path.is_file():
                raise ValueError("Unexpected drawing sheet: " + path.name)
    return entries, links, records


def issue(root, title, layouts, *, layers, files, verify):
    entries, links, records = plot(root, layouts, layers=layers, files=files, verify=verify)
    name, digest = plan_files.bind(root, title, entries, verify, links=links)
    files[name] = digest
    return dict(file=name, pages=len(entries), sheets=records, links=len(links))
