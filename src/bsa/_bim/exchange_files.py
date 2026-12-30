"""Local artifacts shared by exchange workflows and independent review replay."""

import json
from pathlib import Path

from . import workspace
from .readback.codec import dump_json, load_json
from .source_refs import file_hash


def directory(root, verify):
    root = Path(root).resolve()
    if verify:
        if not workspace.allowed(root) or not root.is_dir():
            raise ValueError("Select a saved model exchange directory")
    elif not workspace.intake_output(root) or root.exists():
        raise ValueError("Select a fresh output directory under runs or the selected project")

    return root


def artifact(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Missing or external model exchange artifact: " + name)
    return path


def record(root, name, data, verify):
    if verify:
        path = artifact(root, name)

        def canonical(content):
            return json.dumps(
                content, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
            )

        if canonical(load_json(path)) != canonical(data):
            raise ValueError("Model exchange replay differs: " + name)
    else:
        path = root / name
        dump_json(path, data)
    return file_hash(path)


def write_or_check(root, name, data, verify, *, label="model exchange"):
    if verify:
        path = artifact(root, name)
        if data != path.read_bytes():
            raise ValueError(f"Regenerated {label} differs at " + name)
    else:
        path = root / name
        with path.open("xb") as stream:
            stream.write(data)
    return file_hash(path)
