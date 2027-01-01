"""Trusted paper dimensions and English title-block typography for A3 review sheets."""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class A3Style:
    reference: str
    scale_heading: str
    project_mm: float
    drawing_no_mm: float
    revision_mm: float
    warning_mm: float
    sizes_mm: tuple[float, ...] = ()

    def __post_init__(self):
        if (not isinstance(self.reference, str) or not self.reference.strip()
                or self.scale_heading not in ("SCALE", "PLOT SCALE")):
            raise ValueError("A sheet style needs a source and supported scale heading")
        sizes = self.sizes_mm
        if not isinstance(sizes, tuple) or any(type(v) not in (float, int) or not 2 <= v <= 5 for v in sizes):
            raise ValueError("Unsupported A3 title-block text size")
        if sizes != tuple(sorted(set(sizes))):
            raise ValueError("Title-block sizes must be unique and increasing")
        for height, maximum in ((self.project_mm, 3.5), (self.drawing_no_mm, 5),
                                (self.revision_mm, 3.5), (self.warning_mm, 2.5)):
            if type(height) not in (float, int) or not 2 <= height <= maximum or (sizes and height not in sizes):
                raise ValueError("Sheet style height outside its title-block cell")
        if sizes and not {2, 2.5, 3.5}.issubset(sizes):
            raise ValueError("Style must support the fixed register text heights")

    def fit(self, sheet, x, y, value, width, height, *, minimum=2, bold=False, **options):
        return sheet.fit_text(x, y, value, width, height, minimum=minimum, bold=bold,
                              sizes_mm=self.sizes_mm, **options)


DEFAULT = A3Style("BSA A3 review register", "SCALE", 3, 4.0, 3.0, 2.25)


def _catalogue(records):
    """Read only bundled data. A drawing can select a key, never a file."""
    styles = {}
    for name, record in records.items():
        if not name.isascii() or not name.isidentifier() or not name.islower():
            raise ValueError("Invalid sheet style identifier")
        if not isinstance(record, dict) or not isinstance(record.get("sizes_mm"), list) or not record["sizes_mm"]:
            raise ValueError("A regional style requires a list of text heights")
        styles[name] = A3Style(**{**record, "sizes_mm": tuple(record["sizes_mm"])})
    return MappingProxyType(styles)


@cache
def catalogue():
    return _catalogue(json.loads(Path(__file__).with_suffix(".json").read_bytes()))


def resolve(name: str) -> A3Style:
    if name == "":
        return DEFAULT
    if not isinstance(name, str) or name not in catalogue():
        raise ValueError("Unknown sheet style")
    return catalogue()[name]
