"""Read-only checks of terminal attribution. Never guess a served room from proximity."""
from collections import Counter
from pathlib import Path

from . import cases
from .case_exceptions import exceptions as exceptions, native_exceptions as native_exceptions
from .case_features import open_ifc as open_ifc


def audit(case):
    from .layout_patterns import evaluate
    folder = Path(case).resolve()
    record = cases.load(folder)
    unresolved = exceptions(folder, record)
    counts = record["counts"]
    issues = Counter(row["reason"] for row in unresolved)
    decisions = evaluate(folder, record, record["rooms"])
    grades = Counter(d.get("grade", d.get("reason")) for d in decisions.values())
    return dict(schema="bsa.case-audit/1", project=record["project"], source=record["evidence"]["files"],
                counts=counts, unresolved=dict(sorted(issues.items())),
                pair_review=dict(sorted(grades.items())),
                native_review=record["evidence"].get("admission", {}).get("review"),
                attribution_status="pending" if issues or counts["usable_rooms"] < counts["rooms"] else
                "pass" if counts["terminals"] else "no_terminals", design_accepted=False)
