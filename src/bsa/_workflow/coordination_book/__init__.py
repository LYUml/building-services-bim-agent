"""Issue or replay a separate drawing set from a completed combined IFC survey."""

from functools import partial
from math import fsum
from pathlib import Path

from bsa.coordination_sheets import audit

from bsa import coordination_sheets as sheets
from bsa import exchange_files as files
from bsa import linked_sheets, plan_files
from bsa.roomair.installation.service import findings
from bsa.roomair.products import samsung_data

from . import schedules, source


def _views(book):
    for view in book.views:
        inspector = partial(audit.inspect, book.level) if view.kind in ("floor", "supply") else None
        yield ("sheet-" + view.key, book.number(view), view.title, sheets.compose(book, view), inspector)


def _prepare(data, out, *, sheet, solids, verify):
    src = Path(data).resolve()
    root = files.directory(out, verify)
    if root.is_relative_to(src) or src.is_relative_to(root):
        raise ValueError("Use separate source and drawing folders")
    origin = source.reopen(src, solids=solids)
    level = origin.level
    register, digest = plan_files.read_register(sheet, level.model.frame, default="M")
    book = sheets.book(level, register, origin.hashes["combined.ifc"])
    if not verify:
        root.mkdir(parents=True, exist_ok=False)
    hashes = {}
    for name, blob in schedules.tables(book):
        hashes[name] = files.write_or_check(root, name, blob, verify, label="coordination register")
    issue = linked_sheets.issue(
        root,
        register.drawing_no + " - Combined air services",
        _views(book),
        layers=sheets.LAYERS,
        files=hashes,
        verify=verify,
    )
    access = findings(level.access)
    summary = dict(
        schema="bsa.coordination-book/1",
        frame=level.model.frame,
        floor=level.floor,
        source_sha256=origin.hashes["coordination.json"],
        ifc_sha256=origin.hashes["combined.ifc"],
        register_sha256=digest,
        status=level.status,
        counts=origin.report["counts"],
        pages=issue["pages"],
        links=issue["links"],
        drawing=issue["file"],
        outer_reservation_m=level.outer_m,
        required_gap_m=level.clearance_m,
        minimum_gap_m=level.nearest["gap_m"],
        cross_system_pairs=len(level.gaps),
        supply_straights_m=fsum(item.length_m for item in level.runs),
        outdoor_air_l_s=fsum(row["flow_l_s"] for row in level.deliveries.values()),
        solid_check=origin.solids,
        service_access=access,
        failures=list(level.failures),
        design_accepted=False,
        wall_openings_cut=False,
        construction_approved=False,
        scope="Single-storey IFC coordination only. No new annual or optimization assessment. No field or fabrication acceptance.",
    )
    if source.inventory(src) != origin.hashes or plan_files.read_register(
        sheet, level.model.frame, default="M"
    ) != (register, digest):
        raise ValueError("Source package or sheet register changed during plotting")
    full = dict(
        summary,
        source_files=origin.hashes,
        proofs=issue["sheets"],
        files=hashes,
        clearance=level.nearest,
        panels=level.access,
        openings=level.crossings,
        access_reference=samsung_data.INSTALL if any(level.access.values()) else None,
        limitations=origin.report["limitations"],
    )
    files.record(root, "review.json", full, verify)
    if {p.name for p in root.iterdir()} != {*hashes, "review.json"}:
        raise ValueError("Unexpected coordination book files")
    return dict(summary, replayed=verify, files=len(hashes) + 1)


def run(source, out, *, sheet=None, solids=False):
    return _prepare(source, out, sheet=sheet, solids=solids, verify=False)


def verify(source, run_dir, *, sheet=None, solids=False):
    return _prepare(source, run_dir, sheet=sheet, solids=solids, verify=True)
