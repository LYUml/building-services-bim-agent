"""Sheet identity from the caller's register. Approval, issue and signatures are unavailable."""

import hashlib
import json
from dataclasses import asdict, dataclass, fields
from datetime import date

from .styles import resolve


def printable(value):
    return (
        isinstance(value, str)
        and value.isascii()
        and value.isprintable()
        and "%%" not in value
        and "\\" not in value
    )


@dataclass(frozen=True, slots=True)
class Register:
    drawing_no: str
    project: str = ""
    project_no: str = ""
    level: str = ""
    date: str = ""
    revision: str = ""
    change: str = ""
    north_clockwise_deg: float | None = None
    north_basis: str = ""
    hold: str = ""
    sheet_style: str = ""

    def __post_init__(self):
        resolve(self.sheet_style)

    def style_evidence(self):
        style = resolve(self.sheet_style)
        data = json.dumps(
            asdict(style), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
        return dict(name=self.sheet_style, reference=style.reference, sha256=hashlib.sha256(data).hexdigest())

    @classmethod
    def parse(cls, document, frame):
        if (
            not isinstance(document, dict)
            or document.get("schema") != "bsa.plan-sheet/1"
            or document.get("frame") != frame
        ):
            raise ValueError("Expected a bsa.plan-sheet/1 register in the selected frame")
        keys = {f.name for f in fields(cls)}
        if set(document) - keys - {"schema", "frame"} or "drawing_no" not in document:
            raise ValueError("Unknown sheet field or missing drawing number")
        for key in keys & document.keys() - {"north_clockwise_deg"}:
            value = document[key]
            if not printable(value) or not value.strip() or value != value.strip() or len(value) > 120:
                raise ValueError("Expected a printable Latin sheet field with no CAD escapes: " + key)
        record = cls(**{key: document[key] for key in keys & document.keys()})
        if record.hold not in ("", "mounting_height", "installation"):
            raise ValueError("Unsupported coordination hold")
        if record.date and date.fromisoformat(record.date).isoformat() != record.date:
            raise ValueError("Use YYYY-MM-DD for the sheet date")
        if bool(record.change) != bool(record.revision) or (record.revision and not record.date):
            raise ValueError("Provide the revision, date and change note together")
        north = record.north_clockwise_deg
        if "north_clockwise_deg" in document and (type(north) not in (int, float) or not 0 <= north < 360):
            raise ValueError("Expected north clockwise from project +Y in degrees, 0 <= angle < 360")
        if bool(record.north_basis) != (north is not None):
            raise ValueError("A north arrow requires a declared orientation and its basis")
        return record
