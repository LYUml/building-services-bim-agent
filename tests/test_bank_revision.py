"""Change effects from independently reconstructed branch and annual records."""

from copy import deepcopy
import json
import pytest
from bsa.plant import bank_revision as revision
from bsa.plant.issue import digest, save


def sample():
    entry = dict(
        room="Garden",
        key="Z014",
        requirements=dict(
            use="OFFICE", people=4, outdoor_lps=24.1, cooling_w=1520, heating_w=1240
        ),
        unit="AH",
        unit_type="Y",
        terminal="Outlet",
        pairs=1,
        trim_w=0.0,
        supply_lps=110.0,
        available_m=2.4,
        comfort=0.96,
        sensitivity=0.90,
        reach_fraction=0.95,
        unmet_h=0.0,
        nc_bound=19,
        routes=[
            dict(
                mark="Cold",
                side="S",
                position_m=[1, 2, 3],
                path_pa=62.4,
                balance_pa=6.1,
                runs=[
                    dict(
                        mark="ABC",
                        service="S",
                        start_m=[0, 2, 3],
                        end_m=[1, 2, 3],
                        diameter_mm=250,
                        flow_m3h=396,
                    )
                ],
            )
        ],
    )
    return dict(
        rooms={
            "first": entry,
            "next": dict(deepcopy(entry), key="Z015", room="Library"),
        },
        units={},
        hvac_kwh=4200,
        peak_hour_kw=11.6,
        openings=1,
    )


def test_shared_effect_and_unchanged_room_regression_are_distinct():
    original = sample()
    delta = deepcopy(original)
    a, b = delta["rooms"].values()
    a["requirements"].update(people=5, outdoor_lps=29.1)
    a["routes"][0]["runs"][0]["diameter_mm"] = 315
    b["routes"][0]["balance_pa"] = 17.8
    b.update(unmet_h=0.5, sensitivity=0.89)
    change = revision.compare("b" * 64, original, delta)
    assert change["effects"]["first"]["changed"] == ["requirements", "route"]
    assert change["effects"]["next"]["changed"] == ["flow_or_pressure"]
    receipt = revision.summary(change)
    assert receipt["status"] == "hold"
    assert receipt["demand"] == ["Z014"] and receipt["shared"] == ["Z015"]
    assert receipt["review"] == [
        dict(guid="next", room="Library", worse=["sensitivity", "unmet_h"])
    ]
    assert original == sample()


def test_marks_are_not_a_geometry_change_and_missing_room_is_not_silently_ignored():
    original = sample()
    new = deepcopy(original)
    new["rooms"]["first"]["routes"][0]["mark"] = "New"
    new["rooms"]["first"]["routes"][0]["runs"][0]["mark"] = "Different"
    assert revision.summary(revision.compare("c" * 64, original, new))["retained"] == [
        "Z014",
        "Z015",
    ]
    del new["rooms"]["next"]
    with pytest.raises(ValueError, match="coverage"):
        revision.compare("c" * 64, original, new)


@pytest.mark.parametrize(
    "field",
    ["comfort", "sensitivity", "reach_fraction", "available_m", "nc_bound", "unmet_h"],
)
def test_worse_unchanged_scope_never_disappears(field):
    current = sample()
    current["rooms"]["next"][field] += 1 if field in ("nc_bound", "unmet_h") else -0.1
    decision = revision.summary(revision.compare("5" * 64, sample(), current))
    assert decision["review"][0]["worse"] == [field]
    assert decision["status"] == "hold"


def test_prior_documents_must_stay_bound(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    f = tmp_path / "snapshot.json"
    save(f, sample())
    basis = dict(files={f: digest(f)})
    revision.verify_basis(basis)
    f.write_text("{}")
    with pytest.raises(ValueError, match="Prior shared issue"):
        revision.verify_basis(basis)


def test_repeated_reads_cannot_replace_bound_simulation(tmp_path, monkeypatch):
    from bsa.plant import bank_review

    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    files = {}
    folder, safe = bank_review.inside(tmp_path, evidence=files)
    sql = folder / "eplusout.sql"
    sql.write_bytes(b"first run")
    safe(sql)
    before = digest(sql)
    sql.write_bytes(b"late replacement")
    safe(sql)
    assert files[sql] == before
    with pytest.raises(ValueError, match="eplusout.sql"):
        revision.verify_basis(dict(files=files))


def test_reconstruct_both_issues_and_refuse_invented_previous(tmp_path, monkeypatch):
    from bsa.plant import bank_basis

    monkeypatch.setattr(bank_basis, "details", lambda m, v: v)
    change = revision.compare("b" * 64, sample(), sample())
    p = tmp_path / "revision.json"
    save(p, change)
    issue = dict(sha256={"Revision": digest(p)}, revision=revision.summary(change))
    prior = dict(live=sample(), digest="b" * 64)
    assert revision.check_previous(tmp_path, issue, {}, sample(), prior) == change
    prior["live"]["rooms"]["first"]["supply_lps"] += 6
    with pytest.raises(ValueError, match="revision.json"):
        revision.check_previous(tmp_path, issue, {}, sample(), prior)
    p.write_text(json.dumps(dict(change, effects={})))
    with pytest.raises(ValueError, match="evidence"):
        revision.check_previous(tmp_path, issue, {}, sample(), None)
