"""Exclusive issue JSON writes and streaming file identities."""
import json

from bsa import workspace
from bsa.source_refs import file_hash


def digest(p):
    return file_hash(p)


def save(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, allow_nan=False, indent=2)


def locate(root, path):
    """Resolve a required issue input within its recorded project root."""
    resolved = (root / path).resolve()
    if (
        not resolved.is_relative_to(root)
        or not workspace.allowed(resolved)
        or not resolved.is_file()
    ):
        raise ValueError("Missing project evidence " + path)
    return resolved
