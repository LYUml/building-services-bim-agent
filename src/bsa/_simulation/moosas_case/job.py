"""Stage a read-only model and weather snapshot in the host work area."""

import shutil
from pathlib import Path

from .. import moosas_runtime, workspace
from ..model_adapters import isolated, moosas_rdf
from ..readback.codec import dump_json
from ..source_refs import file_hash
from . import weather

BUNDLED = "CHN_BJ_Beijing-Nanyuan.AP.545120_TMYx.epw"


def climate(project_epw):
    if project_epw is None:
        return moosas_runtime.locate().parents[1] / "MoosasPy/db" / BUNDLED
    src = Path(project_epw).resolve()
    if not workspace.allowed(src) or src.suffix.lower() != ".epw" or not src.is_file():
        raise ValueError("Select a project EPW weather file")
    return src


def stage(folder, model, geometry, scenario, epw, *, inspect_weather=weather.inspect):
    source = climate(epw)
    digest = file_hash(source)
    copy = folder / "climate.epw"
    shutil.copyfile(source, copy)
    site = inspect_weather(copy)
    request = dict(geometry=geometry, scenario=scenario, weather=site, weather_sha256=digest)
    conversion = folder / "topology"
    conversion.mkdir()
    openings = None if model.glazing else geometry["openings"]
    native = moosas_rdf.build(conversion, model, openings=openings)
    native.rename(folder / "geometry.ttl")
    return request


def _thermal_geometry(geometry):
    """Supply the worker with the same outward-facing patches as the geometry adapter."""
    from shapely import from_wkt

    from ..readback.prism_faces import surfaces

    base = geometry["floor_m"]
    prism = surfaces(from_wkt(geometry["boundary"]), base, base + geometry["height_m"])
    return dict(
        geometry,
        idf_faces={
            f"Space-1-face-Space-1-{i}": ("roof" if kind == "ceiling" else kind, vertices)
            for i, (kind, vertices) in enumerate(prism)
        },
    )


def invoke(folder, action, request, epw, *, environment=None, timeout=180):
    if action == "run":
        request = dict(request, geometry=_thermal_geometry(request["geometry"]))
    dump_json(folder / "request.json", request)
    command = moosas_runtime.command(Path(__file__).with_name("engine.py"), action)
    extra = dict(MPLCONFIGDIR=str(folder / "plots"), OMP_NUM_THREADS="1")
    extra.update(environment or {})
    results = isolated.execute(folder, "MOOSAS", command, extra=extra, timeout=timeout)
    if any(file_hash(p) != request["weather_sha256"] for p in (climate(epw), folder / "climate.epw")):
        raise ValueError("Weather changed during the study")
    return results


def execute(folder, model, geometry, scenario, epw, *, daylight_only=False):
    request = stage(folder, model, geometry, scenario, epw)
    action = "daylight" if daylight_only else "run"
    return request, invoke(folder, action, request, epw)
