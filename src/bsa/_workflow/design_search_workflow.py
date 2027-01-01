"""Dispatch host design studies without a reverse dependency from the optimizer."""

from pathlib import Path

from bsa.model_adapters.supply import SupplyExchange
from bsa.optimization import study
from bsa.optimization.policy import keys
from bsa.readback.codec import load_json


class CoupledServices(SupplyExchange):
    """Stateless worker interface. Only annual jobs load the thermal evaluator."""

    @staticmethod
    def build(config, **host):
        from bsa.annual_evaluator import build

        return build(config, **host)

    @staticmethod
    def prepare(config, path):
        from bsa.annual_evaluator.options import prepare

        return prepare(config, path)

    @staticmethod
    def project_for(project, options, controls):
        from bsa.annual_evaluator.options import project_for

        return project_for(project, options, controls)


def _evaluator(spec, files, radiance_bin=None):
    kind = spec.get("evaluator") if isinstance(spec, dict) else None
    if kind not in ("air", "annual", "coupled", "roomair") or spec.get("schema") != "bsa.optimization/1":
        raise ValueError("Expected bsa.optimization/1 and a supported evaluator")
    fields = {"schema", "evaluator", "policy"}
    paths = {"problem"}
    if kind in ("air", "coupled"):
        fields.add("air")
        paths.add("model")
    if kind == "roomair":
        paths.add("model")
    if kind == "coupled":
        fields.update(("terminal_zones", "coupling_source"))
        if "optics" in files:
            paths.update(("optics", "ies"))
            if not radiance_bin:
                raise ValueError("Host Radiance bin directory required for optical checks")
    if radiance_bin and "optics" not in files:
        raise ValueError("Optical study inputs required with Radiance")
    if kind != "air":
        paths.update(("annual", "epw", "energyplus"))
        if "model" in files:
            paths.add("model")
    keys(spec, fields, "Optimization problem")
    keys(files, paths, "Host inputs")
    if kind == "air":
        from bsa.optimization.air import Air

        return Air(spec["air"], files["model"], services=SupplyExchange())
    host = dict(epw=files["epw"], energyplus=files["energyplus"])
    config = load_json(files["annual"])
    if kind == "roomair":
        from bsa.roomair.optimization import build

        return build(config, model=files["model"], **host)
    if kind == "annual":
        from bsa.annual_evaluator import build

        return build(config, model=files.get("model"), **host)
    from bsa.optimization.coupled import Coupled

    optics = None
    if "optics" in files:
        from bsa.optimization.optics import Optics

        optics = Optics(load_json(files["optics"]), config, files["ies"], Path(radiance_bin).resolve())
    return Coupled(spec, files["model"], config, services=CoupledServices(), optics=optics, **host)


def _dispatch(problem, folder, *, verify, workers=1, radiance_bin=None, **inputs):
    args = study.prepare(problem, folder, **inputs)
    spec = args[0]
    if isinstance(spec, dict) and spec.get("evaluator") == "distribution":
        from bsa.system_design.workflow import execute

        return execute(*args, workers=workers, verify=verify, radiance_bin=radiance_bin)
    from bsa.optimization import report

    _, files, sources, root = args
    evaluator = _evaluator(spec, files, radiance_bin)
    return study.execute(spec, files, sources, root, evaluator=evaluator, report_format=report,
                         workers=workers, verify=verify)


def run(problem, out, **inputs):
    return _dispatch(problem, out, verify=False, **inputs)


def verify(problem, run_dir, **inputs):
    return _dispatch(problem, run_dir, verify=True, **inputs)
