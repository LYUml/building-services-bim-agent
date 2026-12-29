"""Ruled cells in paper coordinates. The caller supplies the column semantics."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Grid:
    sheet: object
    x: float
    top: float
    widths: tuple
    rows: int
    step: float = 6.5

    def draw(self, title, headings=(), *, height=8.5):
        x, y = self.x, self.top
        end = x + sum(self.widths)
        sheet = self.sheet
        sheet.line((x, y), (end, y), "BSA-RULE")
        sheet.fit_text(x + 2, y - height / 2 - 1.2, title, end - x - 4, 2.55, bold=True)
        y -= height
        sheet.line((x, y), (end, y), "BSA-RULE")
        if headings:
            y -= 7.5
            sheet.line((x, y), (end, y))
            col = x
            for width, label in zip(self.widths, headings, strict=True):
                sheet.fit_text(
                    col + width / 2, y + 2.8, label, width - 1.6, 1.9, align="center", minimum=1.75, bold=True
                )
                col += width
        bottom = y - self.step * self.rows
        col = x
        for width in self.widths[:-1]:
            col += width
            sheet.line((col, bottom), (col, self.top - height))
        for row in range(1, self.rows):
            sheet.line((x, y - self.step * row), (end, y - self.step * row))
        return y

    def cell(
        self,
        top,
        row,
        col,
        text,
        *,
        source=None,
        bold=False,
        target=False,
        calculated=False,
        align="center",
        h=2.05,
    ):
        if not 0 <= row < self.rows:
            raise ValueError("Schedule cell outside table")
        width = self.widths[col]
        pos = {"center": width / 2, "left": 1.4, "right": width - 1.4}[align]
        x = self.x + sum(self.widths[:col]) + pos
        y = top - self.step * (row + 0.5) - h * 0.45
        return self.sheet.fit_text(
            x,
            y,
            text,
            width - 2.5,
            h,
            minimum=1.8,
            align=align,
            source=source,
            bold=bold,
            target=target,
            calculated=calculated,
        )
