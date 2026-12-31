"""Independent lighting candidates from two small measured Radiance trials."""

from copy import deepcopy
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from bsa import lighting, routing_site, service_routes, work_area, workspace
from bsa.building_design_workflow import lighting_records, report
from bsa.lifecycle import PriceBook
from bsa.optimization.optics import Optics
from bsa.readback.codec import load_json
from bsa.service_routes.grid import Grid
from bsa.source_refs import file_hash
from bsa.system_design import thermal_input
from bsa.system_design.lighting import Layouts

EXAMPLES = workspace.ROOT / "examples"
DEMO = EXAMPLES / "optimization"
MODEL = EXAMPLES / "routing-site/office.ifc"
IES = EXAMPLES / "lighting/synthetic-1000cd.ies"


@pytest.fixture(scope="module")
def sample():
    if not (host := os.environ.get("BSA_TEST_RADIANCE_BIN")):
        pytest.skip("Radiance required to build the room observation fixture")
    pytest.importorskip("ifcopenshell")
    pytest.importorskip("manifold3d")
    problem = load_json(DEMO / "office-annual-distribution.json")
    operation = problem["distribution"]["operation"]
    site = routing_site.build(problem["site"], model=MODEL)
    routes = service_routes.generate(site, problem["routing"])
    domain = SimpleNamespace(grid=Grid(site), book=PriceBook(problem["prices"]),
                             trees=routes["trees"], layouts=routes["layouts"])
    operation["lighting"]["room_selection"] = dict(
        method="fewest_fixtures", boundary="independent_opaque_rooms", max_combinations=4,
        ignore_shadows_from=[v["id"] for v in site["obstacles"]],
        source="Ideal isolated black rooms. Obstacles reserved in plan only. Test targets.")
    spec = load_json(DEMO / "office-layouts.json")
    spec.update(baseline="left", mounting_m=2.15, power_basis="replace_template_zone_lpd_from_ies_input_watts",
                layouts=dict(left=dict(Office=[2, 2], East=[3, 2], Annex=[2, 2]),
                             right=dict(Office=[3, 2], East=[2, 2], Annex=[2, 2])),
                targets=dict(average_lux=10, minimum_lux=5, minimum_over_average=.1),
                sensors={k: [2, 2] for k in spec["sensors"]}, surfaces={k: 0 for k in spec["surfaces"]})
    spec["simulation"].update(ambient_bounces=1, verification_bounces=2,
                              ambient_divisions=64, verification_divisions=128)
    template = load_json(DEMO / "annual-config.json")
    template["project"]["building"]["windows"] = []
    study = Optics(spec, template, IES, Path(host))
    thermal_input.office(study.config, site, operation)
    policy = dict(constraints=[dict(metric="lowest_room_average_lux", op=">=", value=10, unit="lx")])
    with work_area.scratch() as root:
        native = Layouts(study, operation)
        native.prepare(domain, root, False, policy, MODEL)
        records = SimpleNamespace(config=study.config, domain=domain, operation=operation, root=root, model=MODEL)
        saved = dict(variables={"lighting": list(study.scenes)}, inputs={"ies": file_hash(IES)}, policy=policy)
        yield records, saved, native, template, spec, Path(host)


def test_only_original_scenes_run_and_joint_layout_is_rebuilt(sample, monkeypatch):
    records, saved, native, template, spec, host = sample
    assert saved["variables"]["lighting"] == ["left", "right", "room_minimum"]
    assert not (records.root / "lighting/L003").exists()
    mix = native.selection
    assert mix["added"] == "room_minimum" and mix["tested"] == 4
    assert mix["counts"] == dict(eligible=4)
    assert mix["metrics"]["luminaire_count"] == 12
    assert [row["folder"] for row in mix["rooms"].values()] == [
        "lighting/L001/R001", "lighting/L002/R002", "lighting/L001/R003"]
    assert native.config["options"]["lighting"]["room_minimum"] == dict(Office=160 / 48, East=160 / 30, Annex=160 / 24)
    # A separately generated 12-light catalogue must reproduce the composed floor.
    fresh = dict(spec, baseline="room_minimum",
                 layouts={"room_minimum": {k: [2, 2] for k in spec["sensors"]}})
    trial = Optics(fresh, template, IES, host)
    with work_area.scratch() as separate:
        assert trial.check("room_minimum", separate, False) == native.results["room_minimum"]
        for i, choice in enumerate(mix["rooms"].values(), 1):
            old = records.root / choice["folder"] / "simulation"
            new = separate / "lighting/L001" / f"R{i:03d}" / "simulation"
            for name in ("sensors.pts", "direct-rgb.txt", "initial-rgb.txt", "total-rgb.txt", "illuminance.csv"):
                assert (old / name).read_bytes() == (new / name).read_bytes()

    monkeypatch.setattr(lighting, "run", lambda *_: pytest.fail("linked studies must only inspect"))
    recovered = lighting_records.recover(records, saved)
    assert recovered.selection == native.selection
    assert recovered.reservations == native.reservations and recovered.results == native.results
    with work_area.scratch() as output:
        info = lighting_records.publish(output, recovered, "left", False)
        assert info["recommended_layout"] == "left" and info["candidate"] == "room_minimum"
        assert lighting_records.publish(output, recovered, "left", True) == info
        original = records.root / "lighting/room-selection.json"
        assert (output / "room-selection.json").read_bytes() == original.read_bytes()
        page = report.html(dict(summary=dict(room_selection=info))).decode()
        assert "uses lighting layout left" in page and "independent_opaque_rooms" in page
        assert "ifc-boundary.json" in page and "room-selection.json" in page


@pytest.mark.parametrize("name", ["room-selection.json", "ifc-boundary.json"])
def test_proof_must_be_byte_exact(sample, name):
    records, saved, *_ = sample
    path = records.root / "lighting" / name
    raw = path.read_bytes()
    try:
        path.write_bytes(raw + b" ")
        with pytest.raises(ValueError, match=name):
            lighting_records.recover(records, saved)
    finally:
        path.write_bytes(raw)


def test_changed_derived_power_or_deleted_option_is_rejected(sample):
    records, saved, *_ = sample
    changed = deepcopy(records.config)
    changed["options"]["lighting"]["room_minimum"]["East"] += .01
    with pytest.raises(ValueError, match="IES power density"):
        lighting_records.recover(SimpleNamespace(**dict(vars(records), config=changed)), saved)
    fewer = deepcopy(saved)
    fewer["variables"]["lighting"].pop()
    with pytest.raises(ValueError, match="room selection"):
        lighting_records.recover(records, fewer)
