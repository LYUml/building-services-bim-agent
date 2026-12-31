"""Project input checks shared by engineering calculations and workflow intake."""

from pathlib import Path


class ProjectError(ValueError):
    """An input violates a project requirement."""


def local_path(root, value):
    if not isinstance(value, str) or Path(value).is_absolute():
        raise ProjectError("plan inputs must use relative paths")
    path = (root / value).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ProjectError(f"invalid input path: {value}")
    return path
