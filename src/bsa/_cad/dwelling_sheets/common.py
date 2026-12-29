"""Drawing data and A3 register shared by the schedules and room cuts."""

from dataclasses import dataclass, replace

from ..sheet_templates import FRAME_LAYERS, Register, draw_border, draw_title_block
from ..sheet_templates.canvas import Sheet
from ..sheet_templates.views import (
    arrow as arrow,
    dash as dash,
    finish as finish,
    rect as rect,
    strip as strip,
)

LAYERS = {
    **FRAME_LAYERS,
    "A-CUT": (7, 50, "#222222"),
    "A-PATT": (8, 13, "#888888"),
    "A-OPEN": (8, 18, "#626262"),
    "A-LEVEL": (8, 18, "#535353"),
    "A-KEY": (8, 20, "#626262"),
    "M-KEY": (7, 40, "#121212"),
    "M-ENV": (8, 20, "#4C4C4C"),
    "M-NODE": (7, 50, "#101010"),
    "M-SAD": (1, 35, "#111111"),
    "M-RAD": (6, 35, "#111111"),
    "M-AXIS": (8, 13, "#555555"),
    "M-DIM": (7, 18, "#181818"),
    "M-LEADER": (7, 18, "#161616"),
}


@dataclass(frozen=True, slots=True)
class Room:
    performance: dict
    checks: dict
    installation: dict
    loops: tuple
    plan: Register
    details: tuple
    grids: tuple
    section_no: str
    model_hash: str
    held: bool
    disagreement: bool

    @property
    def zone(self):
        return self.checks["zone"]

    @property
    def view(self):
        return self.installation["section"]

    @property
    def access_no(self):
        if "access" in self.installation:
            return f"M-A{int(self.section_no.removeprefix('M-')) - 300:02d}"
        return None

    @property
    def detail(self):
        return self.plan.drawing_no + " / " + (",".join(map(str, self.details)) or "INDEX")

    @property
    def use(self):
        return self.performance["use"].replace("_", " ")


def start(frame, register, number, title, identity, *, scaled, page=1, pages=1):
    r = replace(register, drawing_no=number, north_clockwise_deg=None, north_basis="")
    sheet = Sheet(frame, identity, None, LAYERS)
    draw_border(sheet)
    draw_title_block(
        sheet,
        r,
        identity,
        discipline="MECHANICAL SERVICES",
        title=title,
        page=page,
        pages=pages,
        scaled=scaled,
    )
    return sheet
