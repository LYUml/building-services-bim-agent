"""The native system diagram must follow connected marks after reopening."""

from copy import deepcopy
import pytest

from bsa import drawing_document
from bsa.split_system import air_paths, schematic


def insert(items, marks, q):
    for i, mark in enumerate(marks):
        kind = (
            "Mechanical Equipment"
            if i == 2
            else "Ducts"
            if i in (1, 3)
            else "Air Terminals"
        )
        items[mark] = dict(
            mark=mark,
            category=kind,
            uid="id-" + mark,
            selection="Indoor / Outdoor",
            ports=[],
            displayed_flow=dict(m3h=q * 3.6),
            mm=125,
        )
        if i:
            for key, peer, direction in [
                (marks[i - 1], mark, "Out"),
                (mark, marks[i - 1], "In"),
            ]:
                items[key]["ports"].append(
                    dict(
                        owners=[peer],
                        connected=True,
                        flow=q * 3.6,
                        direction=direction,
                        xyz=[i, 0, 0],
                        mm=125,
                    )
                )


def setup_room(count=2, ventilation=True):
    m = dict(
        building="Lab",
        ifc_sha256="b" * 64,
        source="Test",
        credit="Test",
        ifc_rooms={"A": dict(number="N7")},
    )
    service = dict(rooms={})
    air = {}
    pipe = {}
    rooms = []
    for n in range(count):
        j = f"{11 + n:03d}"
        k = "Z" + j
        rooms.append(dict(key=k, id="A", zone_key="Z011"))
        insert(air, [s + j for s in ("R", "BR", "U", "BS", "S")], 80)
        pipe["U" + j] = dict(uid="id-U" + j)
        for kind in "LGC":
            pipe[kind + j] = dict(
                ports=[
                    dict(owners=[mark + j], connected=True)
                    for mark in ["U", "T" if kind == "C" else "O"]
                ],
                m=2,
                od_mm=26,
                nominal_mm=20,
            )
        service["rooms"][k] = dict(
            zone_key="Z011",
            air=dict(balanced_lps=80, fan_pa=31, trim_pa=4, dirty_lps=76),
            condensate=dict(fall_mm=24, slope=0.012),
        )
    if ventilation:
        circuits = {}
        for code in ["S", "X"]:
            mark = "V" + code + "011"
            hood = ("OA" if code == "S" else "EA") + mark
            path = [hood, "D" + hood, "F" + mark, "B" + mark, mark]
            insert(air, path if code == "S" else path[::-1], 23)
            circuits[mark] = dict(
                entry=dict(
                    code=code, terminal=mark, hood=hood, fan="F" + mark, zone="Z011"
                ),
                duty=dict(required_pa=100, loaded_pa=120),
                read_lps=23,
            )
        service.update(balanced_ventilation=dict(circuits=circuits))
    return (
        m,
        [dict(rooms=rooms)],
        service,
        dict(items=air, services=dict(items=pipe)),
        dict(base=dict(zones={"Z011": dict(program=dict(min_on_lps=23))})),
    )


def test_parallel_circuits_share_one_outdoor_pair_across_sheets():
    args = setup_room(8)
    docs, rows = schematic.sheets(*args)
    assert list(docs) == ["M-201", "M-202"] and len(rows) == 8
    assert len([r for r in rows if r["ventilation"]]) == 1
    assert rows[0]["ventilation"]["X"]["path"] == [
        "VX011",
        "BVX011",
        "FVX011",
        "DEAVX011",
        "EAVX011",
    ]
    assert rows[-1]["lead"] == "M-201"
    assert rows[0]["total_lps"] == 640 and rows[0]["ventilation"]["S"]["lps"] == 23
    for d in docs.values():
        drawing_document.author(drawing_document.validate(d))
    text = schematic.TITLE + " " + " ".join(" ".join(schematic.fields(r)) for r in rows)
    schematic.verify_report(text, rows)
    with pytest.raises(ValueError, match="register"):
        schematic.verify_report(text.replace("C012", "C093"), rows)


def test_separate_scope_has_no_inferred_outdoor_connection():
    args = setup_room(1, False)
    docs, rows = schematic.sheets(*args)
    assert not rows[0]["ventilation"]
    assert any(
        "Confirm the separate" in e.get("text", "") for e in docs["M-201"]["entities"]
    )


