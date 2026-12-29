"""Independent checks of section geometry, editable dimensions and linked A3 sheets."""

from dataclasses import replace
from math import dist

import ezdxf
import pytest
from bsa.dwelling_sheets import LAYERS, Room, navigation, section, selection
from bsa.readback.codec import load_json
from bsa.sheet_templates import Register, binding
from bsa.sheet_templates.canvas import dimension_text
from bsa.sheet_templates.pdf import render
from bsa.source_refs import file_hash

from bsa import drawing_document, plan_files, work_area, workspace
from bsa.roomair import installation
from bsa.roomair.optimization import planning
from bsa.roomair.projection import audit, storeys

pytest.importorskip("reportlab")
pypdf = pytest.importorskip("pypdf")


@pytest.mark.parametrize("cool,heat,labels", [
    (24.75, 22.25, ("24.75", "22.25")),
    (24, 23, ("24.0", "23.0")),
    (24.5, 22.8, ("24.5", "22.8")),
])
def test_selection_preserves_control_commands_and_original_whole_degree_format(cool, heat, labels):
    from types import SimpleNamespace

    values = dict(required_cooling_w=1300, rated_cooling_w=2400, required_heating_w=1200, rated_heating_w=3300,
                  capacity_pass=True, cool_c=cool, heat_c=heat, cooling_thermal_kwh=760, heating_thermal_kwh=1140)
    assert selection.duty(SimpleNamespace(zone="Z001", performance=values))[6:8] == labels


@pytest.fixture
def room():
    model = load_json(workspace.ROOT / "examples/optimization/dwelling.json")
    brief = load_json(workspace.ROOT / "benchmarks/roomair/brief.json")
    _, plan = planning.plan(model, brief, 0)
    (level,) = storeys(model, brief, plan, frame="enu")
    paths = audit.check(level, level.model, brief)
    mounting = installation.check(level, level.model, paths, brief)
    circuit = paths["circuits"][0]
    space = next(s for s in level.model.spaces if s.uid == circuit["room"])
    return Room(
        dict(use="BEDROOM"),
        circuit,
        mounting["units"][circuit["zone"]],
        space.loops_m,
        Register("M-101", level="FLOOR 1", hold="mounting_height"),
        (3,),
        ("A1",),
        "M-301",
        "test-model",
        True,
        False,
    )


@pytest.fixture
def area(monkeypatch):
    with work_area.scratch() as d:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(d))
        yield d


def test_true_lengths_survive_editable_dxf_and_rounded_vector_proof(room, area):
    spec, bar = section.compose(room)
    expected = [e for e in spec["entities"] if e["kind"] == "dimension"]
    assert len(expected) == 6
    assert expected[-1]["classification"] == "assumed"
    assert expected[-1]["source"] == room.checks["supply"]["source"]
    assert dimension_text(expected[-1]) == "2280"
    assert dimension_text(expected[-2]) == "2160"
    assert dimension_text(expected[-3]) == "1720"
    assert all(e["decimals"] == 0 for e in expected)
    assert dist(expected[0]["p1"], expected[0]["p2"]) == pytest.approx(1000 * room.view["chord_m"])
    for replay in (False, True):
        plan_files.draw(area, "section", spec, bar, [], replay, layers=LAYERS)
    document = ezdxf.readfile(area / "section.dxf")
    text = pypdf.PdfReader(area / "section.pdf").pages[0].extract_text()
    assert "MOUNTING HEIGHT" in text and "NOT FOR CONSTRUCTION" in text
    for e, d in zip(expected, document.modelspace().query("DIMENSION"), strict=True):
        assert d.get_measurement() == pytest.approx(dist(e["p1"], e["p2"]))
        assert [t.dxf.text for t in d.virtual_entities() if t.dxftype() == "MTEXT"] == [dimension_text(e)]
        assert dimension_text(e) in text
    changed = document.blocks.get(document.modelspace().query("DIMENSION")[0].dxf.geometry)
    changed.query("MTEXT")[0].text = "9999"
    document.saveas(area / "section.dxf")
    with pytest.raises(ValueError, match="dimension graphics"):
        plan_files.draw(area, "section", spec, bar, [], True, layers=LAYERS)
    expected[0]["decimals"] = 1
    with pytest.raises(ValueError, match="PDF differs"):
        plan_files.draw(area, "section", spec, bar, [], True, layers=LAYERS)
    for value in (True, False, 1.5, 3, -1, "0"):
        expected[0]["decimals"] = value
        with pytest.raises(ValueError, match="decimals"):
            drawing_document.validate(spec)


