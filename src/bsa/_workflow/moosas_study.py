"""Run or independently replay a one-room scenario against one model adapter."""

from pathlib import Path

from . import moosas_runtime, work_area, workspace
from .exchange_files import record
from .exchange_session import directory
from .model_adapters import Host, read_model
from .model_adapters.catalogue import detect
from .moosas_case import inputs, job, products
from .readback import to_document
from .readback.codec import load_json
from .source_refs import file_hash

IDF_ONLY = "The IDF was exported and reopened. EnergyPlus execution requires separate evidence."
LIMITS = (
    "An isolated room with assumed exposure, openings and operating conditions. Services are omitted.",
    "Independent calculations. The steady pressure case and the overcast daylight grid do not modify the annual schedules.",
    "Native energy uses the selected EPW ground series. The separate ideal-loads IDF uses the stated monthly boundary.",
    IDF_ONLY,
    "Review all warnings and assumptions. No compliance, sizing or design acceptance.",
)


def _study(source, scenario, out, frame, epw, blender, verify, annual):
    if type(annual) is not bool:
        raise ValueError("Choose explicitly whether to run the optional EnergyPlus check")
    root = directory(out, verify)
    case = Path(scenario).resolve()
    if not workspace.allowed(case) or not case.is_file() or case.suffix.lower() != ".json":
        raise ValueError("Select a separate project study JSON")
    digest = file_hash(case)
    data = load_json(case)
    adapter = detect(source)
    path = Path(source).resolve()
    source_hash = file_hash(path) if path.is_file() else None
    obs = read_model(adapter, source, frame=frame, host=Host(blender))
    geometry = inputs.bind(obs, data, external=epw is not None)
    with work_area.scratch() as folder:
        request, results = job.execute(folder, obs.model, geometry, data, epw)
        if source_hash and file_hash(path) != source_hash:
            raise ValueError("Source changed during the job")
        if file_hash(case) != digest:
            raise ValueError("Study scenario changed during the job")
        if not verify:
            root.mkdir(parents=True, exist_ok=False)
        files = products.save(folder, root, verify, ordered_annual=bool(obs.model.glazing))
        for name, value in (
            ("observation.json", to_document(obs.model)),
            ("inputs.json", request),
            ("results.json", results),
        ):
            files[name] = record(root, name, value, verify)
        if annual:
            from . import moosas_annual

            extra = moosas_annual.execute(folder, root, request, files, verify)
    summary = dict(
        schema="bsa.moosas-results/1",
        adapter=adapter,
        frame=frame,
        room=geometry["room_uid"],
        runtime=moosas_runtime.identity(),
        scenario_sha256=digest,
        weather_sha256=request["weather_sha256"],
        source_sha256=source_hash,
        source_evidence=obs.evidence,
        design_accepted=False,
        limitations=(
            (
                "Net glazing measured from the saved model. Exposure, free area and operating conditions are assumed. Services are omitted.",
                *LIMITS[1:],
            )
            if obs.model.glazing
            else LIMITS
        ),
        metrics=dict(
            annual=results["thermal"]["annual"],
            hours=results["thermal"]["hours"],
            mean_lux=results["daylight"]["mean_lux"],
            points=results["daylight"]["point_count"],
            inflow_m3_h=results["airflow"]["inflow_m3_h"],
            mass_imbalance_kg_s=results["airflow"]["mass_imbalance_kg_s"],
            idf=results["idf"],
        ),
        warnings={k: v["warnings"] for k, v in results.items() if "warnings" in v},
    )
    if annual:
        summary["energyplus"] = extra
        summary["metrics"]["idf"] = dict(results["idf"], solver_executed=extra["completion_verified"])
        summary["warnings"]["energyplus"] = extra["warnings"]["messages"]
        summary["limitations"] = tuple(x for x in summary["limitations"] if x != IDF_ONLY) + (
            "The independently simulated ideal loads are thermal energy. Compare transferred schedules separately.",
        )
    record(root, "study.json", dict(**summary, files=files), verify)
    return dict(**summary, replayed=verify, artifacts=sorted([*files, "study.json"]))


def run(source, scenario, out, *, frame, epw=None, blender=None, annual=False):
    return _study(source, scenario, out, frame, epw, blender, False, annual)


def verify(source, scenario, run_dir, *, frame, epw=None, blender=None, annual=False):
    return _study(source, scenario, run_dir, frame, epw, blender, True, annual)
