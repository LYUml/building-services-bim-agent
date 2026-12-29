"""Paper edge references for matching schedule rows to the plan without new model marks."""

from ..sheet_templates.a3 import LABEL_REGION

COLUMNS = "ABCDEFGH"
ROWS = 5
LEFT, BASE, RIGHT, TOP = LABEL_REGION
DX = (RIGHT - LEFT) / len(COLUMNS)
DY = (TOP - BASE) / ROWS


def location(frame, point):
    if point is None:
        return None
    x, y = frame.paper(point)
    if not (LEFT <= x <= RIGHT and BASE <= y <= TOP):
        return None
    i = min(int((x - LEFT) // DX), len(COLUMNS) - 1)
    j = min(int((TOP - y) // DY), ROWS - 1)
    return COLUMNS[i] + str(j + 1)


def draw(sheet):
    for i in range(len(COLUMNS) + 1):
        x = LEFT + DX * i
        sheet.line((x, 280.5), (x, 283), "BSA-GRID")
        sheet.line((x, 96), (x, 98.5), "BSA-GRID")
        if i < len(COLUMNS):
            sheet.text(x + DX / 2, 282.3, COLUMNS[i], 2.25, align="center", bold=True)
    for i in range(ROWS + 1):
        y = TOP - DY * i
        sheet.line((LEFT - 3, y), (LEFT - 0.25, y))
        sheet.line((RIGHT + 0.25, y), (RIGHT + 3, y))
        if i < ROWS:
            for x in (11.5, 333):
                sheet.text(x, y - DY / 2 - 1, str(i + 1), 2.25, align="center", bold=True)
