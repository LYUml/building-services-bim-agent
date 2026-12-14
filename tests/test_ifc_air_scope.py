"""Scope from IFC source fields and a brief. No room IDs in the named task."""

from pathlib import Path
from types import SimpleNamespace as Obj
import json

import pytest

from bsa.roomair import design, issue
from bsa.spatial_review import review
from bsa.split_system import ifc_survey as reader, room_scope as scope


@pytest.fixture
def task():
    b = json.loads(
        (
            Path(__file__).resolve().parents[1] / "benchmarks/low-speed/brief.json"
        ).read_bytes()
    )
    b["ifc"] = dict(
        building="TEST",
        source="Test survey",
        credit="Analytical test",
        scope=dict(
            storey="Level A",
            source="Study assumptions",
            uses={"Büro": "OFFICE"},
            exclude={"Hall": "Retain existing ventilation"},
            match="first_word",
        ),
    )
    b["loads"]["latent_w_m2"] = 0
    b["room_program"] = dict(
        rooms={},
        source="Assumption",
        basis="assumption",
        uses={
            "OFFICE": dict(
                m2_person=12,
                sensible_w_person=70,
                latent_w_person=45,
                outdoor=dict(
                    lps_person=5,
                    lps_m2=0.3,
                    ach=0,
                    fixed_lps=0,
                    method="Sum",
                    fan_pa=100,
                    fan_efficiency=0.5,
                ),
            )
        },
    )
    return b


@pytest.fixture
def inventory():
    def r(i, label, storey="LEVEL  A", floor="F1"):
        return dict(
            id="a" + str(i),
            floor=floor,
            storey=storey,
            number=str(20 + i),
            label=label,
            section_m2=20,
        )

    return dict(
        rooms={
            "A": r(1, "BU\u0308RO  5"),
            "B": r(2, "Hall West"),
            "C": r(3, "Plant", "Level B", "F2"),
        },
        ifc_sha256="abc",
        brief_sha256="def",
        building_guid="BLOCK",
        pending=[],
    )


def test_declared_plan_review_follows_the_selected_design_scope(inventory, task):
    inventory["area_review"] = {
        "B": dict(reason="review hall"),
        "C": dict(reason="other level"),
    }
    assert not scope.classify(inventory, task)[1]["issues"]
    inventory["area_review"]["A"] = dict(reason="Unverified height", source="plan")
    rooms, report = scope.classify(inventory, task)
    assert report["issues"] == [
        dict(code="space_area", guid="A", reason="Unverified height")
    ]
    assert report["rooms"]["A"]["area_review"]["source"] == "plan"
    with pytest.raises(ValueError, match="FootPrint"):
        reader.architecture(inventory, task, rooms)
    task["ifc"].pop("scope")
    task["ifc"]["rooms"] = rooms
    assert reader.schedule(inventory, task) == (None, None)


def test_raw_labels_and_exclusion(inventory, task):
    item = Obj(ObjectType="Office space ", LongName=" Büro 5")
    rel = Obj(get_pset=lambda e, p, n: " BÜRO 3 ")
    names = scope.names(item, rel)
    assert names == {
        "Pset_SpaceCommon.Reference": "BÜRO 3",
        "LongName": "Büro 5",
        "ObjectType": "Office space",
    }
    rooms, rec = scope.classify(inventory, task)
    assert rooms == {"A": "OFFICE"} and not rec["issues"]
    assert (
        rec["rooms"]["B"]["reason"] == "Retain existing ventilation"
        and rec["inventory_rooms"] == 3
    )
    inventory["rooms"]["A"]["names"] = names
    assert len(scope.classify(inventory, task)[1]["rooms"]["A"]["evidence"]) == 2
    names["ObjectType"] = "Hall"
    scope_map, rec = scope.classify(inventory, task)
    assert not scope_map and rec["rooms"]["A"]["reason"] == "Conflicting room uses"


@pytest.mark.parametrize(
    "change",
    [
        {"uses": {"Büro": "OFFICE", "BÜRO": "OFFICE"}},
        {"uses": {"Büro A": "OFFICE"}},
        {"exclude": {"büro": "Other"}},
        {"exclude": {"Hall": " "}},
        {"uses": {"Büro": "MadeUp"}},
        {"source": " "},
        {"match": "startswith"},
        {"storey": None},
        {"extra": "ignore"},
    ],
)
def test_bad_lexicon(change, task, inventory):
    task["ifc"]["scope"].update(change)
    with pytest.raises(ValueError):
        scope.classify(inventory, task)


