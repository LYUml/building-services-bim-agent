"""Optional checked drawing book. Floor drawings remain intact and independently replayable."""

from dataclasses import asdict
from math import ceil

from bsa.dwelling_sheets import navigation
from bsa.exchange_files import artifact, record
from bsa.model_schedules.exports import csv_table
from bsa.source_refs import file_hash

from bsa import dwelling_sheets as sheets
from bsa import plan_files

from .references import SheetRef, resolve


def _plot(root, stem, content, number, page, verify, files, checks):
    spec, bar = content
    key = "book/" + stem
    files[key + ".json"] = record(root, key + ".json", spec, verify)
    drawing, plot, hashes = plan_files.draw(root, key, spec, bar, [], verify, layers=sheets.LAYERS)
    files.update(hashes)
    checks[key] = dict(dxf=drawing, pdf=plot)
    return SheetRef(number, page, spec["sheet"]["title"], key + ".pdf", hashes[key + ".pdf"])


def _schedule_pages(root, rooms, summary, brief, verify, files, checks, schedule_file):
    n = sheets.schedules.ROWS
    count = ceil(len(rooms) / n)
    equipment, stem = {
        "loads.json": (sheets.sizing, "sizing"),
        "performance.json": (sheets.selection, "equipment"),
    }[schedule_file]
    for template, name, basis in (
        (equipment, stem, schedule_file),
        (sheets.installation, "installation", "installation.json"),
    ):
        identity = file_hash(artifact(root, basis))
        for i in range(count):
            data = sheets.schedules.compose(
                template, rooms[i * n : (i + 1) * n], summary, brief, identity, page=i + 1, pages=count
            )
            yield _plot(root, f"{name}-{i + 1:02d}", data, template.NUMBER, i + 1, verify, files, checks)


def _access(room, positions):
    if not room.access_no:
        return {}
    inst = room.installation
    guard = inst["guard"]
    panels = inst["access"]["scenarios"]

    def edge(side):
        group = panels[side].values()
        if all(v["inside_room"] for v in group):
            return min(v["minimum_edge_mm"] for v in group)
        return None

    return dict(
        access_drawing=room.access_no,
        access_pdf_page=positions[room.access_no, 1] + 1,
        minimum_duct_each_mm=guard["minimum_each_mm"],
        shorter_duct_margin_mm=guard["minimum_run_margin_mm"],
        centred_base_margin_mm=guard["centred_base_margin_mm"],
        opening_left_edge_mm=edge("left"),
        opening_right_edge_mm=edge("right"),
        model_both_hands_clear=inst["access"]["both_hands_clear"],
        hand_confirmed=inst["access"]["hand_confirmed"],
        additional_k_at_limit=inst["pressure_budget"]["additional_k_at_limit"],
    )


def _room(r, i, positions):
    inst = r.installation
    m = inst["mounting"]
    case = inst["casing"] or {}
    outlet = inst["diffuser"] or {}
    fan = inst["fan"] or {}
    c = r.checks
    page = i // sheets.schedules.ROWS + 1
    details = " / ".join(map(str, r.details))
    return dict(
        **r.performance,
        plan_drawing=r.plan.drawing_no,
        detail_sheets=details,
        section_drawing=r.section_no,
        equipment_pdf_page=positions[sheets.selection.NUMBER, page] + 1,
        installation_pdf_page=positions[sheets.installation.NUMBER, page] + 1,
        floor_pdf_page=positions[r.plan.drawing_no, 1] + 1,
        section_pdf_page=positions[r.section_no, 1] + 1,
        unit=m["unit"],
        supply=c["supply"]["end"],
        return_air=c["return_air"]["source"],
        model_east_m=r.view["origin_m"][0],
        model_north_m=r.view["origin_m"][1],
        model_axis_z_m=r.view["axis_z_m"],
        model_floor_z_m=r.view["floor_m"],
        station_azimuth_deg=r.view["azimuth_deg"],
        model_chord_m=r.view["chord_m"],
        measured_supply_duct_m=c["supply"]["length_m"],
        measured_return_duct_m=c["return_air"]["length_m"],
        measured_path_pa=c["pressure"]["external_pa"],
        measured_spare_pa=c["pressure"]["spare_pa"],
        h_tap_pa=fan.get("available_pa"),
        upper_base_mm=m.get("upper_bound_mm"),
        upper_base_margin_mm=m.get("margin_mm"),
        centred_base_mm=m.get("centred_base_mm"),
        catalogue_minimum_soffit_mm=case.get("minimum_soffit_mm"),
        assumed_open_free_mm=outlet.get("open_clear_mm"),
        assumed_free_margin_mm=outlet.get("open_free_margin_mm"),
        held_any_target=r.held,
        decision_disagreement=r.disagreement,
        selected_holds=" | ".join(inst["holds"]),
        selected_reviews=" | ".join(inst["review"]),
        circuit_failures=" | ".join(c["failures"]),
        field_verified=False,
        **_access(r, positions),
    )


def compose(root, study, summary, readings, placements, verify):
    rooms, plans = resolve(root, study.records, summary["floors"], readings, placements)
    if not verify:
        (root / "book").mkdir()
    files = {}
    checks = {}
    pages = list(
        _schedule_pages(root, rooms, summary, study.brief, verify, files, checks, study.schedule_file)
    )
    pages.extend(plans)
    for i, r in enumerate(rooms, 1):
        data = sheets.section.compose(r)
        pages.append(_plot(root, f"section-{i:03d}", data, r.section_no, 1, verify, files, checks))
    openings = [r for r in rooms if r.access_no]
    if openings and len(openings) != len(rooms):
        raise ValueError("Use a consistent inspection panel study for the book")
    for i, r in enumerate(openings, 1):
        data = sheets.access.compose(r)
        pages.append(_plot(root, f"access-{i:03d}", data, r.access_no, 1, verify, files, checks))
    positions = {(p.number, p.page): i for i, p in enumerate(pages)}
    if len(positions) != len(pages):
        raise ValueError("Duplicate drawing sheet")
    links = list(navigation.links(rooms, positions, summary))
    entries = [p.entry() for p in pages]
    name, digest = plan_files.bind(
        root, "Residential air distribution - coordination", entries, verify, links=links
    )
    files[name] = digest
    rows = [_room(r, i, positions) for i, r in enumerate(rooms)]
    table = "book/rooms.csv"
    files[table] = plan_files.write_or_check(root, table, csv_table(list(rows[0]), rows), verify)
    index = "book/index.json"
    result = dict(
        file=name,
        index=index,
        rooms_csv=table,
        pages=len(pages),
        sections=len(rooms),
        schedules=len(pages) - len(plans) - len(rooms) - len(openings),
        **(dict(access_plans=len(openings)) if openings else {}),
        floor_pages=len(plans),
        links=len(links),
        construction_approved=False,
    )
    content = dict(
        schema="bsa.dwelling-book/1",
        summary=result,
        pages=[dict(position=i, **asdict(p)) for i, p in enumerate(pages, 1)],
        references=[dict(page=l.page + 1, target=l.target + 1, rectangle_mm=list(l.area)) for l in links],
        checks=checks,
        files=files,
    )
    record(root, index, content, verify)
    return result, [*files, index]
