from copy import deepcopy

import pytest

from bsa.plant import air_tables


@pytest.fixture
def sample():
    quantities = dict(
        ducts=dict(BS=dict(q=90, a="Fan", b="S")), nodes=dict(S=dict(kind="terminal"))
    )
    receipt = dict(items={}, air_tables=[])
    for idx, (role, mark) in enumerate((("DuctTerminal", "S"), ("DuctCurves", "BS"))):
        row = dict(index=1, mark=mark, flow="25.0 L/s", comment="Design duty 25.00 L/s")
        table = dict(
            name=role,
            id=idx,
            role=role,
            columns=dict(mark=0, flow=1, comment=2),
            rows=[row],
        )
        receipt["air_tables"].append(table)
        receipt["items"][mark] = dict(
            unique_id=mark,
            mark=mark,
            role=role,
            connectors=[dict(id=1)],
            pinned=False,
            grouped=False,
            comment=row["comment"],
            displayed_flow=dict(m3h=90, text=row["flow"]),
        )
    return quantities, receipt


def test_issue_uses_graph_without_duct_mark_convention(sample):
    plan, receipt = sample
    branch = plan["ducts"].pop("BS")
    plan["ducts"]["Nonstandard"] = branch
    receipt["items"]["Nonstandard"] = receipt["items"].pop("BS")
    receipt["air_tables"][1]["rows"][0]["mark"] = "Nonstandard"
    assert air_tables.verify_issue(*sample)["DuctTerminal"] == 1
    plan["ducts"]["extra"] = branch
    with pytest.raises(ValueError, match="ambiguous design branch"):
        air_tables.verify_issue(*sample)


def test_issue_cross_checks_both_schedules(sample):
    assert air_tables.verify_issue(*sample) == dict(DuctTerminal=1, DuctCurves=1)
    _, receipt = sample
    receipt["air_tables"].reverse()
    receipt["air_tables"][0]["rows"][0]["flow"] = "25,0 l/s"
    receipt["items"]["BS"]["displayed_flow"]["text"] = "25,0 l/s"
    assert air_tables.verify_issue(*sample)["DuctCurves"] == 1


@pytest.mark.parametrize(
    "fault",
    [
        "removed",
        "unavailable",
        "duplicate",
        "duty",
        "cell",
        "missing",
        "pending",
        "hidden",
        "zero",
    ],
)
def test_bad_schedule_stops_issue(sample, fault):
    _, receipt = sample
    table = receipt["air_tables"][0]
    rows = table["rows"]
    if fault == "removed":
        receipt["air_tables"].pop()
    if fault == "unavailable":
        table["unavailable"] = "merged"
    if fault == "duplicate":
        rows.append(deepcopy(rows[0]))
    if fault == "duty":
        receipt["items"]["S"]["displayed_flow"]["m3h"] = 95
    if fault == "cell":
        rows[0]["flow"] = "24.0 L/s"
    if fault == "missing":
        rows.clear()
    if fault in ("pending", "hidden", "zero"):
        text = dict(pending="Calculating...", hidden="", zero="0m3/h")[fault]
        receipt["items"]["S"]["displayed_flow"]["text"] = rows[0]["flow"] = text
    with pytest.raises(ValueError):
        air_tables.verify_issue(*sample)


def change(sample):
    q, receipt = sample
    first = dict(
        elements=list(receipt["items"].values()), air_tables=receipt["air_tables"]
    )
    p = dict(
        targets={("S", 1): 30, ("BS", 1): 30},
        ports={("S", 1): dict(flow_m3h=90), ("BS", 1): dict(flow_m3h=90)},
    )
    edits, pending = air_tables.comment_changes(first, p, ["S", "BS"])
    assert not pending
    after = deepcopy(first)
    for e, table in zip(after["elements"], after["air_tables"]):
        e["displayed_flow"].update(text="30.0 L/s", m3h=108)
        e["comment"] = "Design duty 30.00 L/s"
        table["rows"][0].update(flow="30.0 L/s", comment=e["comment"])
    return first, after, p["targets"], edits


def test_changed_comment_text_and_unverified_coverage(sample):
    first, after, targets, edits = change(sample)
    proof = air_tables.compare_tables(first, after, targets, edits)
    assert proof["flow_cells"] == proof["comment_cells"] == 2
    first["air_tables"].clear()
    after["air_tables"].clear()
    proof = air_tables.compare_tables(first, after, targets, edits)
    assert proof["unverified_comments"] == ["BS", "S"]
    assert proof["unverified_terminal_rows"] == ["S"]


@pytest.mark.parametrize(
    "fault",
    ["removed", "role", "missing", "repeated", "cell", "stale", "display", "merged"],
)
def test_captured_text_mismatch(sample, fault):
    first, after, targets, edits = change(sample)
    table = after["air_tables"][0]
    if fault == "removed":
        after["air_tables"].clear()
    if fault == "role":
        table["columns"].pop("flow")
    if fault == "missing":
        table["rows"].clear()
    if fault == "repeated":
        table["rows"] *= 2
    if fault == "cell":
        table["rows"][0]["flow"] = "25.0 L/s"
    if fault == "stale":
        after["elements"][0]["comment"] = "old"
    if fault == "display":
        table["rows"][0]["comment"] = "old"
    if fault == "merged":
        table.update(unavailable="unreadable")
    with pytest.raises(ValueError):
        air_tables.compare_tables(first, after, targets, edits)


@pytest.mark.parametrize(
    "text",
    [
        "Measured 25 L/s",
        "实测 25 L/s",
        "min 25 L/s",
        "25-50 L/s",
        "rated 25 L/s",
        "25 L/s or 50 L/s",
        "25 cfm",
        "250 L/s",
        "1,025 L/s",
        "Q -25 L/s",
        "25.0 m3/h",
    ],
)
def test_preserve_unrelated_or_unproven_fields(text):
    with pytest.raises(ValueError):
        air_tables._design_text(text, 25, 30)


def test_design_units_precision_and_additional_quantities(sample):
    assert air_tables._design_text("AHU 6 at 90.0 m³/h", 25, 27) == "AHU 6 at 97.2 m³/h"
    first, _, _, _ = change(sample)
    first["elements"][0]["comment"] = "25 L/s at 50 Pa"
    p = dict(targets={("S", 1): 27}, ports={("S", 1): dict(flow_m3h=90)})
    edits, pending = air_tables.comment_changes(first, p, [])
    assert not edits and pending[0]["mark"] == "S"
    edits, pending = air_tables.comment_changes(first, p, ["S"])
    assert (
        edits[0]["after"] == "27 L/s at 50 Pa" and "performance" in pending[0]["reason"]
    )
    first["elements"][0]["pinned"] = True
    with pytest.raises(ValueError, match="editable"):
        air_tables.comment_changes(first, p, ["S"])
