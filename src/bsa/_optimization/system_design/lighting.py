"""Join IES power, Radiance acceptance, priced fixture counts and coordination limits."""

from bsa.optimization import optics
from bsa.optimization.policy import identifier, keys, number
from bsa.readback.codec import load_json
from bsa.service_routes import fixtures
from bsa.source_refs import file_hash
from . import evidence, room_selection, takeoff


class Layouts:
    """Coordinate the same fixture boxes for native trials and recovered observations."""

    def __init__(self, study, operation):
        self.settings = s = operation["lighting"]
        fields = {"source", "size_m", "clearance_m", "rate"}
        if isinstance(s, dict) and "room_selection" in s:
            fields.add("room_selection")
        keys(s, fields, "lighting reservations")
        identifier(s["source"], "fixture size basis")
        identifier(s["rate"], "fixture price key")
        size = s["size_m"]
        if not isinstance(size, list) or len(size) != 3:
            raise ValueError("Expected three fixture dimensions")
        for value in size:
            number(value, "fixture allowance", positive=True)
        number(s["clearance_m"], "fixture separation", minimum=0)
        self.study = study
        self.config = self.study.config
        self.units = optics.UNITS
        self.results = {}
        self.findings = {}
        self.layouts = {}
        self.selection = self.boundaries = None

    def prepare(self, domain, root, verify, policy=None, model=None):
        rate = self.settings["rate"]
        if rate not in domain.book.rates or domain.book.rates[rate]["unit"] != "item":
            raise ValueError("Declare a per-item luminaire price")
        self.domain = domain
        if "room_selection" in self.settings:
            from bsa.model_adapters.ifc.optical_scope import observe

            room_selection.check(self.settings["room_selection"], self.config["project"]["building"],
                                 domain.grid.site)
            if policy is None or model is None:
                raise ValueError("Room lighting selection requires the original IFC and policy")
            boundaries = self.boundaries = observe(model)
            room_selection.require_scope(boundaries, domain.grid.site, self.config)
            if not verify:
                (root / "lighting").mkdir(parents=True, exist_ok=False)
            evidence.record(root / "lighting" / "ifc-boundary.json", boundaries, verify)
        for name, scenes in self.study.scenes.items():
            self.results[name] = self.study.check(name, root, verify)
            self.layouts[name] = fixtures.design(domain.grid.site, self.config, scenes, self.settings)
        if "room_selection" in self.settings:
            self._select(root, policy, verify)
        self.reservations = {
            k: dict(items=[dict(id=f["id"], centre_m=f["centre_m"]) for f in lamps], failures=errors)
            for k, (lamps, errors) in self.layouts.items()
        }
        evidence.record(root / "lighting" / "reservations.json", self.reservations, verify)

    def _select(self, root, policy, verify):
        audit, rooms = room_selection.choose(self.domain, self.study, self.settings, policy)
        audit["rooms"] = {}
        for i, row in enumerate(rooms, 1):
            slot = list(self.study.scenes).index(row.layout) + 1
            folder = f"lighting/L{slot:03d}/R{i:03d}"
            paths = ("scene.json", "fixture.ies", "simulation/lighting.json", "simulation/illuminance.csv")
            audit["rooms"][row.zone] = dict(
                layout=row.layout, folder=folder, files={k: file_hash(root / folder / k) for k in paths},
                lighting_w_m2=row.density, fixture_count=len(row.scene["luminaires"]),
                fixture_input_w=self.study.metadata["input_watts"],
                observed={k: row.report[k] for k in ("average_lux", "minimum_lux", "minimum_over_average",
                                                     "checks", "engine_version", "rgb_to_lux")},
            )
        if audit["added"]:
            name = audit["added"]
            scenes = self.study.scenes[name] = [r.scene for r in rooms]
            self.config["options"]["lighting"][name] = {r.zone: r.density for r in rooms}
            self.study.mean_density[name] = audit["metrics"]["lighting_density_w_m2"]
            self.results[name] = self.study.summary(name, [r.report for r in rooms])
            self.layouts[name] = fixtures.design(self.domain.grid.site, self.config, scenes, self.settings)
        evidence.record(root / "lighting" / "room-selection.json", audit, verify)
        self.selection = audit

    def observe(self, choices, result):
        name = choices["lighting"]
        study = self.results[name]
        result["metrics"].update(study["metrics"])
        result["failures"].extend(study["failures"])
        lamps, errors = self.layouts[name]
        result["failures"].extend(errors)
        for uid in self.domain.layouts[choices["layout"]]["trees"]:
            if (name, uid) not in self.findings:
                self.findings[name, uid] = fixtures.conflicts(
                    self.domain.grid, self.domain.trees[uid], lamps, self.settings["clearance_m"]
                )
            result["failures"].extend(self.findings[name, uid])

    def apply(self, choices, result):
        self.observe(choices, result)
        name = choices["lighting"]
        result["bill"].append(takeoff.line("lighting-" + name, self.settings["rate"], len(self.layouts[name][0])))


class Lighting(Layouts):
    def __init__(self, files, config, radiance_bin, operation):
        super().__init__(optics.Optics(load_json(files["optics"]), config, files["ies"], radiance_bin), operation)
