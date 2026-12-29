"""Audit gensky arguments, sky normalization and the generated hemispheres."""

from datetime import datetime
from math import isclose, isfinite, pi

HEMISPHERES = (
    "skyfunc glow sky_mat 0 0 4 1 1 1 0 sky_mat source sky 0 0 4 0 0 1 180 "
    "skyfunc glow ground_glow 0 0 4 1 .8 .5 0 ground_glow source ground 0 0 4 0 0 -1 180"
)


def numbers(tokens, count):
    if len(tokens) != count:
        raise ValueError("Missing Radiance values")
    result = tuple(map(float, tokens))
    if not all(map(isfinite, result)):
        raise ValueError("Nonfinite Radiance input")
    return result


def inspect(text, request):
    # Never admit commands, includes, path substitutions or alternate functions.
    if not text.isascii() or any(c in text for c in "!\\$\x60\x00"):
        raise ValueError("Invalid character in generated Radiance scene")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    header = lines[0].split() if lines else []
    if (
        len(header) != 16
        or header[:2] != ["#", "gensky"]
        or header[5:7] != ["-c", "-a"]
        or (header[8::2] != ["-o", "-m", "-g", "-B"])
    ):
        raise ValueError("Expected the executed overcast gensky arguments")
    sky, site = request["scenario"]["daylight"], request["weather"]
    stamp = datetime.fromisoformat(sky["local_time"])
    reference = sky["diffuse_horizontal_lux"]
    month, day, hour, latitude, longitude, meridian, ground, power = numbers(header[2:5] + header[7::2], 8)
    expected = stamp.hour + stamp.minute / 60 + stamp.second / 3600
    if (
        (month, day) != (stamp.month, stamp.day)
        or abs(hour - expected) > 1e-8
        or abs(latitude - site["latitude"]) > 0.005001
        or abs(longitude + site["longitude"]) > 0.005001
        or abs(meridian + 15 * site["utc_offset_hours"]) > 1e-6
        or ground != 0.2
        or not isclose(power * 179, reference, rel_tol=1e-8)
    ):
        raise ValueError("Executed sky differs from the declared light level, time or site")
    tokens = " ".join(line for line in lines if not line.startswith("#")).split()
    first = "void brightfunc skyfunc 2 skybr skybright.cal 0 3 2".split()
    last = HEMISPHERES.split()
    at = len(first) + 2
    if tokens[: len(first)] != first or tokens[at : at + len(last)] != last:
        raise ValueError("Unexpected sky or ground primitives")
    zenith, reflected = numbers(tokens[len(first) : at], 2)
    # Integrate the ideal overcast luminance Lz(1+2sin(altitude))/3.
    # Check the rounded coefficients before skybright.cal blends the horizon.
    ideal_lux = zenith * (7 * pi / 9) * 179
    if not isclose(ideal_lux, reference, rel_tol=0.001) or not isclose(
        reflected * pi, power * ground, rel_tol=0.001
    ):
        raise ValueError("Overcast sky coefficients differ from diffuse horizontal illuminance")
    return tokens[at + len(last) :], dict(
        reference_lux=reference,
        ideal_overcast_lux=ideal_lux,
        ground_reflectance=ground,
        latitude=latitude,
        longitude=-longitude,
        standard_meridian_deg=-meridian,
        local_time=sky["local_time"],
    )
