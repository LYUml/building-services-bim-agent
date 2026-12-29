"""CSV projections of schedule.json for review. Do not round values to paper precision."""

import csv
from io import StringIO

INLETS = (
    "ref",
    "grid",
    "uid",
    "mark",
    "role",
    "service",
    "port",
    "port_count",
    "direction",
    "section",
    "diameter_m",
    "width_m",
    "height_m",
    "x_m",
    "y_m",
    "z_m",
    "measured_length_m",
    "area_m2",
    "flow_l_s",
    "detail",
    "peer_uid",
    "peer_port",
    "peer_flow_l_s",
    "velocity_m_s",
    "withheld",
)
POINTS = (
    "ref",
    "grid",
    "uid",
    "mark",
    "x_m",
    "y_m",
    "z_m",
    "room",
    "location",
    "soffit",
    "duty_note",
    "flow_l_s",
    "target_l_s",
    "status",
)


def _values(row):
    values = dict(row)
    if row.get("origin_m"):
        values.update(zip(("x_m", "y_m", "z_m"), row["origin_m"], strict=True))
    if row.get("peer"):
        values.update(zip(("peer_uid", "peer_port"), row["peer"], strict=True))
    if row.get("size_m"):
        keys = ("diameter_m",) if row["section"] == "round" else ("width_m", "height_m")
        values.update(zip(keys, row["size_m"], strict=True))
    return values


def _cell(value):
    # Keep numeric cells numeric. User-supplied identifiers are inert on spreadsheet import.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
        return "'" + value
    return value


def csv_table(headers, rows):
    buffer = StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in rows:
        values = _values(row)
        writer.writerow([_cell(values.get(field)) for field in headers])
    return buffer.getvalue().encode("utf-8-sig")


def tables(schedule):
    for name, fields, key in (
        ("duct-inlets.csv", INLETS, "inlets"),
        ("terminal-points.csv", POINTS, "terminals"),
    ):
        if schedule[key]:
            yield name, csv_table(fields, schedule[key])
