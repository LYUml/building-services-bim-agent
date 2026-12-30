"""Model-bound thermal schedules. All page content is taken from the verified room study."""

from math import ceil

from ..sheet_templates.canvas import Frame
from ..sheet_templates.grid import Grid
from ..sheet_templates.views import strip
from .assembly_keys import NAMES, assembly_keys
from .common import View, label, mm

LAYERS_PER_PAGE = 8
PANES_PER_PAGE = 4


def pages(room, data):
    layers, panes = data["layers"], data["windows"]
    n = max(ceil(len(layers) / LAYERS_PER_PAGE), ceil(len(panes) / PANES_PER_PAGE))
    keys = ["T01", *(f"T01-{i + 1}" for i in range(1, n))]
    for i, key in enumerate(keys):
        yield View(
            key,
            "THERMAL ENVELOPE",
            room,
            (
                tuple(layers[i * LAYERS_PER_PAGE : (i + 1) * LAYERS_PER_PAGE]),
                tuple(panes[i * PANES_PER_PAGE : (i + 1) * PANES_PER_PAGE]),
            ),
            previous=keys[i - 1] if i else None,
            following=keys[i + 1] if i + 1 < n else None,
        )


def _table(sheet, top, bottom, widths, title, headings, values, source, calculated):
    if sum(widths) != 330:
        raise ValueError("Thermal schedule outside A3 frame")
    grid = Grid(sheet, 7, top, widths, len(values), step=(top - bottom - 16) / len(values))
    y = grid.draw(title, headings)
    for i, row in enumerate(values):
        for j, (_, text) in enumerate(zip(widths, row, strict=True)):
            grid.cell(y, i, j, text, source=source, bold=j == 0, h=2.25, calculated=j in calculated)
    return grid, y


def _assemblies(sheet, rows, source):
    values = [
        (
            r["mark"],
            NAMES[r["role"]],
            f"{r['area_m2']:.3f}",
            str(r["layers"]),
            mm(r["thickness_m"]),
            f"{r['resistance_m2k_w']:.3f}",
            f"{r['conductance_w_m2k']:.3f}",
            f"{r['heat_capacity_j_m2k'] / 1000:.3f}",
        )
        for r in rows
    ]
    _table(
        sheet,
        220,
        177,
        (22, 52, 34, 24, 32, 44, 47, 75),
        "OPAQUE ASSEMBLIES    /    NET AREAS AND LAYER PROPERTIES    /    SURFACE FILMS EXCLUDED",
        (
            "MARK",
            "LOCATION",
            "AREA (m2)",
            "LAYERS",
            "D (mm)",
            "R (m2 K/W)",
            "1/R (W/m2 K)",
            "AREAL HEAT CAPACITY (kJ/m2 K)",
        ),
        values,
        source,
        {2, 4, 5, 6, 7},
    )


def _layers(sheet, rows, source):
    values = []
    for r in rows:
        name = label(r["name"], "SEE LAYER CSV", 60, 2.25)
        values.append(
            (
                r["mark"],
                str(r["outside_in"]),
                name,
                r["roughness"],
                mm(r["thickness_m"]),
                f"{r['conductivity_w_mk']:.4f}",
                f"{r['density_kg_m3']:g}",
                f"{r['specific_heat_j_kgk']:g}",
                f"{r['resistance_m2k_w']:.3f}",
                *(f"{r[k + '_absorptance']:.3f}" for k in ("thermal", "solar", "visible")),
            )
        )
    _table(
        sheet,
        177,
        96,
        (18, 13, 63, 38, 25, 26, 26, 28, 30, 21, 21, 21),
        "MATERIALS    /    ORDER AS KEYED ABOVE    /    ABSORPTANCE BY BAND",
        (
            "MARK",
            "NO.",
            "MATERIAL",
            "ROUGHNESS",
            "D (mm)",
            "k (W/m K)",
            "kg/m3",
            "cp (J/kg K)",
            "R (m2 K/W)",
            "IR",
            "SOLAR",
            "VIS.",
        ),
        values,
        source,
        {8},
    )


