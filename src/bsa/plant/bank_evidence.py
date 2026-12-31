"""Check shared-air records and constrain file access to the supplied issue root."""

import json
from pathlib import Path

from bsa import workspace
from bsa.issue_files import digest


def same(a, b, reason):
    if a != b:
        raise ValueError("Shared issue mismatch at " + reason)


def check_json(path, derived):
    saved = json.loads(path.read_text(encoding="utf-8-sig"))
    same(saved, json.loads(json.dumps(derived, allow_nan=False)), path.name)


def inside(root, *, evidence=None):
    root = Path(root).resolve()
    if not workspace.allowed(root) or not root.is_dir():
        raise ValueError("Use the unchanged shared project issue directory")

    def safe(path):
        if not path.resolve().is_relative_to(root) or not path.is_file():
            raise ValueError("Missing or external evidence " + path.name)
        if evidence is not None and path not in evidence:
            evidence[path] = digest(path)
        return path

    return root, safe
