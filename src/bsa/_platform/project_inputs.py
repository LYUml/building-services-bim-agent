"""Project input checks shared by engineering calculations and workflow intake."""

from pathlib import Path
import re


class ProjectError(ValueError):
    """An input violates a project requirement."""


def parse_json(text, *, duplicate_prefix="Duplicate JSON field: "):
    """Read JSON without silently replacing keys or accepting nonfinite numbers."""
    import json
    from math import isfinite

    def distinct(pairs):
        data = {}
        for key, value in pairs:
            if key in data:
                raise ValueError(duplicate_prefix + key)
            data[key] = value
        return data

    def reject(token):
        raise ValueError(f"Nonfinite JSON number: {token}")

    def finite_float(token):
        # Valid exponent syntax may still overflow the native float.
        value = float(token)
        if not isfinite(value):
            reject(token)
        return value

    return json.loads(text, object_pairs_hook=distinct, parse_constant=reject, parse_float=finite_float)


def load_json(path, *, duplicate_prefix="Duplicate JSON field: "):
    return parse_json(Path(path).read_text(encoding="utf-8-sig"), duplicate_prefix=duplicate_prefix)


def same_json(left, right):
    """Compare finite evidence values without equating true with 1 or false with 0."""
    import json

    def canonical(value):
        return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))

    return canonical(left) == canonical(right)


def dump_json(path, data):
    """Write one new UTF-8 evidence file with stable key order and LF endings."""
    import json

    with Path(path).open("x", encoding="utf8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
        stream.write("\n")


def local_path(root, value):
    if not isinstance(value, str) or Path(value).is_absolute():
        raise ProjectError("plan inputs must use relative paths")
    path = (root / value).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ProjectError(f"invalid input path: {value}")
    return path


def relative_file(root, name):
    """Resolve a recorded artifact inside the audited evidence folder."""
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise ProjectError("relative evidence path required")
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ProjectError("evidence path missing or outside run")
    return path


def pointer(value, path):
    if not isinstance(path, str) or not path.startswith("/"):
        raise ProjectError("explicit JSON pointer required")
    for token in path[1:].split("/"):
        if re.search(r"~(?![01])", token):
            raise ProjectError("invalid JSON pointer escape")
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            if re.fullmatch(r"0|[1-9][0-9]*", token) is None:
                raise ProjectError("invalid JSON array pointer")
            value = value[int(token)]
        else:
            value = value[token]
    return value
