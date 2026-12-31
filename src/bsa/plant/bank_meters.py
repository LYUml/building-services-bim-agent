"""Shared EnergyPlus control expressions and units consumed by the SQL checks."""

# Preserve timestep coil balances before hourly averaging.
QUANTITIES = {
    "Cooling": ("Cold * FlowTotal", "W"),
    "Heating": ("Hot * FlowTotal", "W"),
    "Reheat": ("Trim * FlowTotal", "W"),
    "Drain": ("(Wmix - Ws) * FlowTotal", "kg/s"),
    "Delta": ("(Hs - Hmix) * FlowTotal", "W"),
    "StateHold": ("Unsafe", ""),
    "Supply": ("Ts", "C"),
    "Humidity": ("Ws", "kgWater/kgDryAir"),
    "Overflow": ("Over", ""),
    "Branch": ("BranchHeat", "W"),
}
