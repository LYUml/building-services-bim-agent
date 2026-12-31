"""Keep reusable thermal, survey and network calculations independent of host code."""

from .boundary import Boundary

ROOM_LOADS = (
    "bsa.roomair.thermal_loads",
    "bsa.roomair.room_use",
    "bsa.roomair.occupancy_schedule",
    "bsa.roomair.outdoor_loads",
    "bsa.unit_selection.temperatures",
)
TERMINAL_CATALOGUE = ("bsa.split_system.terminal_catalogue", "bsa.split_system.product_data")

COIL_METERS = (
    "bsa.roomair.coil_steps", "bsa.roomair.simulation_time", "bsa.roomair.control_checks",
)

VENTILATION_DUTY = (
    "bsa.split_system.ventilation_duty", "bsa.plant.ventilation_inputs", "bsa.plant.wenta",
)
CONTROL_OPTIONS = (
    "bsa.roomair.control_options", "bsa.roomair.radiant_proposal", "bsa.roomair.preheat_options",
    *VENTILATION_DUTY,
)
PRODUCT_SPECS = ("bsa.roomair.product_specs", "bsa.roomair.product_specs.samsung")
SANITARY_INPUTS = (
    "bsa.split_system.sanitary_inputs", "bsa.split_system.room_labels", "bsa.roomair.room_use",
    "bsa.roomair.occupancy_schedule", "bsa.roomair.outdoor_loads", "bsa.unit_selection.temperatures",
)

FIELD_CHECKS = ("bsa.split_system.field_checks", "bsa.project_inputs")
AIR_SAMPLES = (
    "bsa.split_system.air_samples", "bsa.split_system.coincident",
    "bsa.split_system.acoustic_levels", "bsa.split_system.rating_curve", *FIELD_CHECKS,
)

WATER_TRIALS = (
    "bsa.roomair.radiant_trials", "bsa.roomair.control_checks", "bsa.roomair.simulation_time",
)

