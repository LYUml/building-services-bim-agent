"""Exercise the local example generators without any private survey or native engine."""

import runpy

import pytest

from bsa import workspace
from bsa.readback.codec import load_json

EXAMPLES = workspace.ROOT / "benchmarks/optimization"


def test_control_catalogues(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    script = runpy.run_path(str(EXAMPLES / "zoned.py"))
    prepare = script["prepare"]
    folder = tmp_path / "decisions"
    prepare(folder)
    with pytest.raises(FileExistsError):
        prepare(folder)
    with pytest.raises(ValueError, match="fresh directory"):
        prepare(tmp_path.parent / "elsewhere")

    survey = load_json(workspace.ROOT / "examples/optimization/roomair-config.json")
    for name, method, count, group_count in [
        ("grouped", "adaptive", 27, 3), ("independent", "adaptive", 36, 7),
        ("binary", "exact", 128, 7), ("ternary", "exact", 2187, 7),
    ]:
        problem = load_json(folder / (name + ".json"))
        config = load_json(folder / (name + "-config.json"))
        assert problem["policy"]["search"] == dict(method=method, max_evaluations=count)
        bound, = problem["policy"]["constraints"]
        assert (bound["metric"], bound["op"], bound["unit"], bound["value"]) == (
            "min_sensitivity_fraction", ">=", "1", survey["brief"]["simulation"]["comfort_fraction"])
        assert config["brief"] == survey["brief"] and config["baseline"] == survey["baseline"]
        for key in ("equipment", "cooling"):
            assert list(config["options"][key]) == [config["baseline"][key]]
        assert list(config["options"]["heating"].values()) == (
            [22.8, 23] if name == "binary" else [22, 22.8, 23])
        groups = config["heating_groups"]
        assert len(groups) == group_count
        assert sorted(z for room_ids in groups.values() for z in room_ids) == [f"Z{i:03d}" for i in range(1, 8)]
    assert (folder / "ternary-config.json").read_bytes() == (folder / "independent-config.json").read_bytes()
