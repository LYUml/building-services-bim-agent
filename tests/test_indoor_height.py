"""Product mounting and alternative overhead layer evidence."""

from copy import deepcopy
from types import SimpleNamespace as NS

import ifcopenshell.util.element as material
import ifcopenshell.util.placement as placement
import numpy as np
import pytest
import shapely as sh

from bsa.split_system import indoor_height as height, ifc_ceiling as ceiling


def brief(**kw):
    cfg = dict(
        basis="assumption",
        source="Test overhead allowance",
        air_layers=["Gap"],
        reserved_m={"guid": 0.15},
    )
    cfg.update(kw)
    return {"ifc": {"ceiling_study": cfg}}


def source(b):
    return dict(
        ifc_sha256="source",
        ifc_rooms={"r": {"guid": "guid"}},
        ceiling_screen=dict(
            ifc_sha256="source",
            study=deepcopy(b["ifc"]["ceiling_study"]),
            field_verified=False,
            rooms={"guid": dict(low_m=5.657, high_m=5.985, pieces=[dict(slab="v")])},
        ),
    )


@pytest.mark.parametrize(
    "case",
    [
        dict(basis="measured"),
        dict(source=" "),
        dict(air_layers=[]),
        dict(air_layers=["Gap", "Gap"]),
        dict(air_layers=[None]),
        dict(reserved_m={"alien": 0}),
        dict(reserved_m={"guid": -1}),
        dict(reserved_m={"guid": float("nan")}),
        dict(reserved_m={"guid": True}),
        dict(clearance=0.04),
    ],
)
def test_require_bound_assumption(case):
    b = brief(**case)
    with pytest.raises(ValueError):
        ceiling.request(source(b), b)


def fake(monkeypatch, axis, depths=(50, 300, 120), sign="POSITIVE", offset=0):
    solid = NS(
        is_a=lambda t: t == "IfcExtrudedAreaSolid",
        Position=object(),
        ExtrudedDirection=NS(DirectionRatios=(0, 0, 1)),
        Depth=470,
    )
    slab = NS(
        ObjectPlacement=object(),
        Representation=NS(
            Representations=[NS(RepresentationIdentifier="Body", Items=[solid])]
        ),
    )
    usage = NS(
        is_a=lambda t: t == "IfcMaterialLayerSetUsage",
        LayerSetDirection="AXIS3",
        DirectionSense=sign,
        OffsetFromReferenceLine=offset,
        ForLayerSet=NS(
            MaterialLayers=[
                NS(LayerThickness=d, Material=NS(Name=name), is_a=lambda t: False)
                for name, d in zip(("Finish", "Gap", "Core"), depths, strict=True)
            ]
        ),
    )
    monkeypatch.setattr(material, "get_material", lambda obj: usage)
    basis = np.eye(4)
    basis[2, 3] = 3000
    frame = np.diag([1, axis, axis, 1])
    frame[2, 3] = 470 if axis < 0 else 0
    monkeypatch.setattr(placement, "get_local_placement", lambda p: basis)
    monkeypatch.setattr(placement, "get_axis2placement", lambda p: frame)
    return slab, usage, solid


@pytest.mark.parametrize(
    "axis,sense,offset,low",
    [
        (-1, "POSITIVE", 0, 3.12),
        (1, "POSITIVE", 0, 3.05),
        (1, "NEGATIVE", 470, 3.12),
        (-1, "NEGATIVE", 470, 3.05),
    ],
)
def test_reversed_axis_and_layer_direction(monkeypatch, axis, sense, offset, low):
    slab, _, _ = fake(monkeypatch, axis, sign=sense, offset=offset)
    result = ceiling.layer(slab, 0.001, ["Gap"], 3, 3.47)
    assert result["low_m"] == low and result["high_m"] == pytest.approx(low + 0.3)
    assert result["ordinal"] == 2 and result["axis_z"] == axis


@pytest.mark.parametrize(
    "kind",
    [
        "inclined",
        "usage",
        "offset",
        "direction",
        "total",
        "duplicate",
        "missing",
        "zero",
    ],
)
def test_reject_ambiguous_layers(monkeypatch, kind):
    slab, u, s = fake(monkeypatch, -1)
    layers = u.ForLayerSet.MaterialLayers
    match kind:
        case "inclined":
            s.ExtrudedDirection.DirectionRatios = (0.01, 0, 1)
        case "usage":
            u.LayerSetDirection = "AXIS2"
        case "offset":
            u.OffsetFromReferenceLine = 1
        case "direction":
            u.DirectionSense = "NEGATIVE"
        case "total":
            layers[1].LayerThickness -= 2
        case "duplicate":
            layers[0].Material.Name = "Gap"
        case "missing":
            layers[1].Material = None
        case "zero":
            layers[1].LayerThickness = 0
    with pytest.raises(ValueError):
        ceiling.layer(slab, 0.001, ["Gap"], 3, 3.47)


