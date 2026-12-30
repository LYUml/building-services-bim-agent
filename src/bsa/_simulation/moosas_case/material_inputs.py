"""Opt in to explicit assembly data for the generated EnergyPlus model only."""

from ..room_envelope import validate


def bind(model, native, case):
    if case["energyplus_envelope"] != "model" or "envelope" not in native:
        raise ValueError("Select model properties from a declared room envelope for EnergyPlus")
    envelope = validate(model, native["envelope"])
    for pane in case["windows"]:
        uid = pane["uid"]
        values = envelope["windows"][uid]
        if values["opening_type"] == "FixedWindow" and pane["open_area_fraction"] != 0:
            raise ValueError("Fixed window cannot have a nonzero open area: " + uid)
        if max(values["solar_heat_gain_coefficient"], values["visible_transmittance"]) >= 1:
            raise ValueError("EnergyPlus simple glass requires both fractions strictly below one: " + uid)
    return envelope
