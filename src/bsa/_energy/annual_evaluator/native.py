"""Generate one candidate with the existing OpenStudio author and native EnergyPlus."""

import os
import subprocess
from pathlib import Path

from .. import annual_energy, energy_completion, work_area
from ..readback.codec import dump_json
from ..source_refs import file_hash

METER = "Electricity:Facility"
TEMPERATURE = "Zone Mean Air Temperature"
ENGINE_FILES = ("engine.log", "eplusout.err", "eplusout.end", "eplusout.sql")
MODEL_FILES = ("model.osm", "model.idf", "weather.epw")


def _reporting(folder):
    """Keep saved OSM and translated IDF in sync, with a portable EPW link."""
    import openstudio as os

    osm = os.path(str(folder / "model.osm"))
    model = os.model.Model.load(osm).get()
    weather = model.weatherFile().get()
    if not weather.makeUrlRelative(os.path(str(folder))) or weather.url().get() != "weather.epw":
        raise ValueError("Could not bind the local weather file")
    # No financial objective, tariffs or price escalation assumptions in this study.
    model.getLifeCycleCostParameters().setUseNISTFuelEscalationRates(False)
    temperature = os.model.OutputVariable(TEMPERATURE, model)
    temperature.setKeyValue("*")
    temperature.setReportingFrequency("Hourly")
    meter = os.model.OutputMeter(model)
    meter.setName(METER)
    meter.setReportingFrequency("Hourly")
    if not model.save(osm, True):
        raise ValueError("Could not save the annual candidate")
    saved = os.model.Model.load(osm).get()
    if saved.weatherFile().get().url().get() != "weather.epw":
        raise ValueError("The saved weather reference is not portable")
    translator = os.energyplus.ForwardTranslator()
    workspace = translator.translateModel(saved)
    target = os.path(str(folder / "model.idf"))
    if translator.errors() or not workspace.save(target, True):
        raise ValueError("OpenStudio failed to translate the annual candidate")


def run(folder, project, weather, weather_meta, engine):
    import openstudio

    run_options = dict(
        cwd=folder,
        env={**os.environ, **work_area.environment(folder)},
        stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    exe = Path(engine).resolve()
    digest = file_hash(exe)
    version = subprocess.check_output([str(exe), "--version"], text=True, timeout=30, **run_options).strip()
    if openstudio.energyPlusVersion() != "25.2.0" or "25.2.0-" not in version:
        raise ValueError("Expected the matching OpenStudio and EnergyPlus 25.2.0 host")
    climate = folder / "weather.epw"
    climate.write_bytes(annual_energy.weather_bytes(weather))
    if file_hash(climate) != project["weather"]["sha256"]:
        raise ValueError("Weather changed during candidate preparation")
    lighting = project["building"]["baseline_lighting_w_m2"]
    geometry = annual_energy.build(project, climate, weather_meta, lighting, folder)
    _reporting(folder)
    bound = {name: file_hash(folder / name) for name in MODEL_FILES}
    with (folder / "engine.log").open("xb") as log:
        process = subprocess.run(
            [str(exe), "-w", climate.name, "model.idf"],
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=project["solver"]["max_runtime_s"],
            **run_options,
        )
    proof = energy_completion.inspect(folder, process.returncode, version, digest)
    dump_json(folder / "completion.json", proof)
    if digest != file_hash(exe) or any(file_hash(folder / name) != h for name, h in bound.items()):
        raise ValueError("The solver or inputs changed during simulation")
    if not proof["completion_verified"]:
        raise ValueError("EnergyPlus execution failed or completion is unverified. Inspect completion.json")
    return geometry, proof
