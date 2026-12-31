"""Check linked IES layouts against local Radiance observations without running saved commands."""

from copy import deepcopy
from pathlib import PureWindowsPath
import re

from bsa import lighting
from bsa.design_inputs import identifier, keys
from bsa.optimization.optics import Optics
from bsa.optimization.receipts import _same
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash
from bsa.system_design import evidence
from bsa.system_design.lighting import Layouts
from bsa.system_design.room_selection import OPTION


def _specification(scenes, config):
    """Recover the common scene settings. Optics will regenerate every grid point."""
    def dimensions(items):
        if not isinstance(items, list) or not items or any(
                not isinstance(item["position_m"], list) or len(item["position_m"]) != 3 for item in items):
            raise ValueError("Expected a complete grid of three-dimensional lighting positions")
        return [len({item["position_m"][axis] for item in items}) for axis in (0, 1)]

    def properties(record, *exclude):
        return {k: v for k, v in record.items() if k not in exclude and k != "source"}

    first = next(iter(scenes.values()))
    scene = first[0]
    layouts = {k: {s["name"]: dimensions(s["luminaires"]) for s in group} for k, group in scenes.items()}
    lamp = scene["luminaires"][0]
    zonal = isinstance(config["options"]["lighting"][config["baseline"]["lighting"]], dict)
    return dict(source=scene["sources"]["design"], layouts=layouts, baseline=config["baseline"]["lighting"],
                power_basis="replace_template_zone_lpd_from_ies_input_watts" if zonal
                else "replace_template_lpd_from_ies_input_watts",
                sensors={s["name"]: dimensions(s["sensors"]) for s in first},
                sensor_m=scene["sensors"][0]["position_m"][2], mounting_m=lamp["position_m"][2],
                maintenance_factor=lamp["maintenance_factor"], surfaces=properties(scene["room"], "size_m"),
                targets=properties(scene["targets"]), simulation=properties(scene["simulation"]))


def _commands(scene, calls, ies):
    expected = []
    for i, fixture in enumerate(scene["luminaires"]):
        photometry, placement = lighting.fixture_arguments(i, fixture, ies)
        expected.extend([("ies2rad", photometry), ("xform", placement)])
    expected.append(("oconv", ["scene.rad"]))
    expected.extend(("rtrace", args) for _, args in lighting.trace_arguments(scene["simulation"]))
    expected.append(("rtrace", ["-version"]))
    for (name, args), record in zip(expected, calls, strict=True):
        executable, *actual = record["command"]
        # Compare logged names only. No archived path selects a program or input.
        if (PureWindowsPath(executable).name not in (name, name + ".exe") or actual != args
                or type(record["returncode"]) is not int or record["returncode"] != 0):
            raise ValueError("Inconsistent Radiance command for " + name)


def _room(folder, scene, metadata):
    _same(load_json(folder / "scene.json"), scene, "room, fixture or sensor grid")
    lighting.validate(scene, folder)
    simulation = folder / "simulation"
    report = load_json(simulation / "lighting.json")
    sources = report["inputs"]
    names = {PureWindowsPath(k).name: k for k in sources}
    if len(sources) != 2 or names.keys() != {"scene.json", "fixture.ies"}:
        raise ValueError("Expected one Radiance scene and one IES input")
    _same(sources, {k: file_hash(folder / name) for name, k in names.items()}, "lighting inputs")
    _same(lighting.ies_metadata(folder / "fixture.ies"), metadata, "fixture IES data")
    _same(report["photometry"], {item["id"]: metadata for item in scene["luminaires"]}, "photometry")
    files = {f.name: file_hash(f) for f in simulation.iterdir() if f.is_file() and f.name != "lighting.json"}
    _same(files, report["artifacts"], "Radiance artifacts")
    required = {"scene.rad", "scene.oct", "sensors.pts", "engine-calls.json", "illuminance.csv",
                "direct-rgb.txt", "initial-rgb.txt", "total-rgb.txt"}
    required.update(f"fixture_{i:04}.rad" for i in range(len(scene["luminaires"])))
    if not required <= files.keys():
        raise ValueError("Incomplete Radiance scene")
    _commands(scene, load_json(simulation / "engine-calls.json"), names["fixture.ies"])
    if (simulation / "sensors.pts").read_bytes() != lighting.sensor_points(scene):
        raise ValueError("Radiance rays differ from the declared sensor grid")
    samples = {name: (simulation / (name + "-rgb.txt")).read_bytes() for name in ("direct", "initial", "total")}
    measured = lighting.observations(scene, samples)
    if (simulation / "illuminance.csv").read_bytes() != lighting.sensor_table(measured["sensors"]):
        raise ValueError("Radiance point table differs from raw samples")
    expected = dict(measured, inputs_unchanged=True, design_accepted=False, rgb_to_lux=lighting.RGB_TO_LUX,
                    calculated_checks_pass=all(measured["checks"].values()))
    _same({k: report[k] for k in expected}, expected, "Radiance observations or thresholds")
    binaries = keys(report["executable_sha256"], ("ies2rad", "xform", "oconv", "rtrace"), "Radiance tools")
    support = report["support_cal_sha256"]
    if not isinstance(support, dict) or any(not isinstance(d, str) or not re.fullmatch("[0-9a-f]{64}", d)
                                            for d in (*binaries.values(), *support.values())):
        raise ValueError("Invalid Radiance tool or support file fingerprint")
    return report, (identifier(report["engine_version"], "Radiance version"), binaries, support)


