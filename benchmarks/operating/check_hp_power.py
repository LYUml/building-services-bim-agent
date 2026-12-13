"""Read only the pinned, public HPT 63 workbook member. No macros or links run."""

import argparse
from collections import Counter
import hashlib
import io
import json
from math import isfinite
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from bsa.split_system.sound import dbsum

WORKBOOK = "Database CETIAT-AIT-EMPA-IBP 2026.oct.16.xlsm"
HASH = "6dca1bfb9905376145f2149c9dbdb9b3eb82e3ae9ae2666eb4f8a106b6e6f1d9"
SOURCE = "https://heatpumpingtechnologies.org/project63/database/"


def read(source):
    if source.suffix.lower() == ".zip":
        with ZipFile(source) as archive:
            item = archive.getinfo("IEA-HPT-Annex63-database-download/" + WORKBOOK)
            if item.file_size > 5_000_000:
                raise ValueError("Unexpected workbook size")
            data = archive.read(item)
    else:
        data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != HASH:
        raise ValueError("Check HPT 63 workbook edition")
    with ZipFile(io.BytesIO(data)) as db:

        def xml(name):
            return ET.fromstring(db.read("xl/" + name + ".xml"))

        strings = [
            "".join(t.text or "" for t in s.iterfind(".//{*}t"))
            for s in xml("sharedStrings")
        ]
        table = {}
        for row in xml("worksheets/sheet2").iterfind(".//{*}row"):
            values = {}
            for cell in row.iterfind("{*}c"):
                value = cell.findtext("{*}v")
                if value is not None and value != "":
                    name = cell.get("r").rstrip("0123456789")
                    values[name] = (
                        strings[int(value)] if cell.get("t") == "s" else value
                    )
            if values:
                table[int(row.get("r"))] = values
    if table[7]["AE"] != "Overall dB(A)" or table[7]["AZ"] != "Lw at 10000 Hz":
        raise ValueError("Unexpected spectral columns")
    return table


def compare(data):
    cols = ["A" + chr(c) for c in range(ord("F"), ord("Z") + 1)]
    blocks = [i for i in sorted(data) if i > 8 and data[i].get("Z") == "Overall"]
    if blocks != list(range(9, 303, 6)):
        raise ValueError("Unexpected operating point layout")
    lengths = Counter()
    face_alerts = {}
    spectral_alerts = {}
    low_entries = []
    for top in blocks:
        block = data[top]
        if "A" not in block or "G" not in block:
            raise ValueError("Record missing identity or method")
        surfaces = []
        for i in range(top, top + 6):
            r = data[i]
            if (r.get("Z") == "Overall") != (i == top) or not r.get("AB"):
                raise ValueError("Missing or misplaced surface")
            channels = [k for k in cols if k in r]
            if channels not in (cols[:19], cols):
                raise ValueError("Unexpected missing band")
            raw = [float(r[t]) for t in channels]
            weights = [float(data[1][t]) for t in channels]
            declared = float(r["AE"])
            if not all(map(isfinite, [declared, *weights, *raw])):
                raise ValueError("Nonfinite acoustic level")
            if min(raw) < -50:
                low_entries.append(i)
            delta = (
                float(dbsum([x + y for x, y in zip(raw, weights, strict=True)]))
                - declared
            )
            lengths[len(channels)] += 1
            if abs(delta) > 0.1:
                spectral_alerts[str(i)] = round(delta, 5)
            if i != top:
                surfaces.append(declared)
        error = float(dbsum(surfaces)) - float(block["AE"])
        if abs(error) > 0.1:
            face_alerts[str(top)] = round(error, 5)
    return dict(
        source=SOURCE,
        workbook=WORKBOOK,
        sha256=HASH,
        records=len(blocks),
        rows_100_to_6300_hz=lengths[19],
        rows_100_to_10000_hz=lengths[21],
        rows_below_minus_50_db=len(low_entries),
        screen_db=0.1,
        spectrum_minus_stated_db_by_row=spectral_alerts,
        five_faces_minus_overall_db_by_row=face_alerts,
        eligible_for_equipment_transfer=False,
        site_verified=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(read(args.database)), indent=2, allow_nan=False))
