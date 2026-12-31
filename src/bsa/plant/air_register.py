"""Working pressure register from the reopened native air trees."""

from pathlib import Path
from bsa import drawing_document, revit_services
from bsa.source_refs import file_hash
from . import bank_sheet
from .sheet_template import Page

SIDES = {"S": "Supply", "E": "Extract"}


def point(unit, side):
    selection = unit["selection"]
    chosen = next(x for x in selection["choices"] if x["id"] == selection["selected"])
    return chosen["checks"][side]


def tables(data):
    units = data["after"]["equipment"]
    old = data["before"].get("equipment", {})
    marks = sorted(units)
    for first in range(0, len(marks), 3):
        heads, branches = [], {"S": [], "E": []}
        for tag in marks[first : first + 3]:
            u = units[tag]
            for s, label in SIDES.items():
                fan = u["sides"][s]
                prior = old.get(tag, {}).get("sides", {}).get(s)
                operating = point(u, s)
                heads.append(
                    [
                        tag,
                        label,
                        fan["weather"]["mark"],
                        "%.2f" % (prior["q_m3s"] * 1000) if prior else "-",
                        "%.2f" % (fan["q_m3s"] * 1000),
                        fan["critical"],
                        "%.2f" % fan["clean_pa"],
                        "%.2f" % fan["loaded_pa"],
                        "%.2f" % operating["margin_pa"],
                        "%.2f" % (operating["speed_ratio"] * 100),
                        "%.2f" % fan["fan_w"],
                    ]
                )
                for terminal, path in sorted(fan["paths"].items()):
                    branch = path["legs"][-1]
                    previous = (
                        prior["paths"][terminal]["legs"][-1]["m3h"] / 3.6
                        if prior
                        else None
                    )
                    branches[s].append(
                        [
                            tag,
                            terminal,
                            "%.2f" % previous if previous is not None else "-",
                            "%.2f" % (branch["m3h"] / 3.6),
                            "%.1f" % branch["diameter_mm"],
                            "%.2f" % branch["velocity_ms"],
                            "%.3f" % path["duct_pa"],
                            "%.3f" % path["balance_pa"],
                            "INDEX" if fan["critical"] == terminal else "-",
                        ]
                    )
        for i in range(0, max(len(r) for r in branches.values()), 20):
            yield heads, {s: rows[i : i + 20] for s, rows in branches.items()}


def drawings(data):
    """Separate supply and extract lists. Entries with the same row number need not be paired."""
    from reportlab.pdfbase.pdfmetrics import stringWidth

    for index, (heads, branches) in enumerate(tables(data)):
        title = "Ventilation duties and air balance"
        header = dict(
            source="Reopened model    /    RVT    " + data["model_sha256"][:20],
            credit="Design duties    /    " + data["design_sha256"][:20],
        )
        page = Page(
            header, "M-%03d" % (610 + index), title, 1, (0, 0), register=True
        )

        def table(x, y, width, columns, labels, rows, pitch):
            for row in [labels, *rows]:
                for text, left, right in zip(
                    row, columns, columns[1:] + [width], strict=True
                ):
                    if (
                        not text.isascii()
                        or stringWidth(text, "Helvetica-Bold", 4.1) > right - left - 4
                    ):
                        raise ValueError(
                            "Check register column width or font for " + text
                        )
            page.table(x, y, width, columns, labels, rows, pitch=pitch)

        page.text(
            14,
            538,
            "Design model    /    Airflows in L/s    /    Pressures in Pa    /    Estimated fan input in W    /    Verify product data and field settings",
            3.7,
        )
        page.text(14, 513, "01    Fan operating points", 6, True)
        page.text(
            244,
            514,
            "Loaded pressure includes the project reserve. Margin uses the selected full-speed curve. Speed is an estimated percentage.",
            3.6,
        )
        table(
            14,
            494,
            804,
            [0, 76, 137, 218, 295, 368, 464, 533, 602, 669, 738],
            [
                "UNIT",
                "SIDE",
                "LOUVRE",
                "PRIOR L/s",
                "NOW L/s",
                "INDEX PATH",
                "CLEAN Pa",
                "LOADED Pa",
                "MARGIN Pa",
                "SPEED %",
                "FAN W",
            ],
            heads,
            14,
        )
        page.line(6, 392, 830, 392)
        page.line(418, 392, 418, 94)
        for s, x, n in (("S", 14, "02"), ("E", 430, "03")):
            page.text(x, 372, n + "    " + SIDES[s] + " branches", 6, True)
            table(
                x,
                352,
                388,
                [0, 47, 108, 151, 191, 228, 263, 310, 355],
                [
                    "UNIT",
                    "TERMINAL",
                    "PRIOR L/s",
                    "NOW L/s",
                    "D mm",
                    "V m/s",
                    "PATH Pa",
                    "TRIM Pa",
                    "DUTY",
                ],
                branches[s],
                12.25,
            )
        page.line(6, 94, 830, 94)
        page.text(14, 78, "04    Reading the schedule", 5, True)
        page.text(
            160,
            79,
            "D and V refer to the final duct. Path covers the room-side duct and fittings. Trim is the additional resistance to the index path.",
            3.7,
        )
        page.text(
            160,
            62,
            "Supply and extract are listed independently. Match components by mark. Confirm the actual damper characteristic and available pressure.",
            3.7,
        )
        yield page.doc


def publish_drawings(folder, data, autocad, *, drainage=None):
    from itertools import chain
    from . import drain_register

    rows = []
    for doc in chain(
        drawings(data), drain_register.drawings(drainage) if drainage else ()
    ):
        mark = doc["sheet"]["number"]
        source = folder / (mark + ".json")
        revit_services.write(source, doc)
        out = folder / mark
        actual = drawing_document.run(source, out, autocad=Path(autocad))
        if not (
            actual["native_reopen_pass"]
            and actual["plot"]["dwg_unchanged"]
            and actual["plot"]["pdf_reference_pass"]
        ):
            raise ValueError("Native drawing verification failed for " + mark)
        count = bank_sheet.verify(doc, out / "reopened/source-export.dxf")
        rows.append(
            dict(
                sheet=mark,
                dwg_sha256=actual["dwg_sha256"],
                texts=count,
                plot_sha256=file_hash(out / "Drawing.pdf"),
                visual_review="pending",
            )
        )
    return rows
