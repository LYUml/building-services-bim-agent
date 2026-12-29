"""Compare saved inputs to a clean build without executing any saved model."""

import json
import re

from ..readback.codec import load_json
from ..source_refs import file_hash

_HANDLE = re.compile(r"\{[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\}")


def osm(text):
    # Preserve every reference, including repeats. Fresh OpenStudio handles are random.
    handles = {}
    return _HANDLE.sub(lambda m: "{" + str(handles.setdefault(m[0], len(handles))) + "}", text)


def _geometry(folder):
    saved = load_json(folder / "geometry.json")
    # The three native object inventories are unordered. Coordinates, constructions,
    # schedule rows and polygon loops keep their original order.
    for group, key in (
        ("operation_audit", "records"),
        ("hvac_audit", "records"),
        ("material_audit", "surfaces"),
    ):
        if group in saved:
            saved[group][key].sort(key=lambda row: json.dumps(row, sort_keys=True))
    return json.dumps(saved, allow_nan=False, sort_keys=True)


def compare_inputs(root, job):
    if _geometry(root) != _geometry(job):
        raise ValueError("Annual geometry differs from a clean build")
    if file_hash(root / "model.idf") != file_hash(job / "model.idf"):
        raise ValueError("Annual IDF differs from a clean build")
    if osm((root / "model.osm").read_text(encoding="utf8")) != osm(
        (job / "model.osm").read_text(encoding="utf8")
    ):
        raise ValueError("Annual OSM differs from a clean build")