BOUNDARY_GEOMETRY = ("bsa.split_system.space_boundaries", "bsa.split_system.opening_policy")
ROOM_GEOMETRY = (
    "bsa.roomair.survey", "bsa.field.spaces", *BOUNDARY_GEOMETRY, *ROOM_LOADS[1:],
)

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
    Boundary("room geometry", ROOM_GEOMETRY, ("shapely",)),
    Boundary("wall contacts", ("bsa.split_system.space_boundaries",), ("shapely",)),
    Boundary("thermal openings", ("bsa.split_system.opening_policy",), ("shapely",)),
    Boundary(
        "surveyed room records",
        ("bsa.split_system.survey_rooms", "bsa.field.spaces", *BOUNDARY_GEOMETRY),
        ("shapely",),
    ),
    Boundary("room boundaries", ("bsa.roomair.room_boundaries",), ("shapely",)),
    Boundary("service capture", ("bsa.plant.service_capture", "bsa.project_inputs")),
    Boundary(
        "issue evidence",
        (
            "bsa.plant.review_evidence", "bsa.plant.service_capture", "bsa.plant.service_topology",
            "bsa.project_inputs", "bsa.source_refs", "bsa.workspace",
        ),
    ),
    Boundary("service topology", ("bsa.plant.service_topology",)),
    Boundary("handler snapshot", ("bsa.plant.bank_snapshot", "bsa.plant.service_topology")),
    Boundary("handler changes", ("bsa.plant.bank_changes",)),
    Boundary("design fields", ("bsa.plant.design_fields",)),
    Boundary("passage rules", ("bsa.plant.passage_rules", "bsa.plant.design_fields")),
    Boundary(
        "pipe receipt",
        (
            "bsa.plant.pipe_receipt",
            "bsa.plant.service_topology",
            "bsa.plant.drain_hydraulics",
            "bsa.plant.design_fields",
        ),
    ),
    Boundary("fan curve", ("bsa.plant.fan_curve", "bsa.plant.wenta")),
    Boundary("drain hydraulics", ("bsa.plant.drain_hydraulics", "bsa.plant.design_fields")),
    Boundary("service clearance", ("bsa.plant.service_clearance",), ("shapely",)),
    Boundary(
        "gravity branch",
        (
            "bsa.plant.gravity_branch",
            "bsa.plant.design_fields",
            "bsa.plant.drain_hydraulics",
            "bsa.plant.service_clearance",
        ),
        ("shapely",),
    ),
    Boundary("outdoor loads", ("bsa.roomair.outdoor_loads",)),
    Boundary("occupancy schedule", ("bsa.roomair.occupancy_schedule",)),
    Boundary("room loads", ROOM_LOADS),
    Boundary("terminal catalogue", TERMINAL_CATALOGUE),
    Boundary("rating curve", ("bsa.split_system.rating_curve",), ("numpy",)),
    Boundary(
        "shared room branches",
        (
            "bsa.plant.bank_branches",
            "bsa.plant.wenta",
            "bsa.air_coverage",
            "bsa.field.spaces",
            "bsa.split_system.rating_curve",
            *ROOM_LOADS,
            *TERMINAL_CATALOGUE,
        ),
        ("numpy", "shapely"),
    ),
    Boundary(
        "room duty equivalence",
        ("bsa.plant.bank_equivalence", "bsa.split_system.mounting", "bsa.split_system.product_data"),
    ),
    Boundary("water trial records", WATER_TRIALS),
    Boundary(
        "water comparison reports",
        (
            "bsa.roomair.radiant_report", "bsa.roomair.emitter_report", "bsa.roomair.case_report",
            *WATER_TRIALS,
        ),
    ),
    Boundary("radiant proposal", ("bsa.roomair.radiant_proposal",)),
    Boundary("water properties", ("bsa.roomair.water_properties",), ("numpy",)),
    Boundary(
        "emitter selection",
        ("bsa.roomair.emitter", "bsa.roomair.radiant_proposal", "bsa.roomair.water_properties"),
        ("numpy",),
    ),
    Boundary("control result", ("bsa.roomair.control_result", "bsa.roomair.control_checks")),
    Boundary("control checks", ("bsa.roomair.control_checks",)),
    Boundary("coil dispatch", ("bsa.plant.bank_startup",)),
    Boundary(
        "prestart control",
        ("bsa.plant.prestart_control", "bsa.plant.bank_startup"),
        ("numpy",),
    ),
    Boundary("simulation time", ("bsa.roomair.simulation_time",)),
    Boundary("coil steps", COIL_METERS, ("numpy",)),
    Boundary(
        "water step check",
        ("bsa.roomair.emitter_steps", "bsa.roomair.water_properties", *COIL_METERS),
        ("numpy",),
    ),
    Boundary(
        "control prediction",
        (
            "bsa.roomair.control_prediction", "bsa.split_system.service_zones", "bsa.field.spaces",
            "bsa.unit_selection.capacity", "bsa.unit_selection.catalogue", "bsa.unit_selection.winter",
            *ROOM_LOADS,
        ),
        ("shapely",),
    ),
    Boundary(
        "control evidence",
        (
            "bsa.roomair.control_evidence", "bsa.issue_files", "bsa.workspace",
            "bsa.source_refs", "bsa.project_inputs",
        ),
    ),
    Boundary("hourly meters", ("bsa.roomair.hourly_meters", "bsa.roomair.simulation_time"), ("numpy",)),
    Boundary(
        "annual checks",
        ("bsa.roomair.annual_checks", "bsa.roomair.comfort", "bsa.roomair.comfort_hours"),
        ("numpy",),
    ),
    Boundary(
        "handler history",
        ("bsa.plant.bank_history", "bsa.roomair.hourly_meters", "bsa.roomair.simulation_time"),
        ("numpy",),
    ),
    Boundary("ventilation duty", VENTILATION_DUTY),
    Boundary("sanitary inputs", SANITARY_INPUTS),
    Boundary("control options", CONTROL_OPTIONS),
    Boundary("catalogue data", PRODUCT_SPECS),
    Boundary("electricity basis", ("bsa.roomair.electricity_basis",)),
    Boundary("preheat options", ("bsa.roomair.preheat_options",)),
    Boundary(
        "room brief",
        (
            "bsa.roomair.design_brief", "bsa.roomair.simulation_time",
            "bsa.roomair.electricity_basis", "bsa.unit_selection.catalogue",
            "bsa.unit_selection.winter", *CONTROL_OPTIONS, *PRODUCT_SPECS, *SANITARY_INPUTS,
        ),
    ),
    Boundary("ventilation geometry", ("bsa.split_system.ventilation_geometry",), ("shapely",)),
    Boundary("field checks", FIELD_CHECKS),
    Boundary("simultaneous readings", ("bsa.split_system.coincident", *FIELD_CHECKS)),
    Boundary(
        "traverse stations",
        ("bsa.split_system.field_stations", "bsa.field.spaces", *FIELD_CHECKS),
        ("shapely",),
    ),
    Boundary("sound levels", ("bsa.split_system.acoustic_levels",), ("numpy",)),
    Boundary("air samples", AIR_SAMPLES, ("numpy",)),
    Boundary(
        "instrument export",
        ("bsa.split_system.air_log", "bsa.issue_files", "bsa.workspace", "bsa.source_refs", *AIR_SAMPLES),
        ("numpy",),
    ),
    Boundary("wind exposure", ("bsa.plant.wind_exposure",), ("numpy",)),
    Boundary("intake checks", ("bsa.plant.intake_checks", "bsa.plant.wind_exposure"), ("numpy",)),
    Boundary("air coverage", ("bsa.air_coverage",), ("numpy", "shapely")),
)
