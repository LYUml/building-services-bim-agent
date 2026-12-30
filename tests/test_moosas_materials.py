"""Boundary tests for the opt-in envelope and the independently reopened annual IDF."""

from copy import deepcopy
from types import SimpleNamespace

import pytest
from bsa.moosas_case import inputs
from bsa.moosas_case.native import materials as idf_layers
from bsa.readback.codec import load_json
from bsa.readback.room_selection import project

from bsa import readback, workspace

DEMO = workspace.ROOT / "examples/model-readback"
CASE = DEMO / "office-pair-thermal.json"


@pytest.fixture
def sample():
    case = load_json(CASE)
    model = project(readback.from_document(load_json(DEMO / "office-pair.json")), [case["space_uid"]])[0]
    spec = load_json(DEMO / "office-pair-envelope.json")["targets"]["gbxml"]
    native = {case["space_uid"]: dict(glazing=2, envelope=spec)}
    return SimpleNamespace(model=model, native=native, evidence={}), case, spec


def test_explicit_selection_only(sample):
    observed, case, spec = sample
    with pytest.raises(ValueError, match="annual"):
        inputs.bind(observed, case, external=False)
    result = inputs.bind(observed, case, external=False, annual=True)
    assert result["energyplus_envelope"] == spec
    assert result["room_uid"] == spec["space_uid"]
    legacy = deepcopy(case)
    legacy.pop("energyplus_envelope")
    assert inputs.bind(observed, legacy, external=False) == inputs.bind(
        observed, legacy, external=False, annual=True
    )
    assert "energyplus_envelope" not in inputs.bind(observed, legacy, external=False, annual=True)
    observed.native.clear()
    with pytest.raises(ValueError, match="declared room envelope"):
        inputs.bind(observed, case, external=False, annual=True)


@pytest.mark.parametrize(
    "change", ["space", "window", "thermal", "extra", "fixed", "solar", "visible", "invalid", "missing"]
)
def test_no_implicit_substitution(sample, change):
    obs, case, spec = sample
    pane = spec["windows"][case["windows"][0]["uid"]]
    if change == "space":
        spec["space_uid"] = "other"
    elif change == "window":
        spec["windows"].popitem()
    elif change == "thermal":
        spec["opaque_constructions"]["roof"]["layers"][0]["conductivity_w_mk"] = 0
    elif change == "extra":
        spec["opaque_constructions"]["arbitrary"] = {}
    elif change == "fixed":
        pane["opening_type"] = "FixedWindow"
    elif change == "solar":
        pane["solar_heat_gain_coefficient"] = 1
    elif change == "visible":
        pane["visible_transmittance"] = 1
    elif change == "invalid":
        case["energyplus_envelope"] = True
    elif change == "missing":
        case["windows"].pop()
    with pytest.raises(ValueError):
        inputs.bind(obs, case, external=False, annual=True)
    if change == "fixed":
        case["windows"][0]["open_area_fraction"] = 0
        inputs.bind(obs, case, external=False, annual=True)


@pytest.fixture
def annual(sample):
    _, _, spec = sample
    # Reopening a stored file must not require parsing a user label as an IDF token.
    spec["opaque_constructions"]["floor"]["layers"][0]["name"] = "a, ! Fake ;"
    groups = {
        k: [] for k in (idf_layers.CONSTRUCTION, idf_layers.OPAQUE, idf_layers.GLASS, idf_layers.SURFACE)
    }
    for kind, name, fields in idf_layers._definitions(spec):
        groups[kind].append(SimpleNamespace(Name=name, obj=[kind, name, *fields.values()], **fields))
    assert "Fake" not in str(groups)
    for role, name in (("Wall", "BSA-EXTERIOR-WALL"), ("Roof", "BSA-ROOF"), ("Floor", "BSA-FLOOR")):
        groups[idf_layers.SURFACE].append(
            SimpleNamespace(Name=role, Surface_Type=role, Construction_Name=name)
        )
    windows = {
        uid: SimpleNamespace(Name=uid, Construction_Name=f"BSA-WINDOW-{i:03d}")
        for i, uid in enumerate(sorted(spec["windows"]), 1)
    }
    return SimpleNamespace(idfobjects=groups), windows, spec


@pytest.mark.parametrize(
    "fault", ["solar", "u", "absorptance", "duplicate", "layer", "order", "wrong_window", "wrong_wall"]
)
def test_detect_wrong_saved_reference_or_property(annual, fault):
    idf, windows, spec = annual
    result = idf_layers.check(*annual)
    assert result["opaque_layers"] == 4 and result["simple_glazing_systems"] == 2
    groups = idf.idfobjects
    if fault == "solar":
        groups[idf_layers.GLASS][1].Solar_Heat_Gain_Coefficient = 0.31
    elif fault == "u":
        groups[idf_layers.GLASS][0].UFactor = 3.2
    elif fault == "absorptance":
        groups[idf_layers.OPAQUE][-1].Thermal_Absorptance = 0.15
    elif fault == "duplicate":
        groups[idf_layers.OPAQUE].append(groups[idf_layers.OPAQUE][0])
    elif fault == "layer":
        groups[idf_layers.OPAQUE].pop()
    elif fault == "order":
        slab = next(c for c in groups[idf_layers.CONSTRUCTION] if c.Name == "BSA-FLOOR")
        slab.obj[2:] = slab.obj[2:][::-1]
    elif fault == "wrong_window":
        windows[sorted(windows)[0]].Construction_Name = "BSA-WINDOW-002"
    elif fault == "wrong_wall":
        groups[idf_layers.SURFACE][0].Construction_Name = "BSA-ROOF"
    with pytest.raises(ValueError):
        idf_layers.check(idf, windows, spec)
