"""Bound the lifetime of private copies made by a new HVAC delivery."""

import os
from pathlib import Path
import re

from bsa import work_area
from . import transmittal
from .transmittal import read, sha


class Staging:
    """Keep explicit work directories, held attempts and anything outside this job."""

    def __init__(self, out, work):
        self.retire = work is None and os.environ.get("BSA_KEEP_ENERGY_RAW") != "1"
        self.path = (
            Path(work).resolve()
            if work is not None
            else out.with_name(out.name + "-work")
        )
        self.identities = {}

    def create(self):
        self.path.mkdir(parents=True)
        self.identities[self.path] = self.path.lstat()

    def capture_issue(self):
        folder = self.path / "issue"
        self.identities[folder] = folder.lstat()
        self.generated = _staged_families(folder) if self.retire else {}

    def capture_check(self):
        folder = self.path / "check"
        self.identities[folder] = folder.lstat()

    def finish(self, out, token, proof, record):
        if not self.retire:
            return
        transmittal.verify(out, token)
        if (
            read(self.path / "readback.json") != proof
            or proof["manifest_sha256"] != token
            or sha(self.path / "check/reopen.json") != proof["reopen_sha256"]
        ):
            raise ValueError("Host receipt changed after publication")
        record["cleanup"] = _retire_copies(
            out,
            self.path,
            self.identities,
            self.generated,
            record.get("system") == "routed",
        )


def _staged_families(issue_dir):
    """Capture only files logged by the family generator before it saved the RVT."""
    generated = {}
    try:
        work_area._plain(issue_dir)
        log, model = issue_dir / "progress.txt", issue_dir / "Air.rvt"
        if not log.is_file():
            return generated
        transmittal.original(issue_dir, log)
        transmittal.original(issue_dir, model)
        names = set(log.read_text(encoding="utf-8-sig").splitlines())
        for path in issue_dir.iterdir():
            if (
                not re.fullmatch(
                    r"AT-(?:joint|terminal|AHU|hood|heater|outdoor|airbreak)-[0-9]{3}\.rfa",
                    path.name,
                )
                or path.stem not in names
            ):
                continue
            transmittal.original(issue_dir, path)
            if path.stat().st_mtime_ns <= model.stat().st_mtime_ns:
                generated[path] = sha(path)
    except (OSError, ValueError):
        return {}
    return generated


def _retire_copies(out, work, identities, generated, routed):
    """Retire publish duplicates and generated families found in the reopened RVT."""
    summary = dict(removed=0, bytes=0, retained=0)
    try:
        work_area._plain(out)
        # Enumerate the real published files. A document cannot name deletion targets.
        pairs = {}
        for published in transmittal.inventory(out, out):
            relative = published.relative_to(out)
            if relative == Path("transmittal.json"):
                continue
            source = (
                "Air performance.pdf"
                if routed and relative == Path("Performance.pdf")
                else relative
            )
            pairs[work / "issue" / source] = published
            if relative == Path("Air.rvt"):
                for sub in ("issue/NativeReview", "check"):
                    pairs[work / sub / "submitted.rvt"] = published
        if generated:
            review = read(out / "NativeReview/services.json")
            embedded = {element.get("family") for element in review["elements"]}
            for path in generated:
                if path.stem in embedded:
                    pairs.setdefault(path, None)
        for folder, original in identities.items():
            work_area._plain(folder)
            if not os.path.samestat(original, folder.lstat()):
                raise ValueError("Replaced staging directory")
        for path, published in pairs.items():
            try:
                if not path.exists():
                    continue
                transmittal.original(work, path)
                initial = path.lstat()
                expected = sha(published) if published else generated[path]
                if not work_area.retire_copy(path, initial, expected):
                    summary["retained"] += 1
                    continue
                summary["removed"] += 1
                summary["bytes"] += initial.st_size
            except (OSError, ValueError):
                summary["retained"] += 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        summary["stopped"] = str(exc)
    return summary