def panel(start, end, low, high):
    p = sh.box(start, 0, end, 3)
    return (
        str(start),
        [
            dict(role="body", p=p, low=2.6, high=3.3),
            dict(role="soffit", p=p, z=2.6),
            dict(role="floor", p=p, z=3.3),
        ],
        dict(low_m=low, high_m=high),
    )


ROOM = dict(wkt=sh.box(0, 0, 4, 3).wkt, z=0, h=2.6)


def test_adjacent_slabs_use_intersection_of_intervals():
    parts = [panel(0, 1, 2.72, 3.2), panel(1, 4, 2.66, 3.03)]
    r = ceiling.match(ROOM, parts)
    assert (r["low_m"], r["high_m"]) == (2.72, 3.03)
    assert [p["area_m2"] for p in r["pieces"]] == [3, 9]
    assert ceiling.match(ROOM, parts[::-1]) == r


@pytest.mark.parametrize(
    "defect", ["step", "missing", "overlap", "pierced", "offset", "layer", "open"]
)
def test_partial_or_ambiguous_slabs_hold(defect):
    a = panel(0, 2, 2.66, 3.00)
    b = panel(2, 4, 2.72, 3.16)
    match defect:
        case "step":
            b[1][1]["z"] += 0.1
        case "missing":
            b = panel(2.1, 4, 2.72, 3.16)
        case "overlap":
            b = panel(1.9, 4, 2.72, 3.16)
        case "pierced":
            b[1][1]["p"] = b[1][1]["p"].difference(sh.box(2.1, 1, 2.2, 1.3))
        case "offset":
            b[2]["low_m"] = 3.01
        case "layer":
            b[2]["reason"] = "Inconsistent"
        case "open":
            b[1].pop()
    with pytest.raises(ValueError):
        ceiling.match(ROOM, [a, b])


def case(name="FDXM35F9", h=2.6):
    room = dict(id="r", z=3.0, h=h, key="Z006", zone_key="Z002")
    row = dict(key=room["key"], indoor=name)
    item = dict(
        uid="native",
        mark="U006",
        selection=name + " / outdoor",
        xyz=[3, 1, 3 + h - 0.22],
    )
    system = dict(nodes={"U006": dict(size=[1, 1, 0.44], xyz=item["xyz"].copy())})
    return [room], [row], system, dict(items={"U006": item})


def test_separate_bound_estimate_and_layer_trial():
    b = brief()
    m = source(b)
    rooms, rows, a, r = case()
    saved = deepcopy((m, b, rooms, rows, a, r))
    plan = dict(indoor_height=height.study(m, b, rooms, rows))
    result = height.validate(plan, m, b, rooms, rows, a, r)
    assert result == plan["indoor_height"]
    assert result["source"]["page"] == 21
    assert not result["field_verified"] and not result["construction_approved"]
    q = result["circuits"]["Z006"]
    assert q["unit"] == "U006" and q["zone"] == "Z002"
    assert (q["axis_mm"], q["envelope_mm"], q["centred_base_mm"]) == (2380, 2160, 2280)
    assert (q["status"], q["margin_mm"]) == ("fail", -120)
    assert q["alternative"]["gap_margin_mm"] == -62
    assert q["alternative"]["remaining_mm"] == 178
    assert height.failed(plan) == ["Z006"] and "HOLD" in height.notice(plan, rooms)
    assert "HOLD" not in height.notice(plan, [dict(key="Z002")])
    assert saved == (m, b, rooms, rows, a, r)


@pytest.mark.parametrize(
    "defect",
    ["elevation", "equipment", "mark", "study", "claim", "source", "count", "tamper"],
)
def test_reopen_or_claim_tampering(defect):
    b = brief()
    m = source(b)
    rooms, rows, a, r = case()
    plan = dict(indoor_height=height.study(m, b, rooms, rows))
    item = r["items"]["U006"]
    match defect:
        case "elevation":
            item["xyz"][2] += 0.01
        case "equipment":
            item["selection"] = "FDXM25F9 / outdoor"
        case "mark":
            item["mark"] = "U002"
        case "study":
            b["ifc"]["ceiling_study"]["reserved_m"].clear()
        case "claim":
            m["ceiling_screen"]["field_verified"] = True
        case "source":
            m["ifc_sha256"] = "changed"
        case "count":
            rows.append(rows[0])
        case "tamper":
            plan["indoor_height"]["circuits"]["Z006"]["status"] = "pass"
    with pytest.raises(ValueError):
        height.validate(plan, m, b, rooms, rows, a, r)


