"""Partition outlet coverage, never the room programme or thermal envelope."""

from copy import deepcopy

import pytest
import shapely as sh
from shapely.affinity import rotate

from bsa.roomair import capacity, design, program
from bsa.split_system import parallel as par, rating


def fixture():
    room = dict(
        key="Z001",
        id="hall",
        wkt=sh.box(0, 0, 10, 5).wkt,
        net_area_m2=50,
        glass_m2=4,
        facade_m=5,
        base=False,
        roof=False,
        h=3,
        floor="L1",
    )
    brief = dict(
        ifc=dict(scope={"selected": True}),
        split=dict(
            parallel_service=dict(
                basis="assumption", source="Fixture", max_units_per_room=3
            ),
            all_storeys=True,
            whole_window=True,
            setout_tolerance_m=0.02,
            low_tap_reach=True,
            low_fan_network=True,
        ),
        loads=dict(
            margin=1.1,
            wall=0.5,
            glass=1.8,
            base=1,
            roof=1,
            ach=0.1,
            rho=1.2,
            cp=1006,
            hot_c=34,
            cool_c=24,
            heat_c=21,
            cold_c=4,
            internal_w_m2=38,
            solar_glass_w_m2=110,
            latent_w_m2=9,
            latent_heat=2450000,
            delta_w=0.003,
        ),
        simulation=dict(fan_internal_pa=58, fan_efficiency=0.44),
        references=dict(units_sha256=rating.UK),
        devices=[["FDXM25F9", "RXM25R9", 2350, 1810, 3200, 145, 30, 750, 254]],
    )
    rows = []
    for part in par.circuits(room, 2, ["Z001", "Z002"]):
        scene = {}
        par.bind(scene, part["zone"], part, brief)
        device = design.choose(scene["circuit_duty"], brief)
        rows.append(
            dict(
                key=part["zone"]["key"],
                zone_key=room["key"],
                room=room["id"],
                circuit_count=2,
                indoor=device[0],
                outdoor=device[1],
                external_pa=23.6,
                balanced_pa=30.04,
                q_lps=145,
                **scene["circuit_duty"],
            )
        )
    return room, rows, brief


def test_conserve_load_and_flow_without_mutating_catalogue():
    room, rows, b = fixture()
    prior = deepcopy(b)
    duty = design.duty(room, b)
    with pytest.raises(ValueError, match="No paired"):
        design.choose(duty, b)
    levels = [dict(id="L1", rooms=[room])]
    parts = par.mapping([room], b, rows)
    display, regions = par.mechanical(levels, dict(circuit_map=parts))
    assert len(levels[0]["rooms"]) == 1 and len(display[0]["rooms"]) == 2
    assert sum(r["net_area_m2"] for r in regions) == 50
    full, sim = par.thermal([room], rows, b)
    assert len(full) == 1 and full[0]["q_lps"] == 290
    assert sim["devices"][0][2:7] == [4700, 3620, 6400, 290, 30]
    assert full[0]["balanced_pa"] == 30.04
    for k in capacity.DUTIES:
        assert full[0][k] == duty[k] == sum(r[k] for r in rows)
    pair = rating.estimate(rows[:1], b)["rooms"]["Z001"]
    combined = rating.estimate(full, sim)["rooms"]["Z001"]
    assert combined["circuits"] == ["Z001", "Z002"]
    for k in ("net_w", "net_sensible_w", "fan_heat_w", "flow_lps", "gross_w"):
        assert combined[k] == pytest.approx(2 * pair[k])
    assert combined["gross_shr"] == pair["gross_shr"]
    assert b == prior
    body = " ".join(next(par.schedule(rows)))
    par.verify_report(body, rows)
    with pytest.raises(ValueError, match="allocation"):
        par.verify_report(body.replace("290", "145"), rows)
    assert "in Z001" in program.label("Z002", {}, "Z001")


@pytest.mark.parametrize(
    "field,value",
    [
        ("key", "Z008"),
        ("zone_key", "Z004"),
        ("room", "other"),
        ("q_lps", 0),
        ("balanced_pa", 30.27),
        ("indoor", "Other"),
        ("outdoor", "Other"),
        ("circuit_count", 3),
        ("program", {"people": 7}),
        ("latent_w", 100),
        ("sensible_w", 9999),
    ],
)
def test_reject_mixed_incomplete_and_stale_circuits(field, value):
    room, rows, b = fixture()
    rows[-1][field] = value
    with pytest.raises(ValueError):
        par.thermal([room], rows, b)


