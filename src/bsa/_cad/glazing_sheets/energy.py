"""Two separately scaled series and an editable monthly schedule in kWh."""

from math import floor, log10

from ..sheet_templates.canvas import Frame
from ..sheet_templates.grid import Grid
from ..sheet_templates.views import rect, strip
from .common import label

MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
HEAT = "heating_input_kwh"
COOL = "cooling_input_kwh"
OTHER = ("lighting_kwh", "equipment_kwh")
IDEAL = ("total_heating_kwh", "total_cooling_kwh", "sensible_heating_kwh", "sensible_cooling_kwh")


def _mark(sheet, x, y, layer, source):
    if layer == "E-HEAT":
        sheet.circle((x, y), 1.12, layer, source)
    else:
        rect(sheet, x - 1, y - 1, x + 1, y + 1, layer, source)


def _chart(sheet, data, x, title, series):
    source = data["study_sha256"]
    sheet.text(x - 9, 281, title, 2.95, "A-NOTE", source, bold=True)
    top = max(p[k] for p in data["monthly"] for k, _ in series)
    base = 10 ** floor(log10(max(top / 4, 0.001)))
    step = next(base * s for s in (1, 2, 2.5, 5, 10) if 4 * base * s >= top)
    start = 192
    for i in range(5):
        y = start + 18 * i
        sheet.fit_text(x - 3, y - 1, f"{i * step:g}", 14, 2.05, source=source, align="right")
        sheet.line((x, y), (x + 134, y), "BSA-GRID" if i == 0 else "A-SYMB", source)
    for i, name in enumerate(MONTHS):
        sheet.text(x + 6 + i * 11, start - 6, name, 2.05, source=source, align="center")
    for j, (key, legend) in enumerate(series):
        layer = ("E-HEAT", "E-COOL")[j]
        pts = [(x + 6 + i * 11, start + 18 * p[key] / step) for i, p in enumerate(data["monthly"])]
        sheet.path(pts, layer, source)
        for a, b in pts:
            _mark(sheet, a, b, layer, source)
        u = x + j * 65
        sheet.line((u, 273), (u + 9, 273), layer, source)
        _mark(sheet, u + 4.5, 273, layer, source)
        sheet.text(u + 12, 272, legend, 2.3, layer, source, bold=True)


def _schedule(sheet, data):
    source = data["study_sha256"]
    headers = ("MONTH", "HOURS", "HEATING", "COOLING", "LIGHTING", "EQUIPMENT")
    columns = (HEAT, COOL, *OTHER)
    if data["energyplus"]:
        columns += IDEAL
        headers += ("TOTAL HEAT", "TOTAL COOL", "SENS. HEAT", "SENS. COOL")
    widths = (25, 25) + ((35,) * 8 if data["energyplus"] else (70,) * 4)
    grid = Grid(sheet, 7, 154, widths, 13, step=8)
    y = grid.draw("PERIOD", headers)
    sheet.line((7, y - 96), (337, y - 96), "BSA-RULE")
    sheet.line((57, 34), (57, 145.5), "BSA-RULE")
    if data["energyplus"]:
        sheet.line((197, 34), (197, 145.5), "BSA-RULE")
    annual = dict(hours=data["thermal"]["hours"], **data["totals"])
    for i, row in enumerate([*data["monthly"], annual]):
        cells = [MONTHS[i] if i < 12 else "YEAR", str(row["hours"]), *(f"{row[k] + 0:.2f}" for k in columns)]
        for j, value in enumerate(cells):
            grid.cell(
                y,
                i,
                j,
                value,
                source=source,
                calculated=j > 0,
                bold=i == 12 or j == 0,
                h=2.32,
                align="right" if j else "center",
            )
    sheet.line((7, 166), (337, 166), "BSA-RULE")
    sheet.text(
        9, 159, "MONTHLY ENERGY    /    kWh     /     TOTALS FROM UNROUNDED HOURLY VALUES", 2.7, bold=True
    )
    sheet.line((57, 145.5), (57, 154), "BSA-RULE")
    sheet.text(59, 148.6, "MOOSAS   /   INPUT ENERGY", 2.55, "A-NOTE", source, bold=True)
    if data["energyplus"]:
        sheet.line((197, 145.5), (197, 154), "BSA-RULE")
        sheet.text(199, 148.6, "ENERGYPLUS   /   IDEAL THERMAL LOADS", 2.55, "A-NOTE", source, bold=True)


def _notes(book, view, sheet):
    data = book.analysis
    source = data["study_sha256"]
    thermal = data["thermal"]
    engine = data["energyplus"]
    strip(
        sheet,
        290,
        "ANNUAL BASIS",
        [
            "Station    " + label(data["city"], "SEE ANALYSIS.JSON", 54),
            f"{thermal['hours']} hours   /   isolated ground floor",
            "North   +Y   /   exposure assumed",
            "Opening test and daylight grid",
            "are separate from annual schedules.",
        ],
        source=source,
    )
    strip(
        sheet,
        249,
        "MOOSAS    /    INPUT ENERGY",
        [
            "Heating COP    " + f"{thermal['heating_cop']:g}",
            "Cooling COP    " + f"{thermal['cooling_cop']:g}",
            "Latent calculation   " + ("on" if thermal["latent_enabled"] else "off"),
            "EPW ground temperature series",
            "Template properties retained." if data.get("envelope") else "Review assumptions in analysis.json.",
        ],
        source=source,
    )
    if engine:
        warnings = engine["warnings"]
        lines = [
            "Thermal energy only. No HVAC input.",
            "Envelope    " + book.number("T01") if data.get("envelope") else "Use separate ground assumptions.",
            f"Solver warnings    {warnings['reported_count']}   /   see analysis.json",
        ]
        if any("WetBulb" in w for w in warnings["messages"]):
            lines.append("Review wet-bulb convergence.")
        else:
            lines.append("Check ideal-load assumptions.")
    else:
        lines = [
            "Exported IDF only.",
            "No EnergyPlus run on this sheet.",
            "No HVAC sizing or compliance claim.",
            "Review the operating assumptions.",
        ]
    lines.append("Point results     " + book.number("D01"))
    strip(sheet, 208, "ENERGYPLUS    /    " + ("IDEAL LOADS" if engine else "IDF ONLY"), lines, source=source)


def draw(book, view):
    data = book.analysis
    sheet = book.start(view, Frame(1, 0, 0, (0, 0, 0.42, 0.297)), scaled=False)
    _chart(sheet, data, 27, "MOOSAS    /    MONTHLY INPUT     (kWh)", ((HEAT, "Heating"), (COOL, "Cooling")))
    if data["energyplus"]:
        _chart(
            sheet,
            data,
            192,
            "ENERGYPLUS    /    IDEAL LOADS     (kWh thermal)",
            ((IDEAL[0], "Total heating"), (IDEAL[1], "Total cooling")),
        )
    else:
        _chart(
            sheet,
            data,
            192,
            "MOOSAS    /    INTERNAL LOADS     (kWh)",
            ((OTHER[0], "Lighting"), (OTHER[1], "Equipment")),
        )
    _schedule(sheet, data)
    _notes(book, view, sheet)
    links = [book.jump(view, "D01", (338, 172, 412, 178))]
    if data.get("envelope"):
        links.append(book.jump(view, "T01", (338, 188, 412, 194)))
    return book.finish(
        view,
        sheet,
        "ONE ZONE   /   SEPARATE ENERGY SERIES",
        links,
        scaled=False,
    )
