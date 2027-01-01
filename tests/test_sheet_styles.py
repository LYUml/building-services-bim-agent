"""Style selection changes presentation only. Both saved representations must replay."""

from dataclasses import replace
import json

import pytest

from bsa import plan_review, workspace
from bsa.sheet_templates import Register
from bsa.sheet_templates.styles import DEFAULT, catalogue, resolve

SOURCE = workspace.ROOT / "examples/model-readback"
BASE = json.loads((SOURCE / "sheet.json").read_bytes())


@pytest.mark.parametrize("name", ["", None, True, {}, "HK", "../hk", "unknown"])
def test_bad_style_is_not_a_default_or_a_file(name):
    with pytest.raises(ValueError):
        Register.parse(dict(BASE, sheet_style=name), BASE["frame"])


def test_a3_configuration_is_closed_and_checked():
    assert resolve(Register.parse(BASE, BASE["frame"]).sheet_style) is DEFAULT
    schema = json.loads((workspace.ROOT / "contracts/plan-sheet-v1.json").read_bytes())
    assert set(schema["properties"]["sheet_style"]["enum"]) == set(catalogue())
    for edit in (dict(sizes_mm=(2, 3.5, 2.5)), dict(project_mm=12), dict(warning_mm=False),
                 dict(scale_heading="APPROVED"), dict(reference=""), dict(sizes_mm=(2, 3.5))):
        with pytest.raises(ValueError):
            replace(catalogue()["hk"], **edit)
    with pytest.raises(TypeError):
        catalogue()["hk"] = DEFAULT


def test_real_book_switch_and_replay(tmp_path, monkeypatch):
    ezdxf = pytest.importorskip("ezdxf")
    pypdf = pytest.importorskip("pypdf")
    pytest.importorskip("shapely")
    pytest.importorskip("reportlab")
    jsonschema = pytest.importorskip("jsonschema")
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    source = SOURCE / "model.json"
    sheet = tmp_path / "register.json"
    options = dict(adapter="exchange", frame=BASE["frame"], sheet=sheet, details=True,
                   brief=SOURCE / "duties.json", context=SOURCE / "floor-context.json")
    schema = json.loads((workspace.ROOT / "contracts/plan-sheet-v1.json").read_bytes())
    for key, setting, text, height in (("default", {}, "SCALE", 4), ("hk", {"sheet_style": "hk"}, "PLOT SCALE", 5)):
        data = dict(BASE, **setting, hold="installation")
        jsonschema.validate(data, schema)
        sheet.write_text(json.dumps(data), encoding="utf8")
        out = tmp_path / key
        result = plan_review.run(source, out, **options)
        assert not result["construction_issue"]
        assert plan_review.verify(source, out, **options)["replayed"]
        schedule = json.loads((out / "schedule.json").read_bytes())
        register = schedule["sheet"]
        if setting:
            evidence = schedule["style_evidence"]
            assert evidence["name"] == "hk" and "CSWP" in evidence["reference"]
            assert len(bytes.fromhex(evidence["sha256"])) == 32
        else:
            assert "style_evidence" not in schedule
        assert {k: v for k, v in register.items() if k == "sheet_style"} == setting
        pdf = pypdf.PdfReader(out / "drawings.pdf")
        assert len(pdf.pages) == 3
        for page, stem in zip(pdf.pages, ("plan", "schedule-02", "detail-03"), strict=True):
            labels = page.extract_text()
            assert text in labels and "INSTALLATION ON HOLD" in labels and "NOT FOR CONSTRUCTION" in labels
            assert ("PLOT SCALE" in labels) == bool(setting)
            cad = ezdxf.readfile(out / (stem + ".dxf"))
            words = [e.dxf.text for e in cad.modelspace().query("TEXT")]
            assert text in words
            spec = json.loads((out / (stem + ".json")).read_bytes())
            scale = next(e["height"] / 2 for e in spec["entities"] if e.get("text") == text)
            assert any(e.get("text") == data["drawing_no"] and e["height"] == height * scale
                       for e in spec["entities"])
    for name in ("duct-inlets.csv", "terminal-points.csv", "detail-03-index.json"):
        assert (tmp_path / "default" / name).read_bytes() == (tmp_path / "hk" / name).read_bytes()
    with pytest.raises(ValueError):
        plan_review.verify(source, tmp_path / "default", **options)
    schedule["style_evidence"]["sha256"] = "0" * 64
    (tmp_path / "hk" / "schedule.json").write_text(json.dumps(schedule), encoding="utf-8")
    with pytest.raises(ValueError):
        plan_review.verify(source, tmp_path / "hk", **options)