@pytest.mark.parametrize("value", [True, 1, 9, 2.3, "2"])
def test_reject_invalid_source_policy(value):
    _, _, b = fixture()
    b["split"]["parallel_service"]["max_units_per_room"] = value
    with pytest.raises(ValueError, match="source"):
        par.policy(b)


def test_reject_unreviewed_receivers_and_low_flow():
    assert par.policy({}) is None
    for key in (
        "whole_window",
        "all_storeys",
        "setout_tolerance_m",
        "low_tap_reach",
        "low_fan_network",
    ):
        _, _, b = fixture()
        b["split"][key] = False
        with pytest.raises(ValueError):
            par.policy(b)


@pytest.mark.parametrize("n", [2, 3, 5, 8])
def test_rotated_tapered_room_keeps_area_and_enclosure(n):
    p = rotate(sh.Polygon([(0, 0), (15, 0), (12, 5), (0, 5)]), -49)
    pieces = par.sectors(dict(key="Z255", wkt=p.wkt), n)
    assert max(abs(t.area * n - p.area) for t in pieces) < 1e-7
    assert sh.union_all(pieces).symmetric_difference(p).area < 1e-7


def test_reject_disconnected_strips():
    p = sh.box(0, 0, 14, 5).difference(sh.box(2, 1, 15, 4))
    with pytest.raises(ValueError, match="disconnected"):
        par.sectors(dict(key="Z003", wkt=p.wkt), 2)


def test_keep_rooms_together_across_plans_and_sections():
    from bsa.split_system import sheet_sets

    circuits = [
        dict(
            key=f"Z{i + 1:03d}",
            zone_key=f"Z{g:03d}",
            wkt=sh.box(i * 2, 0, i * 2 + 2, 2).wkt,
        )
        for i, g in enumerate((1, 2, 3, 4, 1, 2, 3))
    ]
    pages = sheet_sets.paginate([dict(id="First", rooms=circuits)])
    assert sorted(len(p["rooms"]) for p in pages) == [3, 4]
    assert sum(len({r["zone_key"] for r in page["rooms"]}) for page in pages) == 4
    assert "circuits" in sheet_sets.title(pages[0])


def test_modified_count_keeps_previous_duty_and_marks():
    room, rows, b = fixture()
    old = [dict(key="Z001", room="hall", cooling_w=1600)]
    prior = par.previous([room], [dict(key="Z001")], old, {"Z001": {"slot": {}}}, {}, b)
    choices = [dict(key=t["key"], zone_key="Z001") for t in rows]
    plan = dict(rooms=rows, choices=choices, floors={"F": dict(minimum_replacements=2)})
    change = par.changes(prior, plan, "a" * 64)
    r = change["rooms"]["Z001"]
    assert r["before_keys"] == ["Z001"] and r["after_keys"] == ["Z001", "Z002"]
    assert r["before_cooling_w"] == 1600
    assert r["after_cooling_w"] == design.duty(room, b)["cooling_w"]
    assert change["circuits"]["Z002"]["added"] and not r["retained"]
    plan["floors"]["F"]["minimum_replacements"] = 1
    with pytest.raises(ValueError, match="Unreconciled"):
        par.changes(prior, plan, "a" * 64)
    routes = {r["key"]: dict(slot={}) for r in rows}
    prior = par.previous([room], choices, rows, routes, b, b)
    single = dict(
        rooms=[dict(old[0], zone_key="Z001")],
        choices=choices[:1],
        floors=plan["floors"],
    )
    r = par.changes(prior, single, "a" * 64)["rooms"]["Z001"]
    assert r["before_keys"] == ["Z001", "Z002"] and r["after_keys"] == ["Z001"]
    assert not r["retained"] and r["after_cooling_w"] == 1600


