"""Resolve receipts and verify expanded trial inputs inside the active study."""

from bsa import workspace
from bsa.issue_files import digest
from bsa.project_inputs import load_json


def load(path, root):
    if (
        not path.resolve().is_relative_to(root.resolve())
        or not workspace.allowed(path)
        or not path.is_file()
    ):
        raise ValueError("Missing control evidence")
    return load_json(path)


def read_inputs(folder, case, root, epw_hash):
    files = [folder / "model.idf", folder / "climate.epw"]
    if not all(
        p.is_file()
        and workspace.allowed(p)
        and p.resolve().is_relative_to(root.resolve())
        for p in files
    ) or [digest(p) for p in files] != [case["idf_sha256"], epw_hash]:
        raise ValueError("Changed radiant trial inputs")
    return files[0].read_text(encoding="ascii"), files[1]
