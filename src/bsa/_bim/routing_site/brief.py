"""Path-free, source-classified inputs to the service-space search."""

import json
from dataclasses import dataclass
from re import fullmatch

from bsa.readback.model import identifier, number


def canonical(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))


def fields(row, keys):
    if not isinstance(row, dict) or set(row) != set(keys.split()):
        raise ValueError("Expected routing fields: " + keys)
    return row


def kinds(values, label, *, empty=False):
    if not isinstance(values, list) or (not empty and not values):
        raise ValueError("Expected a list of room kinds for " + label)
    for value in values:
        identifier(value, label)
    if len(values) != len(set(values)):
        raise ValueError("Duplicate room kind in " + label)
    return set(values)


def sourced(row, keys):
    fields(row, keys + " classification source")
    if row["classification"] not in ("design_target", "assumption"):
        raise ValueError("Classify each routing decision as design_target or assumption")
    identifier(row["source"], "routing decision source")


@dataclass(frozen=True)
class Brief:
    model: dict
    service: dict
    layer: dict
    connections: dict

    @classmethod
    def read(cls, data):
        fields(data, "schema model service layer connections")
        if data["schema"] != "bsa.routing-brief/1":
            raise ValueError("Expected bsa.routing-brief/1")
        model, service, layer, connections = (data[k] for k in ("model", "service", "layer", "connections"))
        if (
            not isinstance(model, dict)
            or not isinstance(model.get("sha256"), str)
            or not fullmatch("[0-9a-f]{64}", model["sha256"])
        ):
            raise ValueError("Bind the building file by its SHA-256")
        options = {"by_kind_l_s_m2", "by_kind_l_s", "by_kind_kw"}
        selected = options.intersection(service) if isinstance(service, dict) else set()
        if len(selected) != 1:
            raise ValueError("Specify one room duty in L/s, L/s per m2 or electrical kW")
        basis = next(iter(selected))
        sourced(service, basis + " transit_kinds source_kinds")
        flows = service[basis]
        if not isinstance(flows, dict) or not flows:
            raise ValueError("Give supply duties by room kind")
        for key, value in flows.items():
            identifier(key, "room kind")
            number(value, positive=True)
        transit = kinds(service["transit_kinds"], "transit", empty=True)
        sources = kinds(service["source_kinds"], "sources")
        if transit & flows.keys() or not sources <= (transit | flows.keys()):
            raise ValueError("Use distinct served and transit kinds and locate feeds in these spaces")
        sourced(layer, "align crossing above_floor_m grid_step_m max_outer_diameter_m clearance_m")
        if layer["align"] not in ("source-major-axis", "model") or layer["crossing"] not in (
            "none",
            "above-internal-door",
            "open-boundary",
        ):
            raise ValueError("Unknown route axes or crossing rule")
        for key in ("above_floor_m", "grid_step_m", "max_outer_diameter_m"):
            number(layer[key], positive=True)
        if number(layer["clearance_m"]) < 0 or layer["grid_step_m"] < 0.01:
            raise ValueError("Need nonnegative clearance and grid step at least 0.01 m")
        sourced(connections, "source_count terminals_per_room source_box_m terminal_box_m")
        for key in ("source_count", "terminals_per_room"):
            n = connections[key]
            if type(n) != int or not 1 <= n <= 32:
                raise ValueError("Request 1 to 32 alternatives per connection")
        for key in ("source_box_m", "terminal_box_m"):
            size = connections[key]
            if (
                not isinstance(size, list)
                or len(size) != 3
                or any(number(v, positive=True) < layer["max_outer_diameter_m"] for v in size)
            ):
                raise ValueError("Use three connection box dimensions each accommodating the duct envelope")
        return cls(model, service, layer, connections)

    @property
    def duty_key(self):
        return "electrical_kw" if "by_kind_kw" in self.service else "flow_l_s"

    @property
    def duties(self):
        if self.duty_key == "electrical_kw":
            return self.service["by_kind_kw"]
        return self.service.get("by_kind_l_s") or self.service["by_kind_l_s_m2"]

    def flow(self, room):
        if self.duty_key != "flow_l_s":
            raise ValueError("Electrical loads cannot be read as volumetric flow")
        return self.duty(room)

    def duty(self, room):
        multiplier = room.p.area if "by_kind_l_s_m2" in self.service else 1.0
        return number(self.duties[room.kind] * multiplier, positive=True)

    @property
    def radius(self):
        return self.layer["max_outer_diameter_m"] / 2 + self.layer["clearance_m"]