def test_unknown_products_remain_open_and_host_disagreement_prints(room, area):
    m = room.installation["mounting"]
    values = dict(
        room.installation,
        casing=None,
        diffuser=None,
        fan=None,
        mounting={k: m[k] for k in ("unit", "axis_mm", "envelope_mm")},
    )
    uncertain = replace(room, installation=values, disagreement=True)
    spec, bar = section.compose(uncertain)
    assert not any(e["layer"] == "M-NODE" for e in spec["entities"])
    plan_files.draw(area, "u", spec, bar, [], False, layers=LAYERS)
    text = pypdf.PdfReader(area / "u.pdf").pages[0].extract_text()
    assert "HOST CHECKS DIFFER" in text
    assert "CHECK MANUFACTURER" in text and "CHECK TERMINAL" in text
    assert "2500 MIN." not in text and "2.85" not in text


def test_pdf_replay_protects_internal_destinations_and_printed_content(room, area):
    pages = []
    for i in range(3):
        number = f"M-{i + 301}"
        path = area / (number + ".pdf")
        spec, _ = section.compose(replace(room, section_no=number))
        path.write_bytes(render(spec, LAYERS))
        pages.append((number, path))
    correct = binding.Jump(0, 1, (9, 10, 31, 21))
    wrong = replace(correct, target=2)
    saved = area / "combined.pdf"
    saved.write_bytes(binding.join("Review", pages, [correct]))
    binding.inspect(saved, pages, [correct])
    with pytest.raises(ValueError, match="reference"):
        binding.inspect(saved, pages, [wrong])
    with pytest.raises(ValueError, match="link count"):
        binding.inspect(saved, pages)
    with pytest.raises(ValueError, match="bookmark"):
        binding.inspect(saved, pages[::-1], [correct])
    with pytest.raises(ValueError, match="outside"):
        binding.join("Review", pages, [replace(correct, area=(-1, 0, 25, 25))])
    with pytest.raises(ValueError, match="reference"):
        binding.join("Review", pages, [replace(correct, target=3)])
    entries = [(name, p.name, file_hash(p)) for name, p in pages]
    entries[-1] = (*entries[-1][:2], "old")
    with pytest.raises(ValueError, match="changed during"):
        plan_files.bind(area, "Review", entries, False, links=[correct])


def test_second_schedule_sheet_uses_its_own_header_and_detail(room):
    rows = [replace(room, section_no=f"M-{i + 301}") for i in range(9)]
    refs = {
        ("M-001", 1): 0,
        ("M-001", 2): 1,
        ("M-002", 1): 2,
        ("M-002", 2): 3,
        ("M-101", 1): 4,
        ("M-101", 3): 6,
    }
    refs.update({(r.section_no, 1): 7 + i for i, r in enumerate(rows)})
    summary = dict(metrics=dict(awake_discomfort_h=0), awake_room_hours=1)
    jumps = list(navigation.links(rows, refs, summary))
    assert len(jumps) == 81
    assert {j.target for j in jumps if j.page == 1} == {3, 6, 15}
    assert {j.target for j in jumps if j.page == 15} == {1, 3, 4, 6}
    assert jumps[0].area == jumps[-9].area
