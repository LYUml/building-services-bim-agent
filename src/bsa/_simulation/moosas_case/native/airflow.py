"""No wind prediction. Apply only explicitly specified external pressures."""

import json
import shutil

from MoosasPy.simulation.airflow.network import buildNetworkFile, getZoneAndPath
from MoosasPy.simulation.airflow.parser import AIR_DENSITY
from MoosasPy.simulation.airflow.runner import AirflowRunner, VentPaths

from .contam import audit


def run(model, scenario, geometry, output):
    zones, paths = getZoneAndPath(model, calculate_heat=False)
    settings = scenario["airflow"]
    pressures = {w["uid"]: w["pressure_pa"] for w in scenario["windows"]}
    pressures["Space-1_leakage"] = settings["leakage_pressure_pa"]
    if len(zones) != 1 or {p.userName for p in paths} != pressures.keys():
        raise ValueError("Unmatched native airflow paths")
    for p in paths:
        p.pressure = pressures[p.userName]
    job = output.parent
    network = job / "network.json"
    buildNetworkFile(model=model, pathList=paths, zoneList=zones, networkFilePath=str(network))
    temp = settings["isothermal_c"]
    files = VentPaths.from_workspace(str(job / "flow"))
    result = AirflowRunner(
        model,
        network_dict=json.loads(network.read_text(encoding="utf8")),
        thermal=False,
        indoor_temperature=temp,
        outdoor_temperature=temp,
        wind_speed=0,
        paths=files,
    ).run()
    if not result.converged:
        raise ValueError("Airflow calculation did not converge")
    folder = job / "flow/project"
    report = audit(folder, geometry, scenario, paths, result.path_results, AIR_DENSITY)
    for ext in ("json", "prj", "lfr", "nfr"):
        shutil.copyfile(folder / ("model." + ext), output / ("airflow." + ext))
    return dict(**report, converged=True, warnings=list(result.warnings))
