"""Choose one additional office layout from isolated, verified room observations."""

from collections import Counter
from dataclasses import dataclass
from itertools import product
from math import fsum, prod

from bsa.design_inputs import identifier, keys
from bsa.optimization import optics
from bsa.optimization.policy import assess
from bsa.service_routes import fixtures

OPTION = "room_minimum"


def check(request, building, site):
    required = {"method", "boundary", "max_combinations", "source"}
    if isinstance(request, dict) and "ignore_shadows_from" in request:
        required.add("ignore_shadows_from")
    keys(request, required, "Room lighting selection")
    identifier(request["source"], "room selection basis")
    if request["method"] != "fewest_fixtures" or request["boundary"] != "independent_opaque_rooms":
        raise ValueError("Room lighting selection requires independent opaque rooms")
    limit = request["max_combinations"]
    if type(limit) is not int or not 1 <= limit <= 100000:
        raise ValueError("Choose a room combination budget from 1 to 100000")
    openings = {"WINDOW", "DOOR", "IfcWindow", "IfcDoor", "IfcOpeningElement", "IfcCurtainWall"}
    if building.get("windows") or any(item["kind"] in openings for item in site["obstacles"]):
        raise ValueError("Cannot combine isolated rooms with windows or openings")
    ignored = request.get("ignore_shadows_from", [])
    obstacles = [item["id"] for item in site["obstacles"]]
    if (not isinstance(ignored, list) or any(not isinstance(k, str) for k in ignored)
            or len(set(ignored)) != len(ignored) or sorted(ignored) != sorted(obstacles)):
        raise ValueError("List every excluded shadow by obstacle ID or use a separate optical study")
    if site["to_model"]["x_axis"] != [1, 0, 0] or site["to_model"]["y_axis"] != [0, 1, 0]:
        raise ValueError("Room lighting selection requires an aligned floor")


def require_scope(observed, site, config):
    """An explicit research boundary is still required after this IFC screen."""
    ids = [item["guid"] for item in observed["spaces"]]
    expected = [item["guid"] for item in config["binding"]["spaces"]]
    if (observed["schema"] != "bsa.ifc-optical-scope/1" or observed["source_sha256"] != site["model_sha256"]
            or observed["complete_saved_space_coverage"] is not True or not ids
            or len(set(ids)) != len(ids) or sorted(ids) != sorted(expected)):
        raise ValueError("Incomplete or different IFC spaces for lighting selection")
    if observed["whole_file_signals"]:
        first = observed["whole_file_signals"][0]
        raise ValueError(f"Room selection blocked by {first['entity']} #{first['step']}: {first['reason']}")


@dataclass(frozen=True)
class Room:
    layout: str
    scene: dict
    report: dict
    density: float
    compatible: frozenset

    @property
    def zone(self):
        return self.scene["name"]


def _basis(scene, report, metadata):
    checks = keys(report["checks"], ("average", "minimum", "uniformity", "numerical_stability"),
                  "Room illuminance checks")
    if any(type(v) is not bool for v in checks.values()):
        raise ValueError("Expected explicit room lighting results")
    keys(scene, ("name", "sources", "room", "luminaires", "sensors", "targets", "simulation"), "Room scene")
    keys(scene["room"], ("size_m", "source", "ceiling_reflectance", "wall_reflectance", "floor_reflectance"),
         "Opaque room")
    lamps = scene["luminaires"]
    expected = {v["id"]: metadata for v in lamps}
    if not expected or len(expected) != len(lamps) or expected != report["photometry"]:
        raise ValueError("Room selection requires identical IES photometry and input watts")
    for lamp in lamps:
        keys(lamp, ("id", "source", "ies", "yaw_deg", "maintenance_factor", "position_m"), "Fixture")
        if (lamp["ies"] != "fixture.ies" or lamp["yaw_deg"] != 0
                or lamp["maintenance_factor"] != lamps[0]["maintenance_factor"]
                or lamp["position_m"][2] != lamps[0]["position_m"][2]):
            raise ValueError("Different fixture orientation, height or maintenance")
    engine = {k: report[k] for k in ("engine_version", "executable_sha256", "support_cal_sha256", "rgb_to_lux")}
    return ({k: v for k, v in scene.items() if k != "luminaires"},
            lamps[0]["maintenance_factor"], lamps[0]["position_m"][2], engine)


