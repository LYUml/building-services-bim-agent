"""One explicit hourly request contract shared by IDF generation and SQL checks."""

# CSV field, EnergyPlus output variable, SQL key, native unit.
HOURLY = (
    ("zone_c", "Zone Mean Air Temperature", "SPACE-1", "C"),
    ("lighting_kwh", "Zone Lights Electricity Energy", "SPACE-1", "J"),
    ("equipment_kwh", "Zone Electric Equipment Electricity Energy", "SPACE-1", "J"),
    ("sensible_heating_kwh", "Zone Ideal Loads Supply Air Sensible Heating Energy", "SPACE-1_", "J"),
    ("total_heating_kwh", "Zone Ideal Loads Supply Air Total Heating Energy", "SPACE-1_", "J"),
    ("sensible_cooling_kwh", "Zone Ideal Loads Supply Air Sensible Cooling Energy", "SPACE-1_", "J"),
    ("total_cooling_kwh", "Zone Ideal Loads Supply Air Total Cooling Energy", "SPACE-1_", "J"),
)
OUTPUTS = tuple(v[1] for v in HOURLY)