@pytest.mark.parametrize(
    "h,product,expected",
    [
        (2.719, "FDXM60F9", "fail"),
        (2.72, "FDXM25F9", "review"),
        (3.3, "FDXM50F9", "review"),
        (2.48, "unspecified", "review"),
    ],
)
def test_no_approval_from_clearance_alone(h, product, expected):
    rooms, rows, a, r = case(product, h)
    record = height.validate({}, {}, {}, rooms, rows, a, r)
    assert record["status"] == expected
    assert not record["construction_approved"]


def test_missing_layer_retains_failed_location():
    b = brief()
    m = source(b)
    m["ceiling_screen"].update(rooms={}, reason="No coverage")
    study = height.validate({}, m, b, *case())
    assert study["status"] == "fail"
    assert study["circuits"]["Z006"]["alternative"]["reason"] == "No coverage"


def test_report_rejects_stale_rows_and_cautions():
    b = brief()
    rooms, rows, _, _ = case()
    for i in range(7, 16):
        rooms.append(dict(rooms[0], key=f"Z{i:03}"))
        rows.append(dict(rows[0], key=f"Z{i:03}"))
    doc = height.study(source(b), b, rooms, rows)
    parts = [height.summary(doc)]
    height.pages(
        doc,
        lambda a, b: parts.extend([a, b]),
        lambda y, x, v, *a: parts.append(" ".join(v)),
        lambda x, y, t, *a: parts.append(t),
        0,
        1,
    )
    text = " ".join(parts)
    height.verify_report(text, doc)
    for value in (
        "2500",
        height.DATUM,
        height.BOUND,
        height.SENSITIVITY,
        "2380.0",
        "U006",
        "178.0",
        "-62.0",
        "FAIL",
        height.NOTE,
        height.SCOPE,
    ):
        with pytest.raises(ValueError):
            height.verify_report(text.replace(value, "", 1), doc)


def test_handoff_restores_native_height_evidence_without_altering_sql(monkeypatch):
    from bsa.split_system import revision

    study = height.validate({}, {}, {}, *case())
    current = dict(
        plan={"indoor_height": study},
        annual={"base": {}},
        info={"distribution": {}, "indoor_height": study},
        service={"rooms": {}},
        native={},
        brief={},
    )

    def check(previous, plan, native, service, annual, brief):
        return revision.open_evidence(service, annual)

    monkeypatch.setattr(revision, "compare", check)
    expected = revision.open_evidence(current["service"], current["info"])
    assert expected[0].startswith("Indoor unit")
    revision.verify_pair({}, current, expected)
    assert current["annual"] == {"base": {}}
    with pytest.raises(ValueError, match="Replayed split revision"):
        revision.verify_pair({}, current, expected[1:])
    del current["info"]["indoor_height"]
    with pytest.raises(ValueError, match="Missing indoor height"):
        revision.verify_pair({}, current, expected)


@pytest.mark.parametrize(
    "fault", ["datum", "record", "uid", "text", "message", "port", "ceiling"]
)
def test_external_reader_finds_stale_or_contradictory_evidence(fault, monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks/independent-hvac")
    )
    import check_indoor_height as reader

    b = brief()
    record = height.validate({}, source(b), b, *case())["circuits"]["Z006"]
    native = dict(
        mark="U006",
        comment="FDXM35F9 / outdoor",
        pinned=False,
        grouped=False,
        origin_m=[3, 1, 5.38],
        unique_id="element",
        connectors=[
            dict(
                domain="DomainHvac",
                direction=way,
                physically_connected=True,
                origin_m=[3, 1, 5.38],
            )
            for way in ("In", "Out")
        ],
    )
    room = dict(floor_m=3.0, ceiling_m=5.6, trial=deepcopy(record["alternative"]))
    body = " ".join(
        (" ".join(height._fields(record)) + " " + height._line(record)).split()
    )
    topic = ("element", height.reason(record))

    def inspect():
        return reader.circuit(native, "Z002", room, record, body, topic)

    assert inspect() == "FAIL"
    match fault:
        case "datum":
            room["floor_m"] += 0.1
        case "record":
            record["margin_mm"] += 120
        case "uid":
            topic = ("a different one", topic[1])
        case "text":
            body = body.replace("178.0", "328.0")
        case "message":
            topic = (topic[0], topic[1].replace("2380", "2580"))
        case "port":
            native["connectors"][0]["origin_m"][2] -= 0.03
        case "ceiling":
            room["trial"]["reserve_mm"] = 0
    with pytest.raises(ValueError):
        inspect()
