"""Issue registered daylight plans from the same checked fields as the exported tables."""

from functools import partial

from . import daylight_sheets as sheets
from . import linked_sheets, plan_files
from .daylight_analysis.local_change import screen
from .daylight_analysis.sensitivity import local
from .daylight_sheets import audit
from .exchange_files import write_or_check
from .sheet_templates.schedule_csv import csv_table


def register(path, frame):
    value, digest = plan_files.read_register(path, frame)
    if value.hold or value.north_clockwise_deg != 0:
        raise ValueError("Use a daylight sheet with declared +Y north and no installation hold")
    return value, digest


def layout(sheet, results, options, pair, files):
    register, digest = sheet
    cases = []
    for key, result in results.items():
        request = result.records["inputs.json"]
        stats = result.fields["refined"]
        cases.append(
            sheets.Case(
                name=key.upper(),
                geometry=request["geometry"],
                report=result.report,
                points=stats.sensors,
                values=stats.lux,
                height=result.records["native.json"]["workplane_above_floor_m"],
                readings_hash=files[key + "/readings.csv"],
                report_hash=files[key + "/assessment.json"],
                optics=result.records["optics.json"],
            )
        )
    differences = ()
    if pair is not None:
        differences = tuple(local(results["baseline"].fields, results["alternative"].fields))
    flags = tuple(screen(delta, reverse, spread) for *_, delta, reverse, spread in differences)
    return sheets.Book(
        register,
        digest,
        sheets.views(cases),
        tuple(cases),
        options,
        results["baseline"].records["inputs.json"]["scenario"]["daylight"],
        (pair or cases[0].report)["status"],
        pair,
        differences,
        flags,
        files.get("change.csv", cases[0].readings_hash),
    )


def _bands(book):
    from .daylight_sheets.plan import samples

    rows = []
    for view in book.views:
        if view.case is None:
            continue
        for i, (point, band) in enumerate(samples(book, view)):
            value = book.differences[i][3] if view.delta else view.case.values[i]
            rows.append(
                dict(
                    drawing=book.number(view),
                    sensor=point.key,
                    x_m=point.xyz[0],
                    y_m=point.xyz[1],
                    z_m=point.xyz[2],
                    area_m2=point.area_m2,
                    quantity="change_lx" if view.delta else "illuminance_lx",
                    value=value,
                    reverse_change_lx=book.differences[i][4] if view.delta else None,
                    order_screen=book.flags[i] if view.delta else None,
                    dxf_layer="E-POINT-" + band.key,
                    legend=band.title,
                )
            )
    return csv_table(list(rows[0]), rows)


def _views(book):
    for view in book.views:
        inspector = partial(audit.inspect, book, view) if view.case else None
        yield "sheet-" + view.key, book.number(view), view.title, sheets.compose(book, view), inspector


def issue(root, sheet, results, options, pair, files, verify):
    book = layout(sheet, results, options, pair, files)
    files["bands.csv"] = write_or_check(root, "bands.csv", _bands(book), verify)
    title = book.register.drawing_no + " - Daylight review"
    outputs = {}
    result = linked_sheets.issue(
        root, title, _views(book), layers=sheets.LAYERS, files=outputs, verify=verify
    )
    files.update(outputs)
    return dict(
        **result,
        register_sha256=book.register_hash,
        table="bands.csv",
        status=book.status,
        north_clockwise_deg=book.register.north_clockwise_deg,
        north_basis=book.register.north_basis,
    )
