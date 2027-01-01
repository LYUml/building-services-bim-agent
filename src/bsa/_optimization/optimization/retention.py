"""Retire redundant native files only for completed, unissued simulation jobs."""

import os
import re

from ..work_area import _plain


def _candidate(root, uid):
    if not re.fullmatch(r"[CE][0-9]{5,}", uid):
        raise ValueError("Invalid simulation job identifier")
    folder = root / uid
    if folder.exists():
        _plain(folder)
    return folder


def _annual(folder):
    if (folder / "eplusout.sql").is_file() and (folder / "evidence.json").is_file():
        from ..annual_evaluator.evidence import ARTIFACTS

        ARTIFACTS.retire_native(folder)


def shared(root, jobs, issued):
    keep = set(issued)
    if not keep or os.environ.get("BSA_KEEP_ENERGY_RAW") == "1":
        return
    for job in jobs:
        if job not in keep:
            _annual(_candidate(root / "annual", job))


def finalize(root, result, mapping):
    if not result["selected_id"] or os.environ.get("BSA_KEEP_ENERGY_RAW") == "1":
        return
    keep = {result["baseline_id"], result["selected_id"]}
    if mapping:
        shared(root, mapping["annual"], (mapping["assignments"][k]["annual"] for k in keep))
        return
    for row in result["candidates"]:
        if row["id"] in keep:
            continue
        folder = _candidate(root, row["id"])
        if (folder / "base/eplusout.sql").is_file() and (folder / "evidence.json").is_file():
            from bsa.roomair.optimization.replay import ARTIFACTS

            ARTIFACTS.retire_native(folder)
        else:
            _annual(folder)
            _annual(folder / "annual")