def test_sum_flows_and_lengths_but_minimum_fall():
    from bsa.split_system import revision

    units = {}
    for k, d in (("Z001", 3), ("Z002", 5)):
        units[k] = dict(
            zone_key="Z001",
            outdoor="OD",
            outdoor_xyz=[0, d, 3],
            air=dict(target_lps=145, dirty_lps=140),
            refrigerant=dict(liquid_m=d + 1, gas_m=d + 1),
            condensate=dict(plan_m=d, fall_mm=d * 12),
        )
    result = revision.room_total(dict(rooms=units), list(units), "Z001")
    assert result["air"]["target_lps"] == 290
    assert result["refrigerant"]["liquid_m"] == 10
    assert result["condensate"] == dict(plan_m=8, fall_mm=36)
    units["Z002"]["zone_key"] = "Z002"
    with pytest.raises(ValueError, match="membership"):
        revision.room_total(dict(rooms=units), list(units), "Z001")


def test_reopen_duty_cells_tied_to_native_equipment_and_parent(tmp_path):
    import ezdxf
    from bsa.roomair import sheet

    path = tmp_path / "reopened.dxf"
    doc = ezdxf.new()
    cells = {}
    items = dict(U020=dict(selection="ABC / DEF", xyz=[0, 2, 2.45]))
    for sign, tag, layer in ((1, "S020", "H-SUPPLY"), (-1, "R020", "H-RETURN")):
        doc.layers.add(layer)
        items[tag] = dict(xyz=[sign, 2, 2.45], airflow=522)
        items["B" + tag] = dict(
            mm=254,
            m=0.3,
            ports=[dict(mm=254, xyz=[sign * x, 2, 2.45]) for x in (0.45, 0.75)],
        )
        for left, right, half in ((750, 1250, 250), (450, 750, 127)):
            outline = doc.modelspace().add_lwpolyline(
                [
                    (sign * x, 2000 + y)
                    for x, y in (
                        (left, half),
                        (right, half),
                        (right, -half),
                        (left, -half),
                    )
                ],
                close=True,
                dxfattribs=dict(layer=layer),
            )
    for y, xs, values in (
        (
            508,
            [524, 607, 633, 660, 689, 737, 758, 791],
            ["Z020", "21.1", "2023", "1180", "ABC", "145", "254", "23.0"],
        ),
        (
            306,
            [524, 549, 581, 617, 654, 691, 726, 759],
            ["Z020", "3.15", "3.35", "98.2%", "1000", "2000", "+2.450", "93.2%"],
        ),
    ):
        for x, text in zip(xs, values, strict=True):
            cells[x] = doc.modelspace().add_text(
                text, dxfattribs={"insert": (2 * x, 2 * y)}
            )

    def check():
        doc.saveas(path)
        sheet.verify_duty(
            path,
            dict(scale=2, window=[0, 0], number="M-009"),
            dict(rooms=[dict(key="Z020", zone_key="Z003", net_area_m2=21.1)]),
            [
                dict(
                    key="Z020",
                    cooling_w=2023.2,
                    heating_w=1179.8,
                    external_pa=23.01,
                    t50_m=3.15,
                    max_distance_m=3.35,
                    coverage=0.982,
                )
            ],
            items,
            dict(base=dict(zones={"Z003": dict(comfort=dict(fraction=0.932))})),
        )

    check()
    for col in (737, 633, 689, 758, 654, 759):
        before = cells[col].dxf.text
        cells[col].dxf.text = "0"
        with pytest.raises(ValueError, match="M-009"):
            check()
        cells[col].dxf.text = before
    outline.translate(1, 0, 0)
    with pytest.raises(ValueError, match="M-009 BR020"):
        check()


def test_replay_compares_each_alternative_and_meter_delta(monkeypatch):
    from bsa.roomair import annual

    modes = []
    monkeypatch.setattr(annual, "replay_base", lambda *a, mode: modes.append(mode))
    report = dict(
        reference=dict(total_kwh=87),
        base=dict(total_kwh=104),
        alternative=dict(total_kwh=92),
        control_change_kwh=17,
        change_kwh=-12,
    )
    annual.replay_comparisons(None, [], [], {}, report)
    assert modes == ["alternative", "reference"]
    report["reference"]["total_kwh"] += 10
    with pytest.raises(ValueError, match="electrical"):
        annual.replay_comparisons(None, [], [], {}, report)
