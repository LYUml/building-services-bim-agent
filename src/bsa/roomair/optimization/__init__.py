"""Evaluate catalogue and thermostat choices on eligible surveyed dwelling rooms."""

from copy import deepcopy
from pathlib import Path

from bsa import work_area, workspace
from bsa.candidate_evidence import fresh, require_same
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

from .. import annual, energy
from . import choices, metrics, planning, replay, zones


class RoomAir:
    def __init__(self, config, model, epw, engine):
        self._config = deepcopy(config)
        choices.validate(self._config)
        self._model = Path(model).resolve()
        self._epw = Path(epw).resolve()
        self._engine = Path(engine).resolve()
        if not all(workspace.allowed(f) and f.is_file() for f in (self._model, self._epw)):
            raise ValueError("Select the project survey and EPW")
        self._inputs = self._hashes()
        brief = self._config["brief"]
        energy.weather(self._epw, brief)
        rooms, _ = planning.measure(load_json(self._model), brief)
        zones.validate(self._config, rooms)
        self._identities = {r["key"]: r["id"] for r in rooms}

    @property
    def units(self):
        units = metrics.UNITS.copy()
        if "outdoor_air" in self._config:
            units["ventilation_fan_kwh"] = "kWh"
        return units

    @property
    def variables(self):
        return {n: list(opts) for n, opts in zones.available(self._config).items()}

    @property
    def baseline(self):
        return zones.expand(self._config, self._config["baseline"])

    def _hashes(self):
        files = dict(
            model=self._model,
            epw=self._epw,
            engine=self._engine,
            expand=self._engine.with_name("ExpandObjects.exe"),
            idd=self._engine.with_name("Energy+.idd"),
        )
        if not all(p.is_file() for p in files.values()):
            raise ValueError("Expected a complete EnergyPlus host, survey and EPW")
        return {k: file_hash(p) for k, p in files.items()}

    def _request(self, candidate):
        brief, rank = choices.resolve(self._config, candidate)
        require_same(self._inputs, self._hashes(), "room-air inputs")
        source = dict(
            schema="bsa.roomair-inputs/1",
            configuration=self._config,
            choices=candidate,
            inputs=self._inputs,
            heat_c=brief["loads"]["heat_c"],
            cool_c=brief["loads"]["cool_c"],
            verify_setpoints=True,
            equipment_rank=rank,
        )
        if "_intake" in brief:
            source["zone_ids"] = self._identities
            source["outdoor_air"] = brief["_intake"]
        for name, parameter in zones.SETPOINTS.items():
            if name + "_groups" in self._config:
                source["zone_ids"] = self._identities
                overrides = brief.get("_room_" + parameter, {})
                source[name + "_c_by_zone"] = {
                    k: overrides.get(k, brief["loads"][parameter]) for k in self._identities
                }
        return source, brief

    def _run(self, job, source, brief):
        dump_json(job / "source.json", source)
        rooms, plan = planning.plan(load_json(self._model), brief, source["equipment_rank"])
        dump_json(job / "plan.json", plan)
        report = annual.annual(job, rooms, plan["rooms"], brief, self._epw, self._engine, screen=True)
        result, records = metrics.score(rooms, plan, report, self._config["warning_policy"])
        metrics.write_csv(job / "zones.csv", records)
        dump_json(job / "result.json", result)
        require_same(self._inputs, self._hashes(), "room-air inputs")
        return result, rooms, plan

    def evaluate(self, candidate, out):
        source, brief = self._request(deepcopy(candidate))
        root = fresh(out)
        with work_area.scratch() as job:
            try:
                result, _, _ = self._run(job, source, brief)
            except Exception:
                replay.ARTIFACTS.copy(job, root, partial=True)
                raise
            replay.ARTIFACTS.copy(job, root)
        return result

    def verify(self, candidate, run_dir):
        source, brief = self._request(deepcopy(candidate))
        root = Path(run_dir).resolve()
        before = replay.ARTIFACTS.verify(root)
        require_same(source, load_json(root / "source.json"), "room-air inputs")
        with work_area.scratch() as job:
            result, rooms, plan = self._run(job, source, brief)
            replay.check(root, job, rooms, plan, brief)
            if replay.ARTIFACTS.verify(root) != before:
                raise ValueError("Room-air evidence changed during replay")
        return result


def build(config: dict, *, model: Path, epw: Path, energyplus: Path):
    """Use host paths only. The survey and weather remain read-only."""
    return RoomAir(config, model, epw, energyplus)
