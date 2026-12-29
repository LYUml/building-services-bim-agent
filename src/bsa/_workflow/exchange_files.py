"""Local artifacts shared by exchange workflows and independent review replay."""

import json

from .readback.codec import dump_json, load_json
from .source_refs import file_hash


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
