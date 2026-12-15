"""Regression for measured outdoor air and fan duty across native revisions."""

from copy import deepcopy

import pytest

from bsa.split_system import outdoor_change as delta
from bsa.split_system import revision


def issue(q=30, fan="fan-A", move=0):
    circuits, items, cuts = {}, {}, {}
    for code, y in (("S", 0), ("X", 5)):
        tag = "V" + code + "015"
        unit, hood = "F" + tag, ("OA" if code == "S" else "EA") + tag
        nodes, ducts = {}, {}
        for i, key in enumerate([tag, unit, hood]):
            point = [i, y + move, 2.4]
            nodes[key] = dict(xyz=point, size=[0.4] * 3)
            items[key] = dict(xyz=point, selection=fan if key == unit else key)
        items[tag]["airflow"] = q * 3.6
        for key in ("B" + tag, "D" + hood):
            ducts[key] = dict(mm=160, m=0.6)
            items[key] = dict(ducts[key], q=q * 3.6)
        cut = dict(duct="B" + tag, wall="a", opening_m=0.23, depth_m=0.25)
        cuts["B" + tag] = [0.23, 0.23, 0, 0.25, 0.25, 0.25, 0.25, 0, 0, 0, 0]
        circuits[tag] = dict(
            read_lps=q,
            network=dict(nodes=nodes, ducts=ducts),
            entry=dict(
                terminal=tag,
                zone="Z015",
                code=code,
                fan=unit,
                hood=hood,
                guid="corridor",
            ),
            cut=cut,
            duty=dict(
                fan=fan,
                clean_w=q * 0.2,
                loaded_w=q * 0.24,
                path_pa=88,
                balance_pa=12,
                required_pa=100,
                loaded_pa=120,
                available_pa=140,
                reserve_pa=15,
                margin_pa=5,
            ),
        )
    zone = dict(
        program=dict(
            dedicated_pair=True, min_on_lps=q, fan_each_w=0.2 * q, vent_fans_kwh=0.4 * q
        )
    )
    return dict(
        service=dict(
            balanced_ventilation=dict(circuits=circuits, noise=dict(worst_dba=44))
        ),
        annual=dict(base=dict(zones=dict(Z015=zone), operation=dict(available_h=1000))),
        native=dict(items=items, survey=dict(air_openings=cuts)),
    )


def record(prior, current):
    notes = []
    return dict(
        review=notes,
        rooms=dict(Z015=dict(retained=True)),
        previous_issue_sha256="a" * 64,
        **delta.compare(prior, **current, findings=notes),
    )


def test_lower_duty_preserves_existing_bores_and_locations():
    original, updated = issue(), issue(q=25)
    saved = deepcopy(original)
    r = record(original, updated)
    result = revision.disposition(r, [], [], [], dict(status="pass"), dict(topics=0))
    assert result["ventilation_changed"] == dict(
        added=[],
        removed=[],
        layout=[],
        flow=["VS015", "VX015"],
        duty=["VS015", "VX015"],
        fan=[],
    )
    assert not r["review"] and saved == original
    delta.verify_current(r, **updated)
    with pytest.raises(ValueError, match="current issue"):
        delta.verify_current(r, **original)
    r["ventilation"]["changed"]["flow"].clear()
    with pytest.raises(ValueError, match="change list"):
        delta.labels(r)


def test_same_air_volume_but_equipment_or_location_changed():
    for new in (issue(fan="fan-B"), issue(move=0.35)):
        r = record(issue(), new)
        edits = delta.labels(r)["ventilation_changed"]
        assert edits["layout"] == ["VS015", "VX015"] and not edits["flow"]
        assert bool(edits["fan"]) == bool(
            new["native"]["items"]["FVS015"]["selection"] == "fan-B"
        )
        assert len(r["review"]) == 2


def test_missing_previous_path_requires_replacement_review():
    direct = issue()
    old = dict(service={}, annual={}, native={})
    assert not delta.labels(record(old, old))
    assert delta.labels(record(old, direct))["ventilation_changed"]["added"] == [
        "VS015",
        "VX015",
    ]
    revised = record(direct, old)
    assert revised["review"]
    assert delta.labels(revised)["ventilation_changed"]["removed"] == ["VS015", "VX015"]
    assert "After outside scope" in delta.totals(revised["ventilation"])


@pytest.mark.parametrize(
    "change", ["location", "selection", "flow", "duct", "cut", "guid", "program"]
)
def test_reject_mismatched_receipt_or_different_room(change):
    src = issue()
    rec = src["native"]
    items = rec["items"]
    if change == "location":
        items["FVS015"]["xyz"] = [0, 1, 2]
    elif change == "selection":
        items["FVX015"]["selection"] = "other"
    elif change == "flow":
        items["VS015"]["airflow"] = 0
    elif change == "duct":
        items["DOAVS015"]["mm"] += 1
    elif change == "cut":
        rec["survey"]["air_openings"]["BVX015"][2] = 0.001
    elif change == "guid":
        src["service"]["balanced_ventilation"]["circuits"]["VX015"]["entry"]["guid"] = (
            "other"
        )
    else:
        src["annual"]["base"]["zones"]["Z015"]["program"].pop("dedicated_pair")
    with pytest.raises(ValueError):
        record(issue(), src)


def test_printed_duties_and_change_list_are_required():
    v = record(issue(), issue(q=25))["ventilation"]
    lines = []
    delta.pages(
        v,
        lambda t, _: lines.append(t),
        lambda y, x, row, *a: lines.append(" ".join(row)),
        lambda x, y, s, *a: lines.append(s),
        "",
        "",
    )
    body = " ".join(" ".join(lines).split())
    delta.verify_report(body, v)
    for val in (
        "VS015 Before",
        "10.00 kWh",
        "25.00",
        "Installation changed None",
        "Air volume changed VS015, VX015",
    ):
        with pytest.raises(ValueError, match="ventilation change"):
            delta.verify_report(body.replace(val, "?"), v)
