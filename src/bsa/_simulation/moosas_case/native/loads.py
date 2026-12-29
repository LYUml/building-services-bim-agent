"""Translate the actual thermal request to explicit ideal-loads inputs."""

import numpy as np

from .schedules import Writer


def _equipment(idf, zone, writer):
    (lights,) = idf.idfobjects["LIGHTS"]
    lights.Schedule_Name, lights.Lighting_Level = writer.fractional("Lighting", zone.lighting_w)
    lights.Design_Level_Calculation_Method = "LightingLevel"
    lights.Watts_per_Floor_Area = ""
    lights.Fraction_Radiant = zone.internal_radiant_fraction
    lights.Fraction_Visible = 0
    (equipment,) = idf.idfobjects["ELECTRICEQUIPMENT"]
    equipment.Schedule_Name, equipment.Design_Level = writer.fractional("Equipment", zone.equipment_w)
    equipment.Design_Level_Calculation_Method = "EquipmentLevel"
    equipment.Watts_per_Floor_Area = ""
    equipment.Fraction_Radiant = zone.internal_radiant_fraction

    # MOOSAS' sensible-only request provides a gain, not an occupant metabolism
    # or latent split. Transfer exactly that gain with no associated fuel use.
    sensible = zone.internal_w - zone.equipment_w - zone.lighting_w
    schedule, rating = writer.fractional("Occupants", sensible)
    idf.newidfobject(
        "OTHEREQUIPMENT",
        Name="Occupant sensible gain",
        Fuel_Type="None",
        Zone_or_ZoneList_or_Space_or_SpaceList_Name=zone.zone_id,
        Schedule_Name=schedule,
        Design_Level_Calculation_Method="EquipmentLevel",
        Design_Level=rating,
        Fraction_Latent=0,
        Fraction_Radiant=zone.internal_radiant_fraction,
        Fraction_Lost=0,
    )


def _control(idf, zone, writer):
    heat, cool = zone.heat_setpoint_c, zone.cool_setpoint_c
    on = zone.hvac_enabled.astype(bool)
    if np.any(on & ~(np.isfinite(heat) & np.isfinite(cool))):
        raise ValueError("Expected paired thermostat setpoints during occupied operation")
    availability = writer.schedule("Availability", on.astype(int), "On/Off")
    (control,) = idf.idfobjects["ZONECONTROL:THERMOSTAT"]
    control.Control_Type_Schedule_Name = writer.schedule("Thermostat", on.astype(int) * 4, "Control Type")
    (thermostat,) = idf.idfobjects["THERMOSTATSETPOINT:DUALSETPOINT"]
    # Unused setpoints are ignored by the disabled thermostat and system.
    thermostat.Heating_Setpoint_Temperature_Schedule_Name = writer.schedule(
        "Heating", np.where(on, heat, np.nanmin(heat)), "Temperature"
    )
    thermostat.Cooling_Setpoint_Temperature_Schedule_Name = writer.schedule(
        "Cooling", np.where(on, cool, np.nanmax(cool)), "Temperature"
    )
    (ideal,) = idf.idfobjects["ZONEHVAC:IDEALLOADSAIRSYSTEM"]
    ideal.Availability_Schedule_Name = availability
    ideal.Dehumidification_Control_Type = "None"
    ideal.Cooling_Sensible_Heat_Ratio = ""
    ideal.Design_Specification_Outdoor_Air_Object_Name = ""


def apply(idf, zone):
    for key, items in list(idf.idfobjects.items()):
        if key.startswith("SCHEDULE:") or key in ("PEOPLE", "DESIGNSPECIFICATION:OUTDOORAIR"):
            for obj in list(items):
                idf.removeidfobject(obj)
    writer = Writer(idf)
    _equipment(idf, zone, writer)
    _control(idf, zone, writer)
    # Use a single scheduled bulk outdoor-air exchange. The source combines
    # infiltration, mechanical air and occupant-related fresh air here.
    (flow,) = idf.idfobjects["ZONEINFILTRATION:DESIGNFLOWRATE"]
    flow.Schedule_Name, flow.Design_Flow_Rate = writer.fractional("Outdoor Air", zone.ventilation_m3_h / 3600)
    flow.Design_Flow_Rate_Calculation_Method = "Flow/Zone"
    flow.Flow_Rate_per_Exterior_Surface_Area = ""
    flow.Constant_Term_Coefficient = 1
    flow.Temperature_Term_Coefficient = 0
    flow.Velocity_Term_Coefficient = 0
    flow.Velocity_Squared_Term_Coefficient = 0
