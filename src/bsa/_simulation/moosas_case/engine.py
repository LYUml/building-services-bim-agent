"""Trusted entry point loaded with the embedded Python's isolated search path."""

import json
import sys
from pathlib import Path


def main():
    if sys.argv[1:] not in (["run"], ["daylight"], ["daylight-year"]):
        raise ValueError("Expected a MOOSAS study request")
    # Embedded CPython excludes the script folder. Add only the trusted module
    # directory beside this entry point, never the working or project directory.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from MoosasPy.simulation.weather import load_epw
    from native import geometry

    job = Path.cwd()
    output = job / "products"
    output.mkdir()
    data = json.loads((job / "request.json").read_text(encoding="utf8"))
    inputs, case, site = data["geometry"], data["scenario"], data["weather"]
    model = geometry.prepare(job, case, inputs, output, thermal=sys.argv[1] == "run")
    if sys.argv[1] == "daylight-year":
        from native import annual_light

        results = annual_light.run(model, data["daylight_year"], output)
    else:
        weather = load_epw(str(job / "climate.epw"), str(job / "weather"))
        results = _study(sys.argv[1], model, weather, site, case, inputs, output)
    with (job / "result.json").open("x", encoding="utf8") as f:
        json.dump(results, f, sort_keys=True, allow_nan=False)


def _study(action, model, weather, site, case, inputs, output):
    from native import airflow, daylight, idf, thermal

    if action == "daylight":
        return daylight.run(model, weather, site, case, inputs, output, retain=True)
    zone, energy = thermal.run(model, weather, inputs, output)
    return dict(
        thermal=energy,
        daylight=daylight.run(model, weather, site, case, inputs, output),
        airflow=airflow.run(model, case, inputs, output),
        idf=idf.export(model, case, inputs, site, output, zone),
    )


if __name__ == "__main__":
    main()
