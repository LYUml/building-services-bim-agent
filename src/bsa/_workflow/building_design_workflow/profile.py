"""Build inspectable design inputs from native IFC solids and an explicit research profile."""

import csv
from hashlib import sha256
from io import StringIO
from pathlib import Path

from bsa import annual_energy, lighting, thermal_binding, thermal_geometry, workspace
from bsa.mep_design import catalogue, office
from bsa.readback.codec import load_json
from bsa.services_model import discovery
from bsa.source_refs import file_hash
from bsa.system_design import evidence
from . import intake

EXAMPLES = workspace.ROOT / "examples"
DEMO = EXAMPLES / "optimization"
WEATHER = EXAMPLES / "annual-energy/USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw.gz"
PHOTOMETRY = EXAMPLES / "lighting/synthetic-1000cd.ies"
BASE = dict(annual="annual-config", air="office-annual-distribution",
            brief="office-services", optics="office-layouts")


def _measure(model):
    digest = file_hash(model)
    observed = discovery.identify(model)
    rows = observed["spaces"]
    if not 1 <= len(rows) <= 6:
        raise ValueError("Use a measured single office floor of one to six rooms for this profile")
    source = "Geometry measured from all saved IfcSpace solids in world metres."
    names = {key: f"Z{i:03d}" for i, key in enumerate(sorted(rows), 1)}
    binding = dict(source=source, north_axis_deg=observed["orientation"]["north_axis_deg"],
                   spaces=[dict(guid=rows[k]["guid"], id=name, source=source) for k, name in names.items()])
    rooms, audit = thermal_binding.extract(model, binding)
    thermal_geometry.boxes(dict(spaces=rooms))
    if audit["ifc_sha256"] != digest:
        raise ValueError("IFC changed during the input survey")
    return dict(sha256=digest, frame=observed["frame"], orientation=observed["orientation"],
                zones=names, identities=rows, spaces=rooms, measurements=audit)


def _climate(annual, weather):
    project = annual["project"]
    assumptions = "Measured office floor with example occupancy, envelope and PTAC assumptions. "
    if weather != WEATHER.resolve():
        raw = annual_energy.weather_bytes(weather)
        rows = list(csv.reader(StringIO(raw.decode("utf-8-sig"))))
        if len(rows) < 8 or len(rows[0]) != 10 or rows[0][0] != "LOCATION":
            raise ValueError("A standard hourly EPW with a station identifier is required")
        project["weather"] = dict(sha256=sha256(raw).hexdigest(), station_id=rows[0][5],
                                  source="Host-selected EPW. Confirm site suitability and weather period.")
        project["calendar_year"] = 2024 if len(rows) == 8 + 8784 else 2025
        project["source"] = assumptions + "Host-supplied weather on the stated test calendar."
    else:
        project["source"] = assumptions + "Bundled Chicago TMY3 example calendar, unrelated to the IFC site."
    annual_energy.validate(project)
    return annual_energy.read_weather(weather, project["weather"], project["calendar_year"])


def compile_inputs(model, name, *, epw=None, ies=None, first_sampling=False, first_shortlist=False):
    if name != office.PROFILE:
        raise ValueError("Unknown building profile. Select office or supply the full design basis")
    weather = intake.source(epw or WEATHER, "EPW")
    fixture = intake.source(ies or PHOTOMETRY, "IES")
    if ies is not None and fixture != PHOTOMETRY.resolve():
        raise ValueError("For custom IES files provide the optical assumptions with an explicit annual problem")
    sources = {k: DEMO / (v + ".json") for k, v in BASE.items()}
    templates = {k: load_json(p) for k, p in sources.items()}
    asset_hashes = {k: file_hash(p) for k, p in sources.items()}
    measured = _measure(model)
    watts = lighting.ies_metadata(fixture)["input_watts"]
    specs, estimates = office.configure(templates, measured, watts)
    if not (first_sampling or first_shortlist):
        office.coordinate_utilities(specs["brief"], len(measured["spaces"]))
    if not first_sampling:
        settings = specs["optics"]["simulation"]
        settings.update(ambient_bounces=4, verification_bounces=5, ambient_divisions=512,
                        verification_divisions=1024)
        specs["optics"]["source"] += (
            " Compare four and five ambient bounces at 512 and 1024 divisions. "
            "Keep the original relative tolerance at every sensor.")
    climate = _climate(specs["annual"], weather)
    catalogue.check(specs["brief"])
    catalogue.economics(specs["air"]["prices"], specs["brief"]["prices"])
    info = dict(schema="bsa.building-profile/1", profile=name, observed=measured,
                assumptions=estimates, templates=asset_hashes, weather=climate,
                bundled_epw=weather == WEATHER.resolve(), synthetic_ies_sha256=file_hash(fixture),
                design_accepted=False, scope=specs["brief"]["source"])
    if not first_sampling:
        info.update(schema="bsa.building-profile/2", optical_sampling=specs["optics"]["simulation"])
    if "coordination" in specs["brief"]:
        info.update(schema="bsa.building-profile/3", coordination=specs["brief"]["coordination"])
    return specs, info, weather, fixture