class _SavedOptics(Optics):
    def __init__(self, root, config, names, digest):
        self.folders = {k: root / "lighting" / f"L{i:03d}" for i, k in enumerate(names, 1)}
        count = len(config["project"]["building"]["spaces"])
        scenes = {k: [load_json(folder / f"R{i:03d}/scene.json") for i in range(1, count + 1)]
                  for k, folder in self.folders.items()}
        spec = _specification(scenes, config)
        template = deepcopy(config)
        building = template["project"]["building"]
        building["source"] = building["source"].removesuffix(" " + spec["source"])
        ies = root / "lighting/L001/R001/fixture.ies"
        self.metadata = lighting.ies_metadata(ies)
        _same(self.metadata["sha256"], digest, "annual IES source")
        super().__init__(spec, template, ies, None)
        self.engine = None

    def check(self, key, study_root, verify):
        folder = self.folders[key]
        if not verify or folder.parent != study_root / "lighting":
            raise ValueError("Archived lighting observations require read-only verification")
        reports = []
        for i, scene in enumerate(self.scenes[key], 1):
            report, engine = _room(folder / f"R{i:03d}", scene, self.metadata)
            if self.engine is not None and self.engine != engine:
                raise ValueError("The lighting study mixes Radiance installations")
            self.engine = engine
            reports.append(report)
        self.room_reports[key] = reports
        result = self.summary(key, reports)
        _same(load_json(folder / "summary.json"), result, "illuminance, room power or fixture counts")
        return result


def recover(records, saved):
    names = saved["variables"]["lighting"]
    compose = "room_selection" in records.operation["lighting"]
    basis = [k for k in names if k != OPTION] if compose else names
    if not basis:
        raise ValueError("Missing original lighting layouts")
    optics = _SavedOptics(records.root, records.config, basis, saved["inputs"]["ies"])
    lights = Layouts(optics, records.operation)
    lights.prepare(records.domain, records.root, verify=True, policy=saved.get("policy"),
                   model=records.model if compose else None)
    _same(optics.config, records.config, "IES power density or lighting source")
    _same(list(optics.scenes), names, "room selection or original lighting options")
    return lights


def publish(folder, lights, winner, verify):
    """Expose verified room sources even when the air study lives in another folder."""
    audit, scope = lights.selection, lights.boundaries
    evidence.record(folder / "room-selection.json", audit, verify)
    evidence.record(folder / "ifc-boundary.json", scope, verify)
    return dict(tested=audit["tested"], eligible=audit["counts"].get("eligible", 0),
                candidate=audit["selected"], added=audit["added"], recommended_layout=winner,
                ignored_shadows=audit["request"].get("ignore_shadows_from", []),
                wall_records=scope["wall_count"], physical_opacity_verified=scope["physical_opacity_verified"],
                scope="independent_opaque_rooms", evidence="room-selection.json", boundary="ifc-boundary.json")
