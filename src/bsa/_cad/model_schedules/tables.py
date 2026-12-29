"""Column dimensions in paper mm. Every cell points back to an observation or a separate brief."""

from dataclasses import dataclass

from ..sheet_templates import printable
from ..sheet_templates.canvas import text_width
from ..sheet_templates.grid import Grid

STATUS = {
    "pass": "OK",
    "fail": "FAIL",
    "pending": "HOLD",
    "unscoped": "-",
    "aligned": "ALIGNED",
    "conflict": "CONFLICT",
}
REASONS = {
    "axis": "AXIS",
    "endpoints": "END PORTS",
    "direction": "DIRECTION",
    "service": "SERVICE",
    "section": "SECTION",
    "flow": "FLOW",
    "connection": "LINK",
    "joint": "JOINT",
}


def _value(x, digits=2):
    if x is None:
        return "-"
    label = f"{x:.{digits}f}"
    if not float(label):
        return f"{0:.{digits}f}" if not x else "INDEX"
    return label


def _xyz(row):
    xyz = row["origin_m"] or (None,) * 3
    return [_value(v, 3) for v in xyz]


def _size(row):
    if not row["size_m"]:
        return "-"
    prefix = {"round": "D", "oval": "OVAL "}.get(row["section"], "")
    return prefix + " x ".join(_value(v * 1000, 1).removesuffix(".0") for v in row["size_m"])


def _key(row):
    return row["ref"], row["grid"], row["mark"]


def _duct(r):
    kind = "FLEX" if r["role"] == "flex_duct" else r["system_code"]
    return (
        *_key(r),
        kind,
        *_xyz(r),
        _value(r["measured_length_m"], 3),
        _size(r),
        _value(r["flow_l_s"]),
        _value(r["area_m2"], 5),
        _value(r["velocity_m_s"], 3),
        REASONS.get(r["withheld"], "-"),
    )


def _terminal(r):
    return (
        *_key(r),
        r["room"],
        *_xyz(r),
        _value(r["flow_l_s"]),
        _value(r["target_l_s"]),
        STATUS[r["status"]],
        STATUS.get(r["soffit"], "-"),
        r["duty_note"],
    )


def _equipment(r):
    return (*_key(r), *_xyz(r), _value(r["flow_l_s"]), str(r["ports"]), ", ".join(r["systems"]))


def _room(r):
    return (
        r["ref"],
        r["grid"],
        r["number"],
        r["name"],
        _value(r["floor_m"], 3),
        _value(r["height_m"], 3),
        _value(r["area_m2"]),
        _value(r["footprint_m2"]),
        _value(r["volume_m3"]),
        _value(r["points"], 0),
    )


def _branch(r):
    return (
        r["ref"],
        r["mark"],
        r["port"],
        _value(r["target_l_s"]),
        _value(r["outlet_l_s"]),
        _value(r["sum_l_s"]),
        STATUS[r["duties"]],
        STATUS[r["connectivity"]],
        STATUS[r["geometry"]],
    )


@dataclass(frozen=True)
class Columns:
    title: str
    widths: tuple
    headings: tuple
    values: object
    calculated: tuple = ()
    targets: tuple = ()
    left: tuple = ()


TABLES = {
    "inlets": Columns(
        "DUCTS AND FLEXIBLE CONNECTIONS    /    INLET SECTIONS",
        (14, 17, 46, 17, 25, 25, 24, 24, 42, 22, 20, 20, 34),
        (
            "REF",
            "GRID",
            "MARK",
            "TYPE",
            "X (m)",
            "Y (m)",
            "Z (m)",
            "L (m)",
            "INLET SIZE (mm)",
            "Q (L/s)",
            "A (m2)",
            "V (m/s)",
            "V WITHHELD",
        ),
        _duct,
        (1, 10, 11, 12),
        left=(2,),
    ),
    "terminals": Columns(
        "AIR TERMINALS    /    MEASURED POSITIONS AND SCHEDULED DUTIES",
        (15, 17, 51, 22, 26, 26, 22, 26, 26, 26, 33, 40),
        (
            "REF",
            "GRID",
            "MARK",
            "SPACE",
            "X (m)",
            "Y (m)",
            "Z (m)",
            "Q (L/s)",
            "REQ. (L/s)",
            "DUTY",
            "CEILING",
            "BASIS",
        ),
        _terminal,
        (1, 3, 9, 10),
        (8,),
        (2,),
    ),
    "equipment": Columns(
        "AIR EQUIPMENT    /    OBSERVED INSERTIONS",
        (15, 17, 53, 32, 32, 28, 26, 23, 104),
        ("REF", "GRID", "MARK", "X (m)", "Y (m)", "Z (m)", "Q (L/s)", "PORTS", "OBSERVED SYSTEMS"),
        _equipment,
        (1, 7),
        left=(2, 8),
    ),
    "rooms": Columns(
        "SPACES    /    VERTICAL ENVELOPES AND LOCATED TERMINALS",
        (15, 17, 31, 95, 25, 25, 34, 34, 32, 22),
        (
            "REF",
            "GRID",
            "ROOM NO.",
            "NAME",
            "Z (m)",
            "H (m)",
            "STATED (m2)",
            "PLAN (m2)",
            "H x A (m3)",
            "POINTS",
        ),
        _room,
        (1, 7, 8, 9),
        left=(3,),
    ),
    "branches": Columns(
        "BRANCH AIR BALANCE    /    INDEPENDENT CHECKS",
        (15, 56, 30, 35, 35, 35, 40, 40, 44),
        (
            "REF",
            "SUPPLY MARK",
            "PORT",
            "REQ. (L/s)",
            "OUTLET (L/s)",
            "SUM (L/s)",
            "DUTIES",
            "LINKS",
            "GEOMETRY",
        ),
        _branch,
        (5, 6, 7, 8),
        (3,),
        (1,),
    ),
}


def draw_table(sheet, top, section, rows, step, notes):
    layout = TABLES[section["key"]]
    first = section["start"]
    stop = first + section["count"]
    title = layout.title + f"      {first + 1} - {stop} OF {len(rows)}"
    grid = Grid(sheet, 7, top, layout.widths, stop - first, step)
    y = grid.draw(title, layout.headings, height=7.5)
    for i, row in enumerate(rows[first:stop]):
        for j, (raw, width) in enumerate(zip(layout.values(row), layout.widths, strict=True)):
            text = raw or "-"
            bold = j == 0 or (j in layout.calculated and text in ("FAIL", "HOLD", "CONFLICT"))
            if not printable(text) or text_width(text, 1.8, bold) > width - 2.5 or text == "INDEX":
                notes.append(
                    dict(
                        section=section["key"], ref=row["ref"], field=layout.headings[j], reason="index_only"
                    )
                )
                text = "INDEX"
            grid.cell(
                y,
                i,
                j,
                text,
                source=row["uid"],
                bold=bold,
                align="left" if j in layout.left else "center",
                h=2.2,
                target=j in layout.targets and text not in ("-", "INDEX"),
                calculated=j in layout.calculated and text not in ("-", "INDEX"),
            )
    return y - (stop - first) * step
