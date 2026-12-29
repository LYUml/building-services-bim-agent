"""Run the annual model with the supply pressure obtained from that same candidate IFC."""

from copy import deepcopy
from math import fsum, isclose

from .. import annual_evaluator
from .air import Air
from .policy import identifier, keys, number


def _zones(air, config, mapping):
    building = config["project"]["building"]
    ventilation = building["operation"]["ventilation"]
    if ventilation["type"] != "Intake" or ventilation["flow_m3_s_per_m2"] <= 0:
        raise ValueError("Use a mechanical intake separate from the PTAC with positive outdoor flow")
    rooms = {room["id"]: room for room in building["spaces"]}
    if {s.number for s in air.model.spaces} != rooms.keys() or len(air.model.spaces) != len(rooms):
        raise ValueError("Space numbers must exactly cover the annual zone IDs")
    terminals = {e.mark: e for e in air.model.elements if e.role == "terminal"}
    keys(mapping, terminals, "Terminal to thermal space assignment")
    targets = air.config["brief"]["branches"][0]["terminal_duties_l_s"]
    assigned = {key: [] for key in rooms}
    for mark, zone in mapping.items():
        if identifier(zone, "zone ID") not in rooms:
            raise ValueError("Unknown terminal zone")
        point = terminals[mark].ports[0].origin_m
        room = rooms[zone]
        if any(not a < p < a + length for a, p, length in
               zip(room["origin_m"], point, room["size_m"], strict=True)):
            raise ValueError(f"Terminal port must lie inside its declared room: {mark}")
        assigned[zone].append(targets[mark])
    for name, room in rooms.items():
        w, d, _ = room["size_m"]
        expected = 1000 * w * d * ventilation["flow_m3_s_per_m2"]
        if not isclose(expected, fsum(assigned[name]), rel_tol=1e-9, abs_tol=1e-8):
            raise ValueError(f"Outdoor air duty differs from scheduled design flow in {name}")
    number(building["north_axis_deg"], "explicit north axis")
    return list(rooms)


def _binding(path, rooms, north, source):
    import ifcopenshell

    model = ifcopenshell.open(str(path))
    spaces = model.by_type("IfcSpace")
    guids = {s.Name: s.GlobalId for s in spaces}
    if len(guids) != len(spaces) or guids.keys() != set(rooms):
        raise ValueError("IFC space identifiers differ from thermal zones")
    return dict(source=source, north_axis_deg=north,
                spaces=[dict(id=name, guid=guids[name], source=source) for name in rooms])


class Coupled:
    def __init__(self, spec, source, config, *, optics=None, **host):
        self.optics = optics
        if optics:
            config = optics.config
        self.config = config
        self.host = host
        self.air = Air(spec["air"], source, coupled=True)
        thermal = annual_evaluator.build(config, **host)
        self.zones = _zones(self.air, config, spec["terminal_zones"])
        self.basis = identifier(spec["coupling_source"], "joint design basis")
        if self.air.variables.keys() & thermal.variables.keys() or self.air.units.keys() & thermal.units.keys():
            raise ValueError("Duplicate variables or metrics in joint design")
        self.variables = self.air.variables | thermal.variables
        self.baseline = self.air.baseline | thermal.baseline
        self.units = self.air.units | thermal.units
        if optics:
            from .optics import UNITS

            self.units.update(UNITS)

    def thermal_config(self, path, rise):
        """Bind the same measured geometry and pressure for direct and factored runs."""
        config = deepcopy(self.config)
        building = config["project"]["building"]
        ventilation = building["operation"]["ventilation"]
        ventilation.update(fan_pressure_rise_pa=rise,
                           fan_total_efficiency=self.air.config["fan"]["efficiency"],
                           source=ventilation["source"] + " " + self.basis)
        config["binding"] = _binding(path, self.zones, building["north_axis_deg"], self.basis)
        return config

    def _trial(self, candidate, folder, verify):
        keys(candidate, self.variables, "Joint candidate")
        x = {k: candidate[k] for k in self.air.variables}
        y = {k: candidate[k] for k in candidate.keys() - x.keys()}
        air = (self.air.verify if verify else self.air.evaluate)(x, folder)
        path = folder / "model.ifc"
        config = self.thermal_config(path, air["metrics"]["fan_pressure_pa"])
        annual = annual_evaluator.build(config, **self.host, model=path)
        light = (self.optics.check(y["lighting"], folder.parent, verify)
                 if self.optics else dict(metrics={}, failures=[]))
        result = (annual.verify if verify else annual.evaluate)(y, folder / "annual")
        return dict(
            metrics=air["metrics"] | result["metrics"] | light["metrics"],
            failures=air["failures"] + result["failures"] + light["failures"],
            details=dict(air=air["details"], annual=result["details"], lighting=light),
        )

    def evaluate(self, candidate, out):
        return self._trial(candidate, out, False)

    def verify(self, candidate, run_dir):
        return self._trial(candidate, run_dir, True)