def test_full_match_and_no_blind_guess(task, inventory):
    task["ifc"]["scope"].update(match="full", uses={"Büro 5": "OFFICE"})
    _, report = reader.schedule(inventory, task)
    assert report["counts"] == dict(selected=1, excluded=0, unresolved=1)
    assert report["issues"][0]["guid"] == "B"
    inventory["rooms"]["C"]["storey"] = "level a"
    _, report = reader.schedule(inventory, task)
    assert report["issues"][0]["code"] == "storey_missing_or_ambiguous"
    task["ifc"]["scope"]["storey"] = "Level"
    assert not scope.classify(inventory, task)[0]


def test_hash_and_guid_modes(task, inventory):
    task["ifc"]["ifc_sha256"] = "edited"
    with pytest.raises(ValueError, match="digest"):
        reader.schedule(inventory, task)
    task["ifc"].update(ifc_sha256="abc", rooms={"A": "OFFICE"})
    with pytest.raises(ValueError, match="GUID"):
        reader.schedule(inventory, task)


def test_failed_facade_keeps_design_day_duties(task, inventory):
    _, report = scope.classify(inventory, task)
    r = dict(
        id="a1",
        key="Z001",
        kind="OFFICE",
        net_area_m2=20,
        h=3,
        facade_m=4,
        glass_m2=2,
        base=False,
        roof=False,
    )
    m = dict(ifc_rooms={"a1": {"guid": "A"}}, zones=[r], mounts={"Z001": []})
    scope.evaluate(m, task, report)
    assert report["issues"] == [dict(code="no_direct_split_axis", key="Z001", guid="A")]
    assert report["design_day_sums"]["people"] == 2
    assert report["design_day_sums"]["outdoor_lps"] == 16
    duty = report["rooms"]["A"]["duty"]
    assert duty["cooling_w"] == pytest.approx(duty["sensible_w"] + duty["latent_w"])
    assert report["rooms"]["A"]["capacity_screen"]["installation_verified"] is False
    _, changed = scope.classify(inventory, task)
    task["loads"]["solar_glass_w_m2"] = 15000
    scope.evaluate(m, task, changed)
    assert changed["issues"][-1]["code"] == "paired_capacity"


def test_never_author_or_partially_select_held_inventory(
    task, inventory, tmp_path, monkeypatch
):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    source = tmp_path / "model.IFC"
    source.write_bytes(b"synthetic reader fixture")
    brief = tmp_path / "task.json"
    brief.write_text(json.dumps(task))
    inventory["rooms"]["B"]["label"] = "Hallway"
    inventory["pending"].append({"reason": "Opening"})
    monkeypatch.setattr(
        reader,
        "survey",
        lambda path, fingerprint: dict(inventory, ifc_sha256=fingerprint),
    )
    responses = [
        reader.run(source, tmp_path / "survey", brief),
        design.run(source, brief, tmp_path / "plan.json"),
        issue.run(
            source,
            brief,
            tmp_path / "issued",
            weather=None,
            revit=None,
            runner=None,
            autocad=None,
        ),
    ]
    assert all(x["status"] == "review" for x in responses)
    assert responses[1]["plan"] is None and responses[2]["issue"] is None
    assert not (tmp_path / "survey/building.json").exists()
    assert {f.name for f in (tmp_path / "issued").iterdir()} == {
        "survey.json",
        "scope.json",
    }
    rec = json.loads((tmp_path / "plan.json").read_bytes())["scope"]
    assert rec == json.loads((tmp_path / "issued/scope.json").read_bytes())
    assert rec["counts"]["unresolved"] == rec["geometry_pending"] == 1
    with pytest.raises(ValueError, match="reproduce"):
        review.run(source, brief, tmp_path / "issued", tmp_path / "review")


def test_prepared_model_scope_identity(task, inventory):
    _, rec = scope.classify(inventory, task)
    m = dict(ifc_scope=rec, ifc_sha256="abc", scope_ids=["a1"])
    design.check_scope(m, task, ["", "def"])
    with pytest.raises(ValueError, match="Rebuild"):
        design.check_scope(m, task, ["", "changed"])
    m["scope_ids"].append("a3")
    with pytest.raises(ValueError, match="Rebuild"):
        design.check_scope(m, task, ["", "def"])


def test_source_changes_during_preparation(tmp_path, monkeypatch):
    source = tmp_path / "raw.ifc"
    source.write_bytes(b"first")
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))

    def survey(path, before):
        path.write_bytes(b"second")
        return {}

    monkeypatch.setattr(reader, "survey", survey)
    with pytest.raises(ValueError, match="Changed"):
        reader.run(source, tmp_path / "survey")
    assert not (tmp_path / "survey").exists()
