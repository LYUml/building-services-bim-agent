"""Coordinate unrounded registers, service side evidence and sheet references."""

from bsa.coordination_sheets.common import sheet_number
from bsa.schedule_csv import csv_table


def ducts(book):
    level = book.level
    for i, e in enumerate(level.runs):
        ends = {p.direction: p for p in e.ports}
        a, b = e.axis_m
        yield dict(
            segment=e.uid,
            feed=ends["in"].system,
            upstream=ends["in"].peers[0][0],
            downstream=ends["out"].peers[0][0],
            length_m=e.length_m,
            bore_m=ends["in"].size_m[0],
            reservation_m=level.outer_m,
            flow_l_s=e.flow_l_s,
            start_x_m=a[0],
            start_y_m=a[1],
            start_z_m=a[2],
            end_x_m=b[0],
            end_y_m=b[1],
            end_z_m=b[2],
            plan=sheet_number(book, "102"),
            register=sheet_number(book, str(201 + i // 15)),
            proposed_openings=" ".join(
                sheet_number(book, str(j + 301))
                for j, item in enumerate(level.crossings)
                if item["duct"] == e.uid
            ),
        )


def access(book):
    for view in book.views:
        if view.kind != "access":
            continue
        zone = view.zone
        unit = book.level.circuits[zone]
        profile = book.level.access[zone]
        for side in ("left", "right"):
            for panel in ("A", "B"):
                item = profile["scenarios"][side][panel] if profile else None
                yield dict(
                    zone=zone,
                    hand=side,
                    panel=panel,
                    indoor=unit["indoor"],
                    mark=unit["supply"]["source"],
                    assessed=bool(profile),
                    area_m2=item["area_m2"] if item else None,
                    room_edge_mm=item["minimum_edge_mm"] if item else None,
                    inside_room=item["inside_room"] if item else None,
                    overlaps=" ".join(item["overlaps"]) if item else None,
                    result=("clear" if item["clear_in_model"] else "hold") if item else "unknown",
                    hand_confirmed=False,
                    sheet=book.number(view),
                )


def tables(book):
    for key, make in (("ducts.csv", ducts), ("access.csv", access)):
        rows = list(make(book))
        yield key, csv_table(tuple(rows[0]), rows)
