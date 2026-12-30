"""Validate a separate scenario without guessing exposure from a room boundary."""

import re
from datetime import datetime
from math import isclose

from ..readback.footprints import polygon
from ..readback.glazing import canonical_footprint, place
from ..readback.model import identifier, number, point

SCHEMA = "bsa.moosas-study/1"
MEASURED = "bsa.moosas-study/2"
TEMPLATE = "CN/GB55015-2021/3A/Office"
FIELDS = "schema scope basis frame space_uid area_m2 height_m north template weather idf_ground_c daylight airflow windows"


def _fields(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields.split()):
        raise ValueError("Required study fields: " + fields)


def _bounded(value, low, high, name):
    if not low <= number(value) <= high:
        raise ValueError("Outside supported range for " + name)
    return value


def _pressure(value):
    value = _bounded(value, -1000, 1000, "pressure")
    if not isclose(round(value, 3), value, abs_tol=1e-10, rel_tol=0):
        raise ValueError("CONTAM pressure must be specified to a millipascal or coarser")


def _scenarios(data, external, *, annual=False):
    measured = isinstance(data, dict) and data.get("schema") == MEASURED
    fields = FIELDS + (" glazing_source" if measured else "")
    if measured and "energyplus_envelope" in data:
        if not annual:
            raise ValueError("Model thermal properties require an annual EnergyPlus study")
        fields += " energyplus_envelope"
    _fields(data, fields)
    if measured and data["glazing_source"] != "model":
        raise ValueError("Measured studies require glazing_source set to model")
    if (
        data["schema"] not in (SCHEMA, MEASURED)
        or data["scope"] != "isolated_ground_floor"
        or data["north"] != "+Y"
    ):
        raise ValueError("Expected one isolated, ground-contact room with north along +Y")
    identifier(data["basis"], "study assumptions")
    if data["template"] != TEMPLATE:
        raise ValueError("Unsupported building template")
    if data["weather"] != ("project_epw" if external else "bundled_beijing"):
        raise ValueError("Weather selection differs from the scenario. Select the matching EPW explicitly")
    ground = data["idf_ground_c"]
    if not isinstance(ground, list) or len(ground) != 12:
        raise ValueError("Expected 12 explicit IDF ground-contact temperatures")
    for t in ground:
        _bounded(t, -60, 65, "IDF ground temperature")
    sky = data["daylight"]
    _fields(sky, "local_time sky diffuse_horizontal_lux")
    time = identifier(sky["local_time"], "local time")
    if sky["sky"] != "overcast" or datetime.fromisoformat(time).strftime("%Y-%m-%dT%H:%M:%S") != time:
        raise ValueError("Specify an overcast sky and local standard time without a zone")
    _bounded(sky["diffuse_horizontal_lux"], 1, 200000, "sky illuminance")
    airflow = data["airflow"]
    _fields(airflow, "isothermal_c leakage_pressure_pa")
    _bounded(airflow["isothermal_c"], -30, 60, "isothermal temperature")
    _pressure(airflow["leakage_pressure_pa"])
    windows = data["windows"]
    if not isinstance(windows, list) or not windows:
        raise ValueError("Specify the net glazed windows for this study")
    seen = set()
    for window in windows:
        _fields(
            window,
            "uid open_area_fraction pressure_pa"
            if measured
            else "uid sill_center_m width_m height_m open_area_fraction pressure_pa",
        )
        uid = identifier(window["uid"], "window UID")
        if not re.fullmatch(r"W-[A-Za-z][A-Za-z0-9_]{0,29}", uid) or uid.upper() in seen:
            raise ValueError("Expected a distinct window UID of the form W-East")
        seen.add(uid.upper())
        if not measured:
            point(window["sill_center_m"])
            _net_size(window)
        _bounded(window["open_area_fraction"], 0, 1, "open area fraction")
        _pressure(window["pressure_pa"])


def _net_size(window):
    for name in ("width_m", "height_m"):
        if number(window[name]) <= 0.2:
            raise ValueError("Window dimensions must exceed the IDF writer's two 0.1 m edge offsets")


def _windows(model, data, native):
    if data["schema"] == SCHEMA:
        if model.glazing or native.get("glazing"):
            raise ValueError("Do not overlay design glazing on existing windows")
        return data["windows"]
    panes = {p.uid: p for p in model.glazing}
    if native.get("glazing", len(panes)) != len(panes) or set(panes) != {w["uid"] for w in data["windows"]}:
        raise ValueError("Specify controls for exactly the measured net glazing in the model")
    windows = []
    for spec in data["windows"]:
        pane = panes[spec["uid"]]
        window = dict(
            uid=pane.uid, sill_center_m=pane.sill_center_m, width_m=pane.width_m, height_m=pane.height_m
        )
        _net_size(window)
        windows.append(window)
    return windows


def bind(observation, data, *, external, annual=False):
    """All surfaces are exposed except the ground floor. No zone selection by proximity."""
    _scenarios(data, external, annual=annual)
    model = observation.model
    if data["frame"] != model.frame or len(model.spaces) != 1:
        raise ValueError("Expected one room in the scenario coordinate frame")
    (room,) = model.spaces
    if data["space_uid"] != room.uid or room.height_m is None or len(room.loops_m) != 1:
        raise ValueError("Study requires the stated room UID, a uniform height and a single boundary")
    native = observation.native.get(room.uid) or {}
    if observation.evidence.get("quantity_conflicts") or native.get("skylights"):
        raise ValueError("Resolve existing glazing or conflicting native geometry before applying a scenario")
    footprint = canonical_footprint(room) if model.glazing else polygon(room)[0]
    for k, value in (("height_m", room.height_m), ("area_m2", footprint.area)):
        if not isclose(number(data[k], positive=True), value, abs_tol=1e-6, rel_tol=0):
            raise ValueError("Study differs from measured room " + k)
    if room.area_m2 is not None and abs(room.area_m2 - footprint.area) > 1e-6:
        raise ValueError("Reported room area differs from its boundary")
    floor = room.loops_m[0][0][2]
    openings = place(footprint, floor, room.height_m, _windows(model, data, native))
    properties = {}
    if "energyplus_envelope" in data:
        from . import material_inputs

        properties["energyplus_envelope"] = material_inputs.bind(model, native, data)
    return dict(
        **properties,
        room_uid=room.uid,
        frame=model.frame,
        area_m2=footprint.area,
        volume_m3=footprint.area * room.height_m,
        height_m=room.height_m,
        floor_m=floor,
        perimeter_m=footprint.length,
        boundary=footprint.wkt,
        openings=openings,
        **({"glazing_source": "model"} if model.glazing else {}),
        omitted_service_elements=len(model.elements),
        omitted_service_ports=sum(len(e.ports) for e in model.elements),
    )
