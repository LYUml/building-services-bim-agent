"""A performance pass cannot waive the current indoor-unit height bound."""

import csv
import json
from types import SimpleNamespace

import pytest

from bsa import workspace
from bsa.optimization import decision, study
from bsa.optimization.search import solve
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash


def _fixture(tmp_path, height):
    pytest.importorskip("shapely")
    from bsa.roomair.optimization import choices, planning

    examples = workspace.ROOT / "examples/optimization"
    config = load_json(examples / "roomair-config.json")
    data = load_json(examples / "dwelling.json")
    for elem in data["elements"]:
        if elem["category"] == "area":
            elem["h"] = height
    model = tmp_path / "survey.json"
    root = tmp_path / "run"
    root.mkdir()
    dump_json(model, data)
    inputs = {"model": file_hash(model)}
    evaluator = SimpleNamespace(baseline=config["baseline"], units={"metric": "kWh"},
                                variables={k: [v] for k, v in config["baseline"].items()})
    evaluator.variables["equipment"].append("reserve")
    policy = dict(source="Synthetic ranking", constraints=[], search=dict(method="exact", max_evaluations=2),
                  objectives=dict(metric=dict(sense="min", unit="kWh", weight=1, scale=1)))

    def evaluate(uid, selection):
        brief, rank = choices.resolve(config, selection)
        rooms, plan = planning.plan(data, brief, rank)
        folder = root / uid
        folder.mkdir()
        dump_json(folder / "plan.json", plan)
        dump_json(folder / "source.json", dict(schema="bsa.roomair-inputs/1", inputs=inputs,
                                               configuration=config, choices=selection))
        with (folder / "zones.csv").open("w", encoding="utf8", newline="") as fp:
            writer = csv.writer(fp)
            writer.writerow(["zone", "room_id", "indoor", "outdoor", "height_m"])
            for room, row in zip(rooms, plan["rooms"], strict=True):
                writer.writerow([room["key"], room["id"], row["indoor"], row["outdoor"], room["h"]])
        return dict(failures=[] if rank == 0 else ["Unrelated exclusion"], metrics={"metric": rank}, details={})

    saved = dict(solve(policy, evaluator, evaluate), evaluator="roomair", schema="bsa.optimization-result/1",
                 inputs=inputs, policy=policy)
    dump_json(root / "search.json", saved)
    dump_json(root / "manifest.json", dict(inputs=inputs, artifacts=study._manifest(root)))
    return root, model


@pytest.mark.parametrize("height,margin,remaining", [(2.6, -120, 0), (2.72, 0, 1), (2.9, 180, 1)])
def test_height_gate_preserves_history_and_other_exclusions(tmp_path, monkeypatch, height, margin, remaining):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    root, model = _fixture(tmp_path, height)
    result = decision.reselect(root, benchmark_budget=2, indoor_height_model=model)
    check = result["indoor_height"]
    assert check["status"] == ("fail" if margin < 0 else "review")
    assert check["construction_approved"] is check["field_verified"] is False
    assert check["source"]["page"] == 21 and len(check["source"]["sha256"]) == 64
    assert check["remaining_count"] == result["feasible_count"] == result["benchmark"]["feasible_count"] == remaining
    assert check["excluded_count"] == (2 if margin < 0 else 0)
    assert result["selected_id"] == ("C00001" if remaining else None)
    assert len(check["circuits"]) == 2
    for circuit in check["circuits"].values():
        assert circuit["margin_mm"] == margin
        assert circuit["products"] == ["FDXM25F9", "FDXM35F9"]
    assert decision.reselect(root)["feasible_count"] == 1


def test_height_input_and_zone_binding(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    root, model = _fixture(tmp_path, 2.6)
    with pytest.raises(ValueError, match="original dwelling"):
        decision.reselect(root, indoor_height_model=root / "search.json")
    path = root / "C00002/zones.csv"
    path.write_text(path.read_text().replace("2.6", "3.0"), encoding="utf8")
    receipt = dict(inputs={"model": file_hash(model)}, artifacts=study._manifest(root))
    (root / "manifest.json").write_text(json.dumps(receipt), encoding="utf8")
    with pytest.raises(ValueError, match="schedule"):
        decision.reselect(root, indoor_height_model=model)
