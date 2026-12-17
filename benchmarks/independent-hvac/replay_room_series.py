"""Re-run reviewed room IDFs with a reviewer-selected engine into a new folder.

Use the original EPW and the receipt digest saved outside the submission.
Only the single-line, self-contained objects emitted for this study are in scope.
No production simulation code or submitted executable is loaded.
"""

import argparse
from contextlib import contextmanager
import os
from tempfile import TemporaryDirectory
import json
from pathlib import Path
import shutil
import subprocess
import numpy as np

from check_shared_annual import profiles
from parity import require, read, sha

OBJECTS = set(
    """
Building BuildingSurface:Detailed Construction ElectricEquipment
EnergyManagementSystem:Actuator EnergyManagementSystem:OutputVariable
EnergyManagementSystem:Program EnergyManagementSystem:ProgramCallingManager
EnergyManagementSystem:Sensor FenestrationSurface:Detailed GlobalGeometryRules
Lights Material Material:NoMass OtherEquipment Output:Meter Output:SQLite
Output:Table:SummaryReports Output:Variable RunPeriod Schedule:Compact
Schedule:Constant ScheduleTypeLimits SimulationControl Site:Location
ThermostatSetpoint:DualSetpoint Timestep Version WindowMaterial:SimpleGlazingSystem
Zone ZoneControl:Thermostat ZoneHVAC:EquipmentConnections ZoneHVAC:EquipmentList
ZoneHVAC:IdealLoadsAirSystem ZoneInfiltration:DesignFlowRate
""".split()
)


def validate(text):
    require(
        text
        and all(
            line.partition(",")[0] in OBJECTS
            and line.count(";") == 1
            and line.endswith(";")
            and not any(c in line for c in "!#")
            for line in text.splitlines()
        ),
        "Unsupported annual input",
    )


@contextmanager
def engine_files(output, keep_raw):
    """A replay checks the original SQL. Only the independent log is permanent."""
    output.mkdir(parents=True)
    if keep_raw:
        yield output
        return
    with TemporaryDirectory(prefix="run-", dir=output) as tmp:
        folder = Path(tmp)
        try:
            yield folder
        finally:
            for name in ("eplusout.err", "eplusout.end"):
                diagnostic = folder / name
                if diagnostic.is_file() and not diagnostic.is_symlink():
                    diagnostic.replace(output / name)


def replay(folder, receipt, weather, engine, out, *, keep_raw=False):
    keep_raw = keep_raw or os.environ.get("BSA_KEEP_ENERGY_RAW") == "1"
    folder, weather, engine, out = (p.resolve() for p in (folder, weather, engine, out))
    require(
        not out.exists()
        and not out.is_relative_to(folder)
        and not engine.is_relative_to(folder)
        and not weather.is_relative_to(folder)
        and sha(folder / "routed-issue.json") == receipt,
        "Independent replay paths and receipt",
    )
    issue = read(folder / "routed-issue.json")
    require(
        sha(folder / "annual.json") == issue["annual"]["sha256"],
        "Annual ledger identity",
    )
    ledger = read(folder / "annual.json")
    climate = sha(weather)
    exe = sha(engine)
    require(climate == ledger["epw_sha256"], "Different weather file")
    out.mkdir(parents=True)
    records = {}
    runs = {str(i): r["cases"] for i, r in enumerate(ledger["trials"])}
    for i, r in enumerate(ledger.get("capacity_trials", [])):
        runs[f"capacity-{i}"] = r["cases"]
    runs.update(combined=ledger["combined"], issued=ledger["issued"])
    require(len(runs) * 2 == issue["annual"]["runs"], "Run count")
    for step, run in runs.items():
        for case in ("declared", "outdoors"):
            key = step + "/" + case
            model = folder / "annual" / key
            row = run[case]
            with engine_files(out / key, keep_raw) as dest:
                idf = dest / "input.idf"
                epw = dest / "station.epw"
                shutil.copyfile(model / "model.idf", idf)
                shutil.copyfile(weather, epw)
                validate(idf.read_text("ascii"))
                require(
                    sha(idf) == row["files"]["model.idf"]
                    and sha(epw) == climate
                    and row["files"]["climate.epw"] == climate
                    and row["engine"] == exe
                    and sha(model / "eplusout.sql") == row["files"]["eplusout.sql"],
                    "Run binding " + key,
                )
                with (out / key / "run.log").open("xb") as log:
                    subprocess.run(
                        [engine, "-w", epw.name, idf.name],
                        cwd=dest,
                        check=True,
                        timeout=1200,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                    )
                require(
                    "0 Warning; 0 Severe Errors" in (dest / "eplusout.err").read_text()
                    and sha(idf) == row["files"]["model.idf"]
                    and sha(epw) == climate,
                    "Engine run " + key,
                )
                prior, calendar = profiles(model / "eplusout.sql")
                fresh, times = profiles(dest / "eplusout.sql")
                require(
                    prior.keys() == fresh.keys()
                    and np.array_equal(calendar[1:], times[1:]),
                    "Annual output scope " + key,
                )
                for name, values in prior.items():
                    require(
                        np.array_equal(values, fresh[name]),
                        f"Annual trace changed {key} {name}",
                    )
                records[key] = dict(
                    columns=len(prior),
                    hours=times.shape[1],
                    idf_sha256=sha(idf),
                    sql_sha256=sha(dest / "eplusout.sql"),
                )
            print(key, len(prior), flush=True)
    require(
        sha(engine) == exe
        and sha(weather) == climate
        and sha(folder / "routed-issue.json") == receipt
        and sha(folder / "annual.json") == issue["annual"]["sha256"],
        "Inputs changed",
    )
    result = dict(
        receipt_sha256=receipt, engine_sha256=exe, epw_sha256=climate, runs=records
    )
    (out / "replay.json").write_text(
        json.dumps(result, indent=2, allow_nan=False), encoding="utf-8"
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("receipt")
    for name in ("weather", "engine", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--keep-raw",
        action="store_true",
        help="Retain the duplicate engine inputs and outputs",
    )
    replay(**vars(parser.parse_args()))
