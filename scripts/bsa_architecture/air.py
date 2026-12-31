"""Keep reusable thermal, survey and network calculations independent of host code."""

from .boundary import Boundary

COMPONENTS = (
    Boundary(
        "pair selection",
        (
            "bsa.unit_selection.capacity",
            "bsa.unit_selection.verification",
            "bsa.unit_selection.catalogue",
            "bsa.unit_selection.temperatures",
            "bsa.unit_selection.winter",
        ),
    ),
    Boundary("indoor mounting", ("bsa.split_system.mounting", "bsa.split_system.product_data")),
    Boundary("room labels", ("bsa.split_system.room_labels",)),
    Boundary("service topology", ("bsa.plant.service_topology",)),
    Boundary("drain hydraulics", ("bsa.plant.drain_hydraulics",)),
    Boundary("service clearance", ("bsa.plant.service_clearance",), ("shapely",)),
    Boundary(
        "gravity branch",
        (
            "bsa.plant.gravity_branch",
            "bsa.plant.drain_hydraulics",
            "bsa.plant.service_clearance",
        ),
        ("shapely",),
    ),
    Boundary("control checks", ("bsa.roomair.control_checks",)),
    Boundary("hourly meters", ("bsa.roomair.hourly_meters", "bsa.roomair.coil_steps"), ("numpy",)),
    Boundary("air coverage", ("bsa.air_coverage",), ("numpy", "shapely")),
    Boundary("issue files", ("bsa.issue_files", "bsa.source_refs", "bsa.workspace")),
)


def violations(result):
    for component in COMPONENTS:
        yield from component.violations(result)
