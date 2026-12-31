"""One-zone hydronic emitter counterfactual on a fixed installed air system."""

import re

from .radiant_proposal import (
    WATER_CP as WATER_CP,
    WATER_DENSITY as WATER_DENSITY,
    proposal as proposal,
    shares as shares,
    validate as validate,
)

UNIT = "ZoneHVAC:Baseboard:RadiantConvective:Water"
PUMP = "Pumps:Electricity"
DISTRICT = "DistrictHeatingWater:Facility"
HOT = "Baseboard Hot Water Energy"
SURFACE = "Surface Inside Face System Radiation Heat Gain Energy"
RADIANT = "Baseboard Radiant Heating Energy"
CONVECTION = "Baseboard Convective Heating Energy"
RESPONSE = "Baseboard Total Heating Energy"
SUPPLY = "District Heating Water Energy"


def model(text, p):
    """Insert a single first-priority heating device into the expanded PTHP model."""
    k = p["key"]
    pattern = r"(?is)ZoneHVAC:EquipmentList,\s+" + re.escape(k) + r" Equipment,.*?;"
    found = re.findall(pattern, text)
    if (
        len(found) != 1
        or "PlantLoop," in text
        or any(t in text for t in ("Baseboard:", "DistrictHeating:"))
    ):
        raise ValueError(
            "Radiant trial requires a single air-only starting list per zone"
        )
    fields = [t.strip() for t in re.sub(r"!.*", "", found[0]).rstrip(";").split(",")]
    if fields[2:7] != [
        "SequentialLoad",
        "ZoneHVAC:PackagedTerminalHeatPump",
        k + " PTHP",
        "1",
        "1",
    ] or any(fields[7:]):
        raise ValueError("Unrecognised zone equipment order")
    equipment = f"ZoneHVAC:EquipmentList,{k} Equipment,SequentialLoad,{UNIT},{k} Emitter,2,1,,,ZoneHVAC:PackagedTerminalHeatPump,{k} PTHP,1,2,,;"
    text = text.replace(found[0], equipment)
    surfaces = ",".join(f"{key},{part}" for key, part in p["receivers"].items())
    q = p["design_m3_s"]
    mean = p["supply_c"] - p["drop_k"] / 2
    text += f"""
{UNIT}:Design,EmitterDesign,HeatingDesignCapacity,,,0.001,{p["radiant_fraction"]},0;
{UNIT},{k} Emitter,EmitterDesign,Running,CircuitFlow,CircuitReturn,{mean},{p["design_kg_s"]},{p["rated_w"]},{q},{surfaces};
Pump:VariableSpeed,{k} Pump,HeatIn,PumpOut,{q},{p["pump_pa"]},{p["pump_w"]},{p["motor_efficiency"]},0,0,1,0,0,0,Intermittent;
DistrictHeating:Water,{k} WaterInput,PumpOut,HeatOut,{p["source_w"]};
Branch,FlowBranch,,Pump:VariableSpeed,{k} Pump,HeatIn,PumpOut,DistrictHeating:Water,{k} WaterInput,PumpOut,HeatOut;
Branch,ReturnBranch,,{UNIT},{k} Emitter,CircuitFlow,CircuitReturn;
BranchList,FlowBranches,FlowBranch;
BranchList,ReturnBranches,ReturnBranch;
ScheduleTypeLimits,HeatingWater,20,80,Continuous,Temperature;
Schedule:Constant,HWTarget,HeatingWater,{p["supply_c"]};
SetpointManager:Scheduled,HeatSupplyTemp,Temperature,HWTarget,HeatOut;
PlantEquipmentList,HeatList,DistrictHeating:Water,{k} WaterInput;
PlantEquipmentOperation:HeatingLoad,HeatDemand,0,{p["source_w"] * 100},HeatList;
PlantEquipmentOperationSchemes,HeatRule,PlantEquipmentOperation:HeatingLoad,HeatDemand,Running;
PlantLoop,HeatingLoop,Water,,HeatRule,HeatOut,98,5,{q},0,{p["loop_l"] / 1000},HeatIn,HeatOut,FlowBranches,,CircuitFlow,CircuitReturn,ReturnBranches,,SequentialLoad;
"""
    for signal in (
        SURFACE,
        SUPPLY,
        "Pump Electricity Energy",
        HOT,
        RADIANT,
        CONVECTION,
        RESPONSE,
    ):
        text += f"Output:Variable,*,{signal},Hourly;\n"
    text += f"Output:Variable,{k} Emitter,{HOT},Detailed;\n"
    if "rating" in p:
        from .emitter_steps import requests

        text += requests(k)
    text += f"Output:Meter,{DISTRICT},Hourly;\n"
    for freq in ("Hourly", "Monthly", "RunPeriod"):
        text += f"Output:Meter,{PUMP},{freq};\n"
    return text
