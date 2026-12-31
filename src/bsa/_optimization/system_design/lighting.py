"""Join IES power, Radiance acceptance, priced fixture counts and coordination limits."""

from bsa.optimization import optics
from bsa.optimization.policy import identifier, keys, number
from bsa.readback.codec import load_json
from bsa.service_routes import fixtures
from . import evidence, takeoff


class Layouts:
    """Coordinate the same fixture boxes for native trials and recovered observations."""

    def __init__(self, study, operation):
        self.settings = s = operation["lighting"]
        keys(s, ("source", "size_m", "clearance_m", "rate"), "lighting reservations")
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

    def prepare(self, domain, root, verify):
        rate = self.settings["rate"]
        if rate not in domain.book.rates or domain.book.rates[rate]["unit"] != "item":
            raise ValueError("Declare a per-item luminaire price")
        self.domain = domain
        for name, scenes in self.study.scenes.items():
            self.results[name] = self.study.check(name, root, verify)
            self.layouts[name] = fixtures.design(domain.grid.site, self.config, scenes, self.settings)
        self.reservations = {
            k: dict(items=[dict(id=f["id"], centre_m=f["centre_m"]) for f in lamps], failures=errors)
            for k, (lamps, errors) in self.layouts.items()
        }
        evidence.record(root / "lighting" / "reservations.json", self.reservations, verify)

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
