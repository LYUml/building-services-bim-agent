"""Annual multizone PTAC, lighting and thermostat evaluator for finite optimizers."""

from copy import deepcopy
from pathlib import Path

from .. import annual_energy, annual_series, work_area, workspace
from ..candidate_evidence import fresh, require_same
from ..readback.codec import dump_json, load_json
from ..source_refs import file_hash
from . import evidence, metrics, native, options, replay


class AnnualEvaluator:
    def __init__(self, config, epw, energyplus, model):
        self._config = deepcopy(config)
        self._epw = Path(epw).resolve()
        self._engine = Path(energyplus).resolve()
        self._model = Path(model).resolve() if model is not None else None
        if not workspace.allowed(self._epw) or not self._epw.is_file() or not self._engine.is_file():
            raise ValueError("Select project weather and a host EnergyPlus installation")
        project, self._binding = options.prepare(self._config, self._model)
        self._weather = annual_energy.read_weather(self._epw, project["weather"], project["calendar_year"])
        self._engine_digest = file_hash(self._engine)

    @property
    def variables(self):
        return {k: list(v) for k, v in self._config["options"].items()}

    @property
    def baseline(self):
        return self._config["baseline"].copy()

    @property
    def units(self):
        return metrics.UNITS.copy()

    def _inputs(self, candidate):
        project, binding = options.prepare(self._config, self._model)
        self._unchanged(binding)
        project = options.project_for(project, self._config["options"], candidate)
        return dict(
            schema="bsa.annual-inputs/1",
            configuration=self._config,
            choices=candidate,
            project=project,
            geometry_source=binding,
            weather=self._weather,
            energyplus_sha256=self._engine_digest,
        )

    def _unchanged(self, binding=None):
        if self._model is not None and binding is None:
            # Bundled rooms and Revit receipts also depend on companion files.
            if self._model.is_dir() or self._binding.get("adapter") == "moosas":
                _, binding = options.prepare(self._config, self._model)
            elif file_hash(self._model) == self._binding["source_sha256"]:
                binding = self._binding
        if (
            file_hash(self._engine) != self._engine_digest
            or file_hash(self._epw) != self._weather["asset_sha256"]
            or binding != self._binding
        ):
            raise ValueError("Annual evaluator inputs changed after initialization")

    def _simulate(self, folder, source):
        dump_json(folder / "source.json", source)
        project = source["project"]
        geometry, proof = native.run(folder, project, self._epw, self._weather, self._engine)
        dump_json(folder / "geometry.json", geometry)
        snapshot = annual_series.read(folder / "eplusout.sql")
        result, report = metrics.calculate(
            snapshot,
            project,
            geometry,
            self._config["occupied_band_c"],
            profile=folder / "hourly.csv",
        )
        dump_json(folder / "annual.json", report)
        dump_json(folder / "result.json", result)
        self._unchanged()
        return result, proof, snapshot

    def evaluate(self, candidate, out):
        source = self._inputs(deepcopy(candidate))
        root = fresh(out)
        with work_area.scratch() as job:
            try:
                result, _, _ = self._simulate(job, source)
            except Exception:
                evidence.ARTIFACTS.copy(job, root, partial=True)
                raise
            evidence.ARTIFACTS.copy(job, root)
        return result

    def verify(self, candidate, run_dir):
        source = self._inputs(deepcopy(candidate))
        root = Path(run_dir).resolve()
        digest = evidence.verify_index(root, source)
        with work_area.scratch() as job:
            repeated, proof, snapshot = self._simulate(job, source)
            replay.compare_inputs(root, job)
            evidence.native_checks(root, proof)
            saved = annual_series.read(root / "eplusout.sql")
            if saved != snapshot:
                raise ValueError("Saved native series differ from the independent annual rerun")
            original, audit = metrics.calculate(
                saved,
                source["project"],
                load_json(job / "geometry.json"),
                self._config["occupied_band_c"],
                profile=job / "saved.csv",
            )
            require_same(original, load_json(root / "result.json"), "result")
            require_same(audit, load_json(root / "annual.json"), "annual checks")
            if file_hash(root / "hourly.csv") != file_hash(job / "saved.csv"):
                raise ValueError("Hourly table differs from the original SQL")
            evidence.compare(original, repeated)
            if evidence.verify_index(root, source) != digest:
                raise ValueError("Annual evidence changed during verification")
        return repeated


def build(config: dict, *, epw: Path, energyplus: Path, model: Path | None = None):
    """Create a project-bound evaluator. No paths or commands come from configuration."""
    return AnnualEvaluator(config, epw, energyplus, model)
