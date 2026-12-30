"""gbXML surface types and physical field names with SI units."""

ROLES = {"floor": "SlabOnGrade", "roof": "Roof", "exterior_wall": "ExteriorWall"}
PHYSICAL = {
    "thickness_m": ("Thickness", "Meters"),
    "conductivity_w_mk": ("Conductivity", "WPerMeterK"),
    "density_kg_m3": ("Density", "KgPerCubicM"),
    "specific_heat_j_kgk": ("SpecificHeat", "JPerKgK"),
}
FRACTIONS = {
    "thermal_absorptance": "ExtIR",
    "solar_absorptance": "ExtSolar",
    "visible_absorptance": "ExtVisible",
}
GLASS = {
    "u_factor_w_m2k": ("U-value", dict(unit="WPerSquareMeterK")),
    "solar_heat_gain_coefficient": ("SolarHeatGainCoeff", dict(unit="Fraction")),
    "visible_transmittance": ("Transmittance", dict(unit="Fraction", type="Visible", surfaceType="Both")),
}