def prepare(model, name, root, verify, *, epw=None, ies=None):
    folder = root / "inputs"
    previous = load_json(folder / "profile.json") if verify else {}
    version = previous.get("schema")
    specs, info, weather, fixture = compile_inputs(
        model, name, epw=epw, ies=ies, first_sampling=version == "bsa.building-profile/1",
        first_shortlist=version == "bsa.building-profile/2")
    if not verify:
        folder.mkdir(parents=True, exist_ok=False)
    paths = {k: folder / (k + ".json") for k in specs}
    for k, v in specs.items():
        evidence.record(paths[k], v, verify)
    evidence.record(folder / "profile.json", info, verify)
    return paths, info, weather, fixture


def engines(energyplus, radiance_bin):
    # Only trusted installation paths or explicit host arguments select a process.
    installed = workspace.ROOT / "tools"
    packaged = installed / "energyplus-25.2/EnergyPlus-25.2.0-cf7368216c-Windows-x86_64/energyplus.exe"
    exe = Path(energyplus or packaged).resolve()
    light = Path(radiance_bin or installed / "radiance-6/bin").resolve()
    if not exe.is_file() or not light.is_dir():
        raise ValueError("Install EnergyPlus 25.2 and Radiance or supply their paths on the host")
    return exe, light


def preview(root, model, paths, info, receipt, verify):
    """Count real routes before committing to a weather simulation."""
    from bsa import routing_site, service_routes
    from bsa.optimization.receipts import _manifest, _same
    from . import coordination, sites

    air, brief = load_json(paths["air"]), load_json(paths["brief"])
    supply = routing_site.build(air["site"], model=model)
    layers = {"air": [supply]}
    for key in ("water", "power"):
        layers[key] = list(sites.compile_layers(brief[key], supply, model))
    counts = {}
    for key, planes in layers.items():
        settings = (air if key == "air" else brief[key])["routing"]
        counts[key] = []
        for i, site in enumerate(planes, 1):
            routes = service_routes.generate(site, settings)
            evidence.record(root / f"{key}-{i}-site.json", site, verify, compact=True)
            evidence.record(root / f"{key}-{i}-routes.json", routes, verify, compact=True)
            counts[key].append(dict(
                z_m=site["z_m"], nodes=len(site["nodes"]), edges=len(site["edges"]),
                feeds=len(site["sources"]), terminals=len(site["terminals"]),
                layouts=len(routes["layouts"]), failures=site["failures"],
                source_counts=sorted({len(row["trees"]) for row in routes["layouts"].values()}),
            ))
            if "coordination" in brief:
                counts[key][-1]["shortlist"] = coordination.route_counts(routes)
    refs = dict(model_sha256=info["observed"]["sha256"], profile_sha256=file_hash(root / "inputs/profile.json"))
    _same(file_hash(model), refs["model_sha256"], "IFC during route preparation")
    summary = dict(schema="bsa.prepared-building/1", profile=info["profile"], stop="inputs_prepared",
                   selected_id=None, design_accepted=False, room_count=len(supply["rooms"]),
                   routing=counts, basis="inputs/profile.json", bundled_epw=info["bundled_epw"],
                   scope="Input review only. No sizing, annual operation, coordination or ranking.")
    if "coordination" in brief:
        summary["limits"] = office.bounds(counts, air, brief, load_json(paths["annual"]),
                                           load_json(paths["optics"]))
    evidence.record(root / "summary.json", summary, verify)
    data = dict(inputs=refs, artifacts=_manifest(root))
    if verify:
        _same(data, receipt, "prepared design inputs")
    else:
        evidence.record(root / "manifest.json", data, False)
    return summary
