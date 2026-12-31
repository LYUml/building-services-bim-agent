"""Exclusive issue JSON writes and streaming file identities."""
import json

from bsa.source_refs import file_hash


def digest(p):
    return file_hash(p)


def save(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, allow_nan=False, indent=2)
