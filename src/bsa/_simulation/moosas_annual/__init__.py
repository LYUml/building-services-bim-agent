"""Optional, measured comparison of the generated annual IDF with its source."""

from .. import ubuntu_completion
from ..readback.codec import dump_json
from ..source_refs import file_hash
from ..ubuntu_energyplus import host, release
from . import audit, replay


def _run(job, request):
    idf = job / "products/annual.idf"
    climate = job / "climate.epw"
    digest = file_hash(idf)
    if file_hash(climate) != request["weather_sha256"]:
        raise ValueError("Weather differs from the MOOSAS run")
    outcome = host.run(job)
    folder = job / "solver"
    report = ubuntu_completion.inspect(folder, outcome)
    dump_json(folder / "completion.json", report)
    if not report["completion_verified"]:
        raise ValueError("Annual model run failed or completion is unverified. Review native diagnostics.")
    if file_hash(climate) != request["weather_sha256"] or digest != file_hash(idf):
        raise ValueError("Annual inputs changed during simulation")
    result = audit.results(folder, request, job / "products/hourly.csv", folder / "hourly.csv")
    dump_json(folder / "results.json", result)
    return result


def execute(job, root, request, files, verify):
    folder = job / "solver"
    target = root / "energyplus"
    if not verify:
        target.mkdir()
    try:
        summary = _run(job, request)
    except Exception:
        if not verify and folder.is_dir():
            replay.ARTIFACTS.copy(folder, target, partial=True)
        raise
    if verify:
        summary = replay.verify(target, job, request, root / "hourly.csv", summary)
    else:
        replay.ARTIFACTS.copy(folder, target)
    for name in (*replay.ARTIFACTS.files, "evidence.json"):
        files["energyplus/" + name] = file_hash(target / name)
    return dict(
        build=release.BUILD,
        idf_sha256=files["annual.idf"],
        weather_sha256=request["weather_sha256"],
        completion_verified=True,
        **summary,
    )
