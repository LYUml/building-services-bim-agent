"""Local cross-references between floor details, section captions and ruled schedule cells."""

from ..sheet_templates.binding import Jump
from . import installation, schedules, selection


def _box(widths, block, row, col):
    x = 7 + sum(widths[:col])
    y = 290 - 85 * block - 16 - row * 7.6
    return (x + 0.3, y - 7.3, x + widths[col] - 0.3, y - 0.3)


def links(rooms, positions, summary):
    select_cols = selection.tables(summary)[0][2]
    mount_cols = installation.tables(summary)[1][2]
    for i, r in enumerate(rooms):
        batch, line = divmod(i, schedules.ROWS)
        key = positions[selection.NUMBER, batch + 1]
        check = positions[installation.NUMBER, batch + 1]
        view = positions[r.section_no, 1]
        detail = positions[r.plan.drawing_no, r.details[0] if r.details else 1]
        plan = positions[r.plan.drawing_no, 1]
        yield Jump(key, check, _box(select_cols, 0, line, 0))
        yield Jump(key, detail, _box(select_cols, 0, line, 1))
        yield Jump(key, view, _box(select_cols, 0, line, 2))
        yield Jump(check, key, _box(mount_cols, 1, line, 0))
        yield Jump(check, view, _box(mount_cols, 1, line, 1))
        if r.access_no:
            panel = positions[r.access_no, 1]
            yield Jump(check, panel, _box(mount_cols, 1, line, 7))
            yield Jump(view, key, (212, 20, 228, 27))
            yield Jump(view, check, (229, 20, 245, 27))
            yield Jump(view, panel, (246, 20, 263, 27))
            yield Jump(panel, view, (210, 20, 231, 27))
            yield Jump(panel, check, (233, 20, 254, 27))
            yield Jump(panel, detail, (29, 11, 121, 19.5))
            yield Jump(panel, plan, (338, 225, 412, 289))
        else:
            yield Jump(view, key, (210, 20, 231, 27))
            yield Jump(view, check, (233, 20, 254, 27))
        yield Jump(view, detail, (29, 11, 121, 19.5))
        yield Jump(view, plan, (338, 225, 412, 289))
