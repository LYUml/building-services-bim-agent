"""Common optimizer artifact inventory and stable comparison summaries."""

import json
from stat import FILE_ATTRIBUTE_REPARSE_POINT

from ..source_refs import file_hash


def _manifest(root):
    hashes = {}

    def walk(folder):
        for path in folder.iterdir():
            if path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("Linked optimization artifact")
            if path.is_dir():
                walk(path)
            elif not path.is_file():
                raise ValueError("Expected regular study artifact")
            elif path != root / "manifest.json":
                hashes[path.relative_to(root).as_posix()] = file_hash(path)

    walk(root)
    return hashes


def _same(actual, expected, label):
    def canonical(obj):
        return json.dumps(obj, allow_nan=False, sort_keys=True)

    if canonical(actual) != canonical(expected):
        raise ValueError(f"Changed optimization {label}")


def _summary(result, replayed):
    keys = ("space_size", "evaluated_count", "search_complete", "stop", "feasible_count",
            "baseline_id", "selected_id", "selected_minus_baseline", "units", "design_accepted")
    chosen = next((r for r in result["candidates"] if r["id"] == result["selected_id"]), None)
    return dict(
        **{k: result[k] for k in keys}, pareto_count=len(result["pareto_ids"]),
        selection=chosen, baseline=result["candidates"][0], recalculated_count=replayed,
        front_scope="finite_catalogue" if result["search_complete"] else "evaluated_candidates_only",
        report="report.html", ledger="search.json",
    )
