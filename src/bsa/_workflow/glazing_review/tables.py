"""Unrounded measurements and results keyed by the same marks as the A3 views."""

from ..sheet_templates.schedule_csv import csv_table


def _coords(prefix, point):
    return {prefix + "_" + axis + "_m": v for axis, v in zip("xyz", point, strict=True)}


def _measurements(schedule, book):
    walls = []
    panes = []
    for room in schedule["rooms"]:
        for wall in room["walls"]:
            ref = dict(plan=book.plan_for_wall[wall["view"]], room_uid=room["uid"], view=wall["view"])
            walls.append(
                dict(
                    **ref,
                    face=wall["face"],
                    **_coords("left", wall["start_m"]),
                    **_coords("right", wall["end_m"]),
                    length_m=wall["length_m"],
                    height_m=wall["height_m"],
                    gross_m2=wall["gross_m2"],
                    panes=len(wall["panes"]),
                    glass_m2=wall["glass_m2"],
                    glass_fraction=wall["glass_fraction"],
                )
            )
            for pane in wall["panes"]:
                values = {k: v for k, v in pane.items() if k != "polygon_m"}
                a, b, c, d = pane["polygon_m"]
                centre = tuple((u + v) / 2 for u, v in zip(a, b, strict=True))
                panes.append(
                    dict(
                        **ref,
                        sheet=book.number(book.sheet_for_mark[pane["mark"]]),
                        **values,
                        **_coords("sill", centre),
                        **_coords("bottom_left", a),
                        **_coords("bottom_right", b),
                        **_coords("top_right", c),
                        **_coords("top_left", d),
                    )
                )
    yield "walls.csv", walls
    yield "glazing.csv", panes


def tables(schedule, book):
    analysis = book.analysis
    for name, rows in _measurements(schedule, book):
        yield name, csv_table(tuple(rows[0]), rows)
    if analysis:
        for name, key in (("daylight", "sensors"), ("airflow", "paths"), ("monthly", "monthly")):
            rows = analysis[key]
            yield name + ".csv", csv_table(tuple(rows[0]), rows)
        if "envelope" in analysis:
            for kind in ("assemblies", "layers", "windows"):
                rows = analysis["envelope"][kind]
                if kind == "windows":
                    rows = [
                        dict(**row, elevation=book.number(book.sheet_for_mark[row["mark"]])) for row in rows
                    ]
                yield f"thermal-{kind}.csv", csv_table(tuple(rows[0]), rows)
