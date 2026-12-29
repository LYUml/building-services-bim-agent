"""Check the native shell and every net glass rectangle before simulation."""

import re
from math import dist, isclose, sqrt

from MoosasPy.model.building_templates import apply_building_template
from MoosasPy.model.io import load_model


def same_points(actual, expected, tolerance=1e-6):
    return len(actual) == len(expected) and all(
        sum(dist(p, q) <= tolerance for q in actual) == 1 for p in expected
    )


def _inspect(model, geometry):
    if len(model.spaceList) != 1 or model.voidList:
        raise ValueError("Expected one closed native zone")
    room = model.spaceList[0]
    if room.is_open() or room.id != "Space-1":
        raise ValueError("Unresolved native room")
    for measured, field in ((room.area, "area_m2"), (room.height, "height_m")):
        if not isclose(float(measured), geometry[field], abs_tol=1e-6, rel_tol=0):
            raise ValueError("Native zone differs in " + field)
    faces = room.getAllFaces(to_dict=True)
    windows = {w.Uid: w for w in faces["MoosasGlazing"]}
    if (
        faces["MoosasSkylight"]
        or len(windows) != len(faces["MoosasGlazing"])
        or windows.keys() != geometry["openings"].keys()
    ):
        raise ValueError("Missing, duplicate or unexpected native glazing")
    for key, w in windows.items():
        request = geometry["openings"][key]
        if not same_points(list(w.face.exterior.coords)[:-1], request["polygon_m"]) or not isclose(
            w.area, request["area_m2"], abs_tol=1e-6, rel_tol=0
        ):
            raise ValueError("Native glazing differs from request: " + key)
    return windows


def prepare(job, scenario, geometry, output, *, thermal=False):
    model = load_model(job / "geometry.ttl")
    windows = _inspect(model, geometry)
    if thermal:
        from . import datum

        datum.apply(model, job / "geometry.ttl", scenario, geometry)
    apply_building_template(model, scenario["template"])
    for spec in scenario["windows"]:
        # The native converter scales both dimensions of a dor_pl2 opening.
        # Keep similar rectangles. Check actual dimensions in the emitted PRJ.
        windows[spec["uid"]].operable = sqrt(spec["open_area_fraction"])
    target = output / "analysis.ttl"
    model.save(target)
    text = target.read_text(encoding="utf8")
    # The exporter generates one random building token per save. Assign
    # a portable identity to this single building and reopen the result.
    keys = re.findall(r"<Building0x[a-zA-Z0-9]{4}>", text)
    if len(keys) != 2 or keys[0] != keys[1]:
        raise ValueError("Unexpected analysis building identity")
    target.write_text(text.replace(keys[0], "<urn:bsa:study:building>"), encoding="utf8", newline="\n")
    if "file:" in text:
        raise ValueError("The study RDF contains a local file reference")
    reopened = load_model(target)
    saved = _inspect(reopened, geometry)
    for uid, window in windows.items():
        if not isclose(saved[uid].operable, window.operable, rel_tol=0, abs_tol=1e-6):
            raise ValueError("Reopened glazing differs in opening scale")
    return model
