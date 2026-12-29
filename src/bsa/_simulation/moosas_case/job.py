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


def execute(folder, model, geometry, scenario, epw, *, daylight_only=False):
    source = climate(epw)
    digest = file_hash(source)
    copy = folder / "climate.epw"
    shutil.copyfile(source, copy)
    site = weather.inspect(copy)
    request = dict(geometry=geometry, scenario=scenario, weather=site)
    dump_json(folder / "request.json", request)
    conversion = folder / "topology"
    conversion.mkdir()
    openings = None if model.glazing else geometry["openings"]
    native = moosas_rdf.build(conversion, model, openings=openings)
    native.rename(folder / "geometry.ttl")
    action = "daylight" if daylight_only else "run"
    command = moosas_runtime.command(Path(__file__).with_name("engine.py"), action)
    results = isolated.execute(
        folder, "MOOSAS", command, extra=dict(MPLCONFIGDIR=str(folder / "plots"), OMP_NUM_THREADS="1")
    )
    if any(file_hash(p) != digest for p in (source, copy)):
        raise ValueError("Weather changed during the study")
    return dict(**request, weather_sha256=digest), results
