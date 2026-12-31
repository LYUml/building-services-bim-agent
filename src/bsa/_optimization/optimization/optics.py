"""Bind each lighting alternative to a Radiance scene and an electrical power density."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from math import fsum, isclose
from shutil import copyfile

from .. import lighting, work_area
from ..readback.codec import dump_json, load_json
from ..source_refs import file_hash
from .policy import identifier, keys, number, table

UNITS = dict(lighting_density_w_m2="W/m2", luminaire_count="count",
             lowest_room_average_lux="lx", minimum_lux="lx", minimum_uniformity="ratio")


def _grid(grid, size, z, prefix):
    if (not isinstance(grid, list) or len(grid) != 2
            or any(type(n) is not int or not 1 <= n <= 32 for n in grid)):
        raise ValueError("Expected integer grid counts from 1 to 32")
    nx, ny = grid
    if nx * ny > 128 and prefix == "L":
        raise ValueError("At most 128 luminaires per room in this adapter")
    return [dict(id=f"{prefix}{i}-{j}", source="design",
                 position_m=[(i + .5) * size[0] / nx, (j + .5) * size[1] / ny, z])
            for i in range(nx) for j in range(ny)]


def _scene(spec, room, grid):
    name, size = room["id"], room["size_m"]
    fixtures = _grid(grid, size, spec["mounting_m"], "L")
    for item in fixtures:
        item.update(yaw_deg=0, maintenance_factor=spec["maintenance_factor"], ies="fixture.ies")
    return dict(
        name=name, sources={"design": spec["source"]},
        room=dict(spec["surfaces"], size_m=size, source="design"),
        luminaires=fixtures,
        sensors=_grid(spec["sensors"][name], size, spec["sensor_m"], "S"),
        targets=dict(spec["targets"], source="design"),
        simulation=dict(spec["simulation"], source="design"),
    )


def _run(scene, root, ies, radiance):
    root.mkdir(parents=True, exist_ok=False)
    copyfile(ies, root / "fixture.ies")
    dump_json(root / "scene.json", scene)
    return lighting.run(root / "scene.json", root / "simulation", radiance)


def _verify(scene, root, ies, radiance):
    simulation = root / "simulation"
    saved = load_json(simulation / "lighting.json")
    if load_json(root / "scene.json") != scene or file_hash(ies) != file_hash(root / "fixture.ies"):
        raise ValueError("Changed lighting inputs")
    artifacts = {p.name: file_hash(p) for p in simulation.iterdir()
                 if p.is_file() and p.name != "lighting.json"}
    if artifacts != saved["artifacts"]:
        raise ValueError("Changed Radiance artifacts")
    with work_area.scratch() as job:
        fresh = _run(scene, job / "optics", ies, radiance)
    # Scene headers and command logs include the absolute job path. The sampled data do not.
    if set(saved) != set(fresh) or sorted(saved["inputs"].values()) != sorted(fresh["inputs"].values()):
        raise ValueError("Changed Radiance report or source digests")
    for key in fresh.keys() - {"inputs", "artifacts"}:
        if saved[key] != fresh[key]:
            raise ValueError(f"Changed Radiance {key}")
    for name in ("sensors.pts", "direct-rgb.txt", "initial-rgb.txt", "total-rgb.txt", "illuminance.csv"):
        if artifacts.get(name) != fresh["artifacts"][name]:
            raise ValueError(f"Radiance replay changed {name}")
    return fresh


class Optics:
    """Isolated rooms share a fixed layout across HVAC trials. Cache only within one invocation."""

    def __init__(self, spec, annual, ies, radiance):
        keys(spec, ("source", "power_basis", "surfaces", "sensor_m", "mounting_m", "sensors",
                    "maintenance_factor", "targets", "simulation", "layouts", "baseline"), "Optics")
        identifier(spec["source"], "lighting basis")
        by_room = spec["power_basis"] == "replace_template_zone_lpd_from_ies_input_watts"
        if not by_room and spec["power_basis"] != "replace_template_lpd_from_ies_input_watts":
            raise ValueError("Explicit replacement of template lighting density required")
        keys(spec["surfaces"], ("wall_reflectance", "floor_reflectance", "ceiling_reflectance"), "Surfaces")
        keys(spec["targets"], ("average_lux", "minimum_lux", "minimum_over_average"), "Illuminance")
        keys(spec["simulation"], ("ambient_bounces", "ambient_divisions", "verification_bounces",
                                  "verification_divisions", "relative_tolerance"), "Radiance settings")
        self.ies, self.radiance = ies, radiance
        self.config = deepcopy(annual)
        building = self.config["project"]["building"]
        rooms = building["spaces"]
        names = [r["id"] for r in rooms]
        keys(spec["sensors"], names, "Sensor grids")
        layouts = table(spec["layouts"], "lighting layouts")
        baseline = identifier(spec["baseline"], "baseline lighting")
        if baseline not in layouts:
            raise ValueError("Missing baseline lighting layout")
        self.metadata = lighting.ies_metadata(ies)
        watts = number(self.metadata["input_watts"], "fixture input W", positive=True)
        self.scenes, powers, self.mean_density = {}, {}, {}
        area = fsum(r["size_m"][0] * r["size_m"][1] for r in rooms)
        for key, layout in layouts.items():
            keys(layout, names, "Luminaire grids")
            scenes = [_scene(spec, room, layout[room["id"]]) for room in rooms]
            densities = []
            for scene in scenes:
                w, d, _ = scene["room"]["size_m"]
                densities.append(watts * len(scene["luminaires"]) / (w * d))
            if by_room:
                powers[key] = dict(zip(names, densities, strict=True))
                self.mean_density[key] = watts * sum(len(scene["luminaires"]) for scene in scenes) / area
            else:
                if not all(isclose(densities[0], value, rel_tol=1e-10) for value in densities):
                    raise ValueError("The annual adapter requires a common lighting W/m2 across rooms in this mode")
                self.mean_density[key] = powers[key] = densities[0]
            self.scenes[key] = scenes
        self.config["options"]["lighting"] = powers
        self.config["baseline"]["lighting"] = baseline
        building["baseline_lighting_w_m2"] = building["variant_lighting_w_m2"] = powers[baseline]
        building["source"] += " " + spec["source"]
        self.cache = {}
        self.room_reports = {}

    def check(self, key, study_root, verify):
        folder = study_root / "lighting" / f"L{list(self.scenes).index(key) + 1:03d}"
        cache_key = (folder, verify)
        if cache_key in self.cache:
            return self.cache[cache_key]
        def room(pair):
            i, scene = pair
            path = folder / f"R{i:03d}"
            return (_verify if verify else _run)(scene, path, self.ies, self.radiance)

        with ThreadPoolExecutor(max_workers=3) as pool:
            reports = list(pool.map(room, enumerate(self.scenes[key], 1)))
        self.room_reports[key] = reports
        result = self.summary(key, reports)
        if verify:
            if load_json(folder / "summary.json") != result:
                raise ValueError("Lighting summary differs from Radiance replay")
        else:
            dump_json(folder / "summary.json", result)
        self.cache[cache_key] = result
        return result

    def summary(self, key, reports):
        """Combine room observations without averaging away a local failure."""
        result = dict(measurements(self.scenes[key], reports, self.mean_density[key]), layout=key)
        density = self.config["options"]["lighting"][key]
        if isinstance(density, dict):
            result["zone_density_w_m2"] = density
        return result


def measurements(scenes, reports, mean_density):
    """Use the same room checks for original and composed fixture layouts."""
    failures = []
    for scene, report in zip(scenes, reports, strict=True):
        failures.extend(f"{scene['name']}: lighting {k}" for k, ok in report["checks"].items() if not ok)
    metrics = dict(
        lighting_density_w_m2=mean_density,
        luminaire_count=sum(len(s["luminaires"]) for s in scenes),
        lowest_room_average_lux=min(r["average_lux"] for r in reports),
        minimum_lux=min(r["minimum_lux"] for r in reports),
        minimum_uniformity=min(r["minimum_over_average"] for r in reports),
    )
    return dict(metrics=metrics, failures=failures)