@pytest.mark.parametrize(
    "fault",
    [
        "zero",
        "reversed",
        "moved",
        "reciprocal",
        "disconnected",
        "cell",
        "diameter",
        "fan",
        "different_unit",
        "wrong_pipe",
        "unmapped",
        "outdoor",
        "lost",
        "zone",
        "copy",
    ],
)
def test_wrong_path_or_missing_evidence_blocks_schematic(fault):
    args = setup_room()
    _, levels, service, receipt, annual = args
    a = receipt["items"]
    p = receipt["services"]["items"]
    if fault == "zero":
        a["U011"]["ports"][0]["flow"] = 0
    elif fault == "reversed":
        a["BR011"]["ports"][0]["direction"] = "Out"
    elif fault == "moved":
        a["BS011"]["ports"][0]["xyz"][2] = 0.001
    elif fault == "reciprocal":
        a["S011"]["ports"][0]["owners"] = ["BS012"]
    elif fault == "disconnected":
        a["U012"]["ports"][0]["connected"] = False
    elif fault == "cell":
        a["S012"]["displayed_flow"]["m3h"] = 10
    elif fault == "diameter":
        a["BR012"]["mm"] = 90
    elif fault == "fan":
        service["balanced_ventilation"]["circuits"]["VS011"]["entry"]["fan"] = "FVX011"
    elif fault == "different_unit":
        p["U011"]["uid"] = "foreign"
    elif fault == "wrong_pipe":
        p["L011"]["ports"][1]["owners"] = ["O012"]
    elif fault == "unmapped":
        a["foreign"] = deepcopy(a["R011"])
    elif fault == "outdoor":
        annual["base"]["zones"]["Z011"]["program"]["min_on_lps"] = 20
    elif fault == "lost":
        service["balanced_ventilation"]["circuits"].pop("VS011")
    elif fault == "zone":
        levels[0]["rooms"][0]["id"] = "other"
    elif fault == "copy":
        levels[0]["rooms"] *= 2
    with pytest.raises(ValueError):
        air_paths.register(*args)


@pytest.mark.parametrize("fault", ["missing", "shift", "duplicate", "value"])
def test_native_export_half_step_keeps_position_and_exact_count(tmp_path, fault):
    import ezdxf
    from bsa.plant import bank_sheet

    doc = ezdxf.new()
    layer = {"layer": "H-NOTE"}
    layout = doc.modelspace()
    spec = dict(entities=[dict(kind="text", insert=[16, 472.875], text="Z001")])
    item = layout.add_text("Z001", dxfattribs=layer).set_placement(
        (16, 472.8749999999999)
    )
    export = tmp_path / "sheet.dxf"
    doc.saveas(export)
    assert bank_sheet.verify(spec, export) == 1
    if fault == "missing":
        layout.delete_entity(item)
    elif fault == "shift":
        item.set_placement((16, 472.876))
    elif fault == "duplicate":
        layout.add_text("Z001", dxfattribs=layer).set_placement((16, 472.875))
    else:
        item.dxf.text = "Z093"
    doc.saveas(export)
    with pytest.raises(ValueError, match="DWG text"):
        bank_sheet.verify(spec, export)


@pytest.mark.parametrize("fault", ["missing", "duplicate", "unknown", "extra", "gap"])
def test_plan_register_reconciles_schematic_membership(tmp_path, fault):
    from bsa.split_system import sheet_sets

    pages = [
        dict(sheet_part="Part 1", id="F", rooms=[dict(key="Z001"), dict(key="Z002")])
    ]
    marks = {"Z001": "M-201", "Z002": "M-201"}
    names = ["M-001", "M-501", "M-201"]
    if fault == "missing":
        names.pop()
    elif fault == "duplicate":
        names.append("M-201")
    elif fault == "unknown":
        marks["Z003"] = "M-201"
    elif fault == "extra":
        names.append("M-202")
    else:
        names[-1] = "M-202"
        marks = dict.fromkeys(marks, "M-202")
    manifest = dict(
        sheets=[dict(sheet=v) for v in names],
        system_schematics=marks,
        drawing_sets=sheet_sets.index(pages),
    )
    with pytest.raises(ValueError, match="schematic|duplicated"):
        sheet_sets.replay(tmp_path, manifest, pages)
