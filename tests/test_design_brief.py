"""Validate input authority without invoking equipment placement or a host."""

from copy import deepcopy
from pathlib import Path
import json

import pytest

from bsa.roomair import design_brief

ROOT = Path(__file__).resolve().parents[1]


def brief():
    return json.loads((ROOT / "benchmarks/low-speed/brief.json").read_bytes())


@pytest.mark.parametrize(
    "path, value, message",
    [
        (("devices", 0, 5), True, "catalogue duties"),
        (("devices", 0, 1), " ", "catalogue duties"),
        (("devices", 0), ["indoor", "outdoor", 2350, 1810, 3200], "catalogue duties"),
        (("tmra", "254"), [[250, 6, .02], [240, 5, .01]], "throw data"),
        (("tmra", "254", 0, 2), True, "throw data"),
        (("loads", "heat_c"), float("nan"), "load criteria"),
        (("loads", "cool_c"), float("nan"), "load criteria"),
        (("references", "units"), " ", "Missing source"),
    ],
)
def test_invalid_data_cannot_reach_selection(path, value, message):
    data = brief()
    parent = data
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = value
    with pytest.raises(ValueError, match=message):
        design_brief.validate(data)


@pytest.mark.parametrize(
    "source",
    [
        "benchmarks/exposure/brief.json",
        "benchmarks/low-speed/brief.json",
        "benchmarks/operating/brief.json",
        "benchmarks/platform/brief.json",
        "benchmarks/roomair/brief.json",
        "benchmarks/split-system/brief.json",
        "examples/optimization/roomair-low-static.json",
        "examples/optimization/roomair-config.json",
    ],
)
def test_existing_briefs_preserve_their_sources_and_reject_decisions(source):
    doc = json.loads((ROOT / source).read_bytes())
    data = doc.get("brief", doc)
    original = deepcopy(data)
    design_brief.validate(data)
    for field in ("_room_heat_c", "_room_cool_c", "_preheat", "_ventilation_pa"):
        with pytest.raises(ValueError, match="verified plan"):
            design_brief.validate(dict(data, **{field: {"Z001": 22}}))
    assert data == original


def test_existing_public_imports_still_share_one_catalogue_and_input_contract():
    from bsa.roomair import controls, control_options, design, products, product_specs
    from bsa.roomair.products import slim, samsung_data

    assert controls.validate is control_options.validate
    assert design.validate is design_brief.validate
    assert products.validate is product_specs.validate
    assert slim.validate is product_specs.samsung.validate
    assert samsung_data.PAIR is product_specs.samsung.PAIR
    assert samsung_data.references() == product_specs.samsung.references()