def _room(domain, study, settings, layout, i, space):
    scene = study.scenes[layout][i]
    report = study.room_reports[layout][i]
    power = study.config["options"]["lighting"][layout]
    if not isinstance(power, dict):
        raise ValueError("Room selection requires lighting input by zone")
    zone = space["id"]
    if scene["name"] != zone or space["size_m"] != scene["room"]["size_m"]:
        raise ValueError("Cannot transfer a reading to a different room")
    x, y, _ = space["size_m"]
    density = study.metadata["input_watts"] * len(scene["luminaires"]) / (x * y)
    if density != power[zone]:
        raise ValueError("Room lighting input disagrees with fixture watts")
    lamps, errors = fixtures.design(domain.grid.site, study.config, [scene], settings)
    allowed = set()
    if not errors and all(report["checks"].values()):
        clear = {k for k, tree in domain.trees.items()
                 if not fixtures.conflicts(domain.grid, tree, lamps, settings["clearance_m"])}
        allowed = {k for k, entry in domain.layouts.items() if clear.issuperset(entry["trees"])}
    return Room(layout, scene, report, density, frozenset(allowed))


def _options(domain, study, settings, spaces):
    """The same room can repeat a grid across several whole-floor layouts."""
    engine = None
    for i, space in enumerate(spaces):
        basis, choices = None, []
        for layout in study.scenes:
            row = _room(domain, study, settings, layout, i, space)
            observed = _basis(row.scene, row.report, study.metadata)
            if ((basis is not None and basis != observed) or (engine is not None and engine != observed[-1])):
                raise ValueError("Different room context, sensors, orientation, shading or lighting method")
            basis, engine = observed, observed[-1]
            previous = next((v for v in choices if v.scene == row.scene), None)
            if previous:
                if any(row.report[k] != previous.report[k] for k in (
                        "sensors", "checks", "average_lux", "minimum_lux", "minimum_over_average")):
                    raise ValueError("Repeated room lighting grid has inconsistent observations")
                continue
            choices.append(row)
        yield choices


def _best(domain, study, settings, rules, options, area, counts):
    best = None
    for rows in product(*options):
        allowed = frozenset.intersection(*(r.compatible for r in rows))
        if not allowed:
            counts["room_or_supply"] += 1
            continue
        scenes = [r.scene for r in rows]
        watts = sum(len(s["luminaires"]) for s in scenes) * study.metadata["input_watts"]
        measures = optics.measurements(scenes, [r.report for r in rows], watts / area)
        if assess(rules, optics.UNITS, dict(measures, details={})):
            counts["optical_limits"] += 1
            continue
        # A shared boundary can also constrain two lights in different rooms.
        if fixtures.design(domain.grid.site, study.config, scenes, settings)[1]:
            counts["combined_clearance"] += 1
            continue
        counts["eligible"] += 1
        m = measures["metrics"]
        score = (m["luminaire_count"], -len(allowed), -m["minimum_lux"], -m["minimum_uniformity"],
                 -m["lowest_room_average_lux"], tuple(r.layout for r in rows))
        if best is None or score < best[0]:
            best = score, rows, allowed, m
    return best


def choose(domain, study, settings, policy):
    """The result is an annual candidate, subject to every later system check."""
    request = settings["room_selection"]
    building = study.config["project"]["building"]
    check(request, building, domain.grid.site)
    if OPTION in study.scenes:
        raise ValueError(f"Reserved room selection name {OPTION}")
    spaces = building["spaces"]
    area = fsum(r["size_m"][0] * r["size_m"][1] for r in spaces)
    options = list(_options(domain, study, settings, spaces))
    total = prod(map(len, options))
    if total > request["max_combinations"]:
        raise ValueError(f"{total} room combinations exceed the declared room selection budget")
    constraints = [rule for rule in policy["constraints"] if rule["metric"] in optics.UNITS]
    counts = Counter()
    best = _best(domain, study, settings, {"constraints": constraints}, options, area, counts)
    audit = dict(schema="bsa.room-lighting-selection/1", request=request, constraints=constraints,
                 distinct_grids={s["id"]: len(v) for s, v in zip(spaces, options, strict=True)},
                 tested=total, counts=dict(counts), added=None, selected=None, design_accepted=False)
    if best is None:
        return audit, ()
    _, rows, compatible, metrics = best
    original = next((k for k, scenes in study.scenes.items() if scenes == [r.scene for r in rows]), None)
    audit.update(selected=original or OPTION, added=None if original else OPTION,
                 compatible_supply=sorted(compatible), metrics=metrics)
    return audit, rows
