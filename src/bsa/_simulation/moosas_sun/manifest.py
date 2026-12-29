"""Verify the actual tool paths, options and file identities before removing host paths."""

from pathlib import Path

from ..readback.codec import load_json
from ..source_refs import file_hash
from . import evidence

SHARED = (
    "scene.rad",
    "black.rad",
    "coefficients.rad",
    "weather.wea",
    "receiver.rad",
    "suns.rad",
    "sunmods.txt",
)
TOOLS = ("oconv", "gendaymtx", "rfluxmtx", "rcontrib")


def identity(rad):
    names = [f"bin/{name}.exe" for name in TOOLS] + ["lib/reinhartb.cal"]
    return {name: file_hash(rad / name) for name in names}


def _check_run(data, rad, hashes, n, values, sun):
    expected = {
        k: dict(path=str(rad / "bin" / (k + ".exe")), sha256=hashes["bin/" + k + ".exe"]) for k in TOOLS
    }
    if data["tools"] != expected:
        raise ValueError("Annual solver executable identity changed")
    sky = f"gendaymtx -of -O0 -m {values['sky_subdivision']} -r 0.0 "
    commands = [
        sky + "-D suns.rad -M sunmods.txt weather.wea",
        sky + "-d weather.wea",
        (
            f"rfluxmtx -u- -I+ -y {n} -n 1 -ad {values['ambient_divisions']} "
            f"-lw 1e-05 -aa 0 -faf -ab {values['ambient_bounces']} - receiver.rad coefficients.rad"
        ),
    ]
    if sun:
        commands.extend(
            [
                "oconv black.rad suns.rad",
                f"rcontrib -I+ -V+ -ab 0 -n 1 -y {n} -faf -dc 1 -dt 0 -dj 0 -st 0 -ss 0 -lw 1e-06 -M sunmods.txt sun.oct",
            ]
        )
    result = []
    for spec, record in zip(commands, data["commands"], strict=True):
        tool, *args = spec.split()
        if (
            record["command"] != [expected[tool]["path"], *args]
            or record["returncode"]
            or (tool != "gendaymtx" and record["stderr"].strip())
        ):
            raise ValueError("Unresolved annual solver command or diagnostic in " + tool)
        result.append(dict(program=tool, arguments=args, returncode=0))
        if record["stderr"].strip():
            result[-1]["warnings"] = record["stderr"].strip().splitlines()
    if result[0].get("warnings") != result[1].get("warnings"):
        raise ValueError("Inconsistent sky diagnostics between total and direct runs")
    return result


def inspect(folder: Path, rad, hashes, site, n, values, native):
    data = load_json(folder / "manifest.json")
    location = dict(
        latitude=site["latitude"],
        longitude_east=site["longitude"],
        utc_offset_hours=site["utc_offset_hours"],
        altitude_m=site["elevation_m"],
    )
    expected = dict(
        schema_version=1,
        metric_profile="fixed_state",
        shading_state="as_modelled",
        shape=[n, 8760],
        dtype="float32",
        units="lux",
        axis_order=["sensor", "time"],
        sky_subdivision=values["sky_subdivision"],
        sky_rows="ground first; Reinhart sky follows",
        time_basis="local standard, hour midpoint, non-leap synthetic year 2001",
        files={k: k for k in (*evidence.CSV, *evidence.ARRAYS)},
        warnings=native["warnings"],
    )
    request = {k: v for k, v in data["request"].items() if k not in ("wea_file", "output_dir")}
    if (
        request != values
        or any(data.get(k) != v for k, v in expected.items())
        or native["points"] != n
        or native["hours"] != 8760
        or data["location"].keys() != location.keys()
        or not all(abs(data["location"][k] - v) < 1e-9 for k, v in location.items())
    ):
        raise ValueError("Annual model, site, time or numerical settings differ from request")
    source = ("scene.rad", "coefficients.rad", "weather.wea", "sensors.pts", "receiver.rad")
    checks = {name: file_hash(folder / name) for name in source}
    if data["hashes"] != checks:
        raise ValueError("Annual solver inputs differ from manifest")
    commands = _check_run(data, rad, hashes, n, values, bool((folder / "sunmods.txt").read_bytes().strip()))
    return dict(
        **expected,
        location=location,
        request=request,
        hashes=checks,
        method=data["method"],
        commands=commands,
        engines=hashes,
        optics=data["optics"],
    )
