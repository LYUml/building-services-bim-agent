"""Check per-group controller choices at search, sizing and readback boundaries."""

from collections import Counter
from copy import deepcopy
from itertools import product
from math import prod
import runpy

import pytest

from bsa import workspace
from bsa.optimization import option_rules
from bsa.readback.codec import load_json
from bsa.roomair.optimization import choices, zones


BENCHMARK = workspace.ROOT / "benchmarks/optimization"


def test_distinct_controller_subsets_and_the_common_reference(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    setup = runpy.run_path(str(BENCHMARK / "zoned.py"))
    dest = tmp_path / "independent-controls"
    setup["prepare"](dest, individual=True)
    cfg = load_json(dest / "room-cooling-config.json")
    policy = load_json(dest / "room-cooling.json")["policy"]
    choices.validate(cfg)
    parent = setup["catalogue"]("targeted")[1]
    assert cfg["brief"] == parent["brief"] and cfg["baseline"] == parent["baseline"]
    base = zones.expand(cfg, cfg["baseline"])
    copy = deepcopy(cfg)
    options = zones.available(cfg)
    assert prod(map(len, options.values())) == 256 == policy["search"]["max_evaluations"]
    assert all(base[k] in v for k, v in options.items())
    assert options["heating.remaining"] == {"warm": 23.}
    assert options["cooling.Z001"] == {"base": 24.5, "c25": 25.}
    assert options["cooling.warm_limit"] == {"c24": 24., "base": 24.5}
    assert choices.resolve(cfg, base) == choices.resolve(parent, zones.expand(parent, parent["baseline"]))
    observed = set()
    for setting in product(*options.values()):
        command = dict(zip(options, setting, strict=True))
        brief, rank = choices.resolve(cfg, command)
        assert rank == 0
        actual_values = []
        for k in ("heating", "cooling"):
            by_room = {}
            field = zones.SETPOINTS[k]
            for group, room_ids in cfg[k + "_groups"].items():
                for zone in room_ids:
                    actual = brief.get("_room_" + field, {}).get(zone, brief["loads"][field])
                    assert actual == cfg["options"][k][command[k + "." + group]]
                    by_room[zone] = actual
            actual_values.append(tuple(by_room[k] for k in sorted(by_room)))
        observed.add(tuple(actual_values))
    monkeypatch.syspath_prepend(str(BENCHMARK))
    checker = runpy.run_path(str(BENCHMARK / "controller.py"))
    assert len(observed) == 256
    assert checker["room_cooling_keys"]() == observed
    assert cfg == copy
    for key, value in [("heating.pair", "h235"), ("cooling.Z001", "c24"), ("cooling.warm_limit", "c25")]:
        with pytest.raises(ValueError, match="one declared"):
            choices.resolve(cfg, {**base, key: value})


@pytest.mark.parametrize("invalid", [
    None, {}, [], {"equipment": ["minimum"]}, {"cooling": ["base"]}, {"cooling.missing": ["base"]},
    {"heating.pair": []}, {"heating.pair": ["h225"]}, {"heating.pair": ["warm", "warm"]},
    {"heating.pair": ["warm", "base"]}, {"cooling.warm_limit": ["base", {}]},
])
def test_group_restrictions_must_keep_the_reference_and_only_known_options(invalid):
    cfg = runpy.run_path(str(BENCHMARK / "zoned.py"))["targeted"]()[1]
    with pytest.raises(ValueError, match="group_options|distinct declared"):
        choices.validate(dict(cfg, group_options=invalid))


def test_restriction_order_does_not_reorder_or_mutate_the_catalogue():
    cfg = runpy.run_path(str(BENCHMARK / "zoned.py"))["targeted"]()[1]
    assert zones.available(cfg) == zones.expand(cfg, cfg["options"])
    cfg["group_options"] = {"cooling.warm_limit": ["base", "c24"]}
    restricted = zones.available(cfg)
    assert list(restricted["cooling.warm_limit"]) == ["c24", "base"]
    assert list(restricted["cooling.remaining"]) == ["c24", "base", "c25", "relaxed"]
    cfg["cooling_groups"] = None
    with pytest.raises(ValueError, match="named cooling groups"):
        choices.validate(cfg)


def test_all_cooling_partitions_preserve_exactly_their_common_commands():
    cfg = runpy.run_path(str(BENCHMARK / "zoned.py"))["room_cooling"]()[1]
    options = zones.available(cfg)
    keys = sorted(k for k in options if k.startswith("cooling.Z"))
    assert len(keys) == 5
    rows = [dict(zip(options, row, strict=True)) for row in product(*options.values())]
    counts = Counter()
    for code in product(range(5), repeat=5):
        if code[0] or any(v > max(code[:i]) + 1 for i, v in enumerate(code) if i):
            continue
        # Label blocks by first appearance, independently of the browser's insertion order.
        groups = [[keys[i] for i, block in enumerate(code) if block == j] for j in range(max(code) + 1)]
        counts[len(groups)] += 1
        restrictions = [g for g in groups if len(g) > 1]
        rules = option_rules.rules(dict(equal_choices=restrictions), options)
        actual = [row for row in rows if all(option_rules.matches(row, r) for r in rules)]
        assert len(actual) == option_rules.space_size(options, rules) == 2 ** (len(groups) + 3)
        for row in actual:
            brief, _ = choices.resolve(cfg, row)
            by_zone = brief.get("_room_cool_c", {})
            for group in restrictions:
                assert len({by_zone.get(k.split(".")[1], brief["loads"]["cool_c"]) for k in group}) == 1
    assert counts == {1: 1, 2: 15, 3: 25, 4: 10, 5: 1}
