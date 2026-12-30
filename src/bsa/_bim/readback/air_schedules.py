"""The same measured columns for the initial issue and independent verification."""

from bsa.schedule_csv import csv_table


def gap_table(rows):
    return csv_table(
        ("supply", "room_air", "plan_gap_m", "vertical_gap_m", "gap_m", "required_m", "status"), rows
    )


def _crossing_rows(items):
    for row in items:
        yield dict(
            **row,
            entry_x_m=row["entry_m"][0],
            entry_y_m=row["entry_m"][1],
            exit_x_m=row["exit_m"][0],
            exit_y_m=row["exit_m"][1],
            z_m=row["entry_m"][2],
        )


def crossing_table(sleeves):
    return csv_table(
        "duct wall opening_below entry_x_m entry_y_m exit_x_m exit_y_m z_m thickness_on_axis_m projected_clear_width_m door_head_clearance_m reserved_width_m approval".split(),
        _crossing_rows(sleeves),
    )