def _windows(sheet, book, view, rows, source):
    values = []
    keys = []
    for r in rows:
        key = book.sheet_for_mark[r["mark"]]
        keys.append(key)
        ratings = [
            f"{r[section + '_' + field]:.3f}"
            for section in ("declared", "equivalent")
            for field in ("u_factor_w_m2k", "solar_heat_gain_coefficient", "visible_transmittance")
        ]
        values.append(
            (
                r["mark"],
                book.number(key),
                r["opening_type"].removesuffix("Window").upper(),
                f"{r['azimuth_deg']:.1f}",
                f"{r['area_m2']:.3f}",
                *ratings,
            )
        )
    grid, y = _table(
        sheet,
        96,
        34,
        (22, 46, 36, 29, 29, 28, 28, 28, 28, 28, 28),
        "NET GLASS    /    MODEL INPUT AND ENERGYPLUS EQUIVALENT    /    U IN W/m2 K",
        (
            "MARK",
            "ELEVATION",
            "TYPE",
            "AZ. (deg)",
            "AREA (m2)",
            "INPUT U",
            "INPUT SHGC",
            "INPUT VT",
            "EQUIV. U",
            "EQ. SHGC",
            "EQ. VT",
        ),
        values,
        source,
        {3, 4, 8, 9, 10},
    )
    for i, key in enumerate(keys):
        yield book.jump(view, key, (29, y - grid.step * (i + 1), 75, y - grid.step * i))


def _earlier(sheet, book, view, title, y, count, per_page):
    last = (count - 1) // per_page
    key = f"T01-{last + 1}" if last else "T01"
    sheet.line((7, y), (337, y), "BSA-RULE")
    sheet.text(10, y - 6, title + "    /    LAST ENTRY ON    " + book.number(key), 2.55, bold=True)
    return book.jump(view, key, (9, y - 8, 122, y - 1))


def _notes(sheet, book, view, source):
    plan = view.room["plan"]
    strip(
        sheet,
        290,
        "MODEL BASIS",
        [
            "EnergyPlus    /    ideal loads only",
            "Wall area excludes net glass.",
            "Ground contact assumed.",
            "MOOSAS keeps its template.",
            "See analysis.json for sources.",
        ],
        source=source,
    )
    strip(
        sheet,
        249,
        "GLAZING VALUES",
        [
            "Clear area only. Verify frames.",
            "Azimuth clockwise from +Y.",
            "U includes surface films.",
            "SHGC    Solar heat gain coefficient",
            "VT    Visible transmittance",
        ],
        source=source,
    )
    strip(
        sheet,
        208,
        "COORDINATION",
        [
            "Equivalent values from solver.",
            "Daylight optics are separate.",
            "Check warnings on annual sheet.",
            "Room plan    " + book.number(plan),
            "Annual loads    " + book.number("A01"),
        ],
        source=source,
    )
    yield book.jump(view, plan, (338, 178, 412, 183))
    yield book.jump(view, "A01", (338, 172, 412, 177.9))


def draw(book, view):
    source = book.analysis["study_sha256"]
    data = book.analysis["envelope"]
    sheet = book.start(view, Frame(1, 0, 0, (0, 0, 0.42, 0.297)), scaled=False)
    assembly_keys(sheet, data["assemblies"], source, continued=bool(view.previous or view.following))
    _assemblies(sheet, data["assemblies"], source)
    layers, panes = view.rows
    links = list(_notes(sheet, book, view, source))
    if layers:
        _layers(sheet, layers, source)
    else:
        links.append(_earlier(sheet, book, view, "MATERIALS", 177, len(data["layers"]), LAYERS_PER_PAGE))
    if panes:
        links.extend(_windows(sheet, book, view, panes, source))
    else:
        links.append(_earlier(sheet, book, view, "NET GLASS", 96, len(data["windows"]), PANES_PER_PAGE))
    return book.finish(view, sheet, "THERMAL MODEL    /    REVIEW ONLY", links, scaled=False)
