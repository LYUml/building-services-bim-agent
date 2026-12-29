"""Unrounded, spreadsheet-safe table output for drawing schedules."""

import csv
from io import StringIO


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
        writer.writerow([_cell(row.get(field)) for field in headers])
    return buffer.getvalue().encode("utf-8-sig")
