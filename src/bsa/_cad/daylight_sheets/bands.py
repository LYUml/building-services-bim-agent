"""Fixed plot intervals. A shared scale keeps the two illuminance maps comparable."""

from bisect import bisect_right
from dataclasses import dataclass

from ..glass_marks import INK
from ..sheet_templates import FRAME_LAYERS

LEVELS = (100, 200, 300, 500, 750, 1000, 1500)
DELTA = (10, 25, 75, 150)


@dataclass(frozen=True)
class Band:
    key: str
    title: str
    ink: tuple
    pitch: float
    slope: int = 1


LIGHT = (
    Band("L0", "below 100", (252, 13, "#A8BBC5"), 4.2),
    Band("L1", "100 to <200", (151, 18, "#739BB3"), 2.8),
    Band("L2", "200 to <300", (143, 20, "#3E86A0"), 2.0),
    Band("L3", "300 to <500", (133, 25, "#166F78"), 1.6),
    Band("L4", "500 to <750", (103, 30, "#186550"), 1.25),
    Band("L5", "750 to <1000", (43, 35, "#AA751B"), 1.05),
    Band("L6", "1000 to <1500", (32, 40, "#AD5921"), 0.95),
    Band("L7", "1500 or more", (22, 50, "#88371B"), 0.85),
)
CHANGE = (
    Band("M4", "loss 150 or more", (154, 50, "#123F6A"), 0.92, -1),
    Band("M3", "loss 75 to <150", (153, 35, "#1D6188"), 1.16, -1),
    Band("M2", "loss 25 to <75", (151, 25, "#3A80A3"), 1.65, -1),
    Band("M1", "loss 10 to <25", (141, 18, "#569CB7"), 2.55, -1),
    Band("Z0", "both <10 *", (8, 13, "#98A4AA"), 0),
    Band("P1", "gain 10 to <25", (33, 18, "#C0865B"), 2.55),
    Band("P2", "gain 25 to <75", (31, 25, "#B26332"), 1.65),
    Band("P3", "gain 75 to <150", (23, 35, "#98421B"), 1.16),
    Band("P4", "gain 150 or more", (22, 50, "#842D16"), 0.92),
)
SENSITIVE = Band("X0", "order sensitive", (8, 13, "#536A74"), 0)
LEGEND = (*CHANGE[:5], SENSITIVE, *CHANGE[5:])
LAYERS = {
    **FRAME_LAYERS,
    "A-WALL": (7, 50, "#1A2833"),
    "A-NET-GLASS": INK,
    "A-BASE-GLAZ": (8, 25, "#566875"),
    "M-DIM": (7, 18, "#24323C"),
    "E-STEP": (8, 13, "#587782"),
    "E-ORDER": (8, 15, "#526D78"),
    "E-HOLD": (22, 35, "#97371B"),
    "E-REVIEW": (151, 35, "#114E6A"),
    **{"E-LUX-" + b.key: b.ink for b in (*LIGHT, *LEGEND)},
    **{"E-POINT-" + b.key: (7, 15, "#20333B") for b in (*LIGHT, *LEGEND)},
}


def select(value, result=None):
    if result == "order_sensitive":
        return SENSITIVE
    if result is not None:
        offset = bisect_right(DELTA, abs(value))
        return CHANGE[4 + offset if value >= 0 else 4 - offset]
    return LIGHT[bisect_right(LEVELS, value)]
