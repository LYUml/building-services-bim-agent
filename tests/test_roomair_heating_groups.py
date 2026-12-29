"""Group selections must trace to identical zones at design and at runtime."""

import csv
import os
from pathlib import Path

import pytest
from bsa.readback.codec import load_json

from bsa import work_area, workspace
from bsa.roomair import design, energy
from bsa.roomair.optimization import build, choices, zones

CONFIG = workspace.ROOT / "examples/optimization/roomair-config.json"


def study():
    c = load_json(CONFIG)
    c["heating_groups"] = {"priority": ["Z001"], "others": [f"Z{i:03d}" for i in range(2, 8)]}
    for k in ("equipment", "cooling"):
        baseline = c["baseline"][k]
        c["options"][k] = {baseline: c["options"][k][baseline]}
    return c


@pytest.mark.parametrize(
    "groups",
    [
        None,
        {},
        {"x": []},
        {"x": ["Z001"]},
        {"x": ["Z001", "Z002", "Z003"]},
        {"x": ["Z001", "Z002"], "y": ["Z002"]},
        {"x": ["Z001", "Z001", "Z002"]},
        {"x": "Z001", "y": ["Z002"]},
        {"x": ["Z001"], "X": ["Z002"]},
        {"a.b": ["Z001", "Z002"]},
    ],
)
def test_group_ids_are_unique_and_exhaustive(groups):
    with pytest.raises(ValueError, match="group"):
        zones.validate(dict(heating_groups=groups), [dict(key="Z001"), dict(key="Z002")])


def test_only_named_departures_get_dedicated_thermostats():
    c = study()
    choices.validate(c)
    base = zones.expand(c, c["baseline"])
    assert base == {
        "heating.priority": "base",
        "heating.others": "base",
        "cooling": "base",
        "equipment": "minimum",
    }
    nominal, _ = choices.resolve(c, base)
    assert "_room_heat_c" not in nominal
    targeted, _ = choices.resolve(c, {**base, "heating.priority": "warm"})
    assert targeted["_room_heat_c"] == {"Z001": 23.0}
    for i, expected in [(1, 23.0), (2, 22.8)]:
        r = dict(key=f"Z{i:03d}", net_area_m2=15, glass_m2=2, h=2.6, facade_m=4, base=True, roof=False)
        assert design.sizing_heat(r, targeted) == expected
        assert (design.duty(r, targeted)["heating_w"] > design.duty(r, nominal)["heating_w"]) == (i == 1)
    with pytest.raises(ValueError):
        choices.resolve(c, c["baseline"])
    with pytest.raises(ValueError):
        choices.resolve(c, dict(base, heating="warm"))


@pytest.mark.skipif(
    not (os.getenv("BSA_TEST_ROOM_AIR_DATA") and os.getenv("BSA_TEST_ENERGYPLUS")),
    reason="Local Swiss Dwellings 14870 and EnergyPlus required",
)
def test_original_model_and_local_change_are_independently_replayed(monkeypatch):
    import shutil

    source = Path(os.environ["BSA_TEST_ROOM_AIR_DATA"])
    with work_area.scratch() as folder:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(folder))
        for name in ("building.json", "Zurich.epw"):
            shutil.copyfile(source / name, folder / name)
        params = dict(
            model=folder / "building.json",
            epw=folder / "Zurich.epw",
            energyplus=Path(os.environ["BSA_TEST_ENERGYPLUS"]),
        )
        v = build(study(), **params)
        assert v.variables["heating.priority"] == ["base", "reference", "warm"]
        assert v.variables["cooling"] == ["base"] and v.variables["equipment"] == ["minimum"]
        old = build(load_json(CONFIG), **params)
        assert "heating" in old.variables
        common = folder / "old"
        ref = old.evaluate(old.baseline, common)
        baseline = v.evaluate(v.baseline, folder / "grouped")
        assert baseline == ref
        assert energy.sha(folder / "grouped/base/model.idf") == energy.sha(common / "base/model.idf")
        selected = {**v.baseline, "heating.priority": "warm"}
        p = folder / "targeted"
        result = v.evaluate(selected, p)
        assert result == v.verify(selected, p)
        request = load_json(p / "source.json")
        mapping = request["heating_c_by_zone"]
        assert mapping.keys() == request["zone_ids"].keys()
        assert mapping.pop("Z001") == 23 and set(mapping.values()) == {22.8}
        assert result["details"]["sensitivity_review"] == []
        assert result["metrics"]["electricity_kwh"] == pytest.approx(13453.965864, rel=1e-6)
        with (p / "zones.csv").open(encoding="utf8") as f:
            rows = list(csv.DictReader(f))
        assert [float(r["heat_c"]) for r in rows] == [23] + [22.8] * 6
        assert all(float(r["cool_c"]) == 24.5 for r in rows)
        with pytest.raises(ValueError, match="inputs"):
            v.verify(v.baseline, p)
