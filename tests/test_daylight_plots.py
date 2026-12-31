"""Independently check registered PDF/DXF plans against source sensors."""

import csv
from dataclasses import replace
from math import fsum

import pytest
from bsa.daylight_analysis import grid, sensitivity
from bsa.daylight_analysis.local_change import screen
from bsa.daylight_analysis.metrics import Field
from bsa.daylight_sheets import audit, bands
from bsa.moosas_light.session import Calculation
from bsa.readback.codec import dump_json, load_json

from bsa import daylight_plots, moosas_inputs, workspace

ezdxf = pytest.importorskip("ezdxf")
pypdf = pytest.importorskip("pypdf")
EX = workspace.ROOT / "examples/model-readback"
FRAME = "office-local"


def _fixture(shift):
    scenario = load_json(EX / "moosas-glazing.json")
    path = EX / ("glazed-office-shift.json" if shift else "glazed-office.json")
    selection = moosas_inputs.bind(path, scenario, frame=FRAME, epw=None, blender=None)
    room = selection.geometry
    areas = grid.cells(room, 0.78, 2)
    fine = grid.cells(room, 0.78, 2, refined=True)
    native = tuple(replace(p, area_m2=None, footprint=None) for p in areas)

    def data(points, reverse=False):
        values = []
        for i, p in enumerate(points):
            value = 215 + 8 * i
            if shift:
                value += (-100, 3, 157 if not reverse else -10, 55, 175 if not reverse else 168)[i % 5]
            values.append(value)
        return Field(points, tuple(values))

    fields = dict(
        native=data(native),
        native_checked=data(native),
        coarse=data(areas),
        coarse_checked=data(areas),
        refined=data(fine),
        refined_reverse=data(fine, True),
        outside=Field((grid.Sensor("EXT", (4.0, 3.0, 4.0)),), (15000.0,)),
    )
    assessment = sensitivity.assess(fields, load_json(EX / "daylight-review.json"), 15000)
    return Calculation(
        fields,
        {
            "assessment.json": assessment,
            "inputs.json": dict(scenario=scenario, geometry=room),
            "native.json": dict(workplane_above_floor_m=0.78),
            "optics.json": dict(
                geometry=dict(net_glass_m2=3.84), materials={"W-East": dict(visible_transmittance=0.7)}
            ),
        },
        {},
    )


def _parts(paired):
    reg = daylight_plots.register(EX / "daylight-sheet.json", FRAME)
    a = _fixture(False)
    options = dict(load_json(EX / "daylight-review.json"), coarse_spacing_m=2)
    results = {"baseline": a}
    pair = None
    files = {}
    if paired:
        b = _fixture(True)
        results["alternative"] = b
        pair = sensitivity.pair(a.fields, b.fields, a.report, b.report)
        pair["changed_windows"] = ["W-East"]
        files["change.csv"] = "b" * 64
    for key in results:
        files[key + "/readings.csv"] = "a" * 64
        files[key + "/assessment.json"] = "c" * 64
    return reg, results, options, pair, files


def test_plot_band_and_repeatability_boundaries():
    assert [
        screen(*args)
        for args in [(9, -9, 20), (10, 9, 1), (11, 11, 11), (13, -12, 1), (10, 10, 0), (-11, -13, 4)]
    ] == ["small", "order_sensitive", "order_sensitive", "order_sensitive", "gain", "loss"]
    assert [bands.select(x).key for x in (0, 99.9, 100, 1500)] == ["L0", "L0", "L1", "L7"]
    assert bands.select(-150, "loss").key == "M4" and bands.select(50, "order_sensitive").key == "X0"


def test_display_requires_explicit_north_and_frame(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    for i, args in enumerate((dict(north_clockwise_deg=15), dict(frame="other"), dict(hold="installation"))):
        p = tmp_path / f"register-{i}.json"
        dump_json(p, dict(load_json(EX / "daylight-sheet.json"), **args))
        with pytest.raises(ValueError):
            daylight_plots.register(p, FRAME)


@pytest.mark.parametrize("paired", [True, False])
def test_issue_reopen_and_check_each_point_and_all_page_destinations(tmp_path, paired):
    parts = _parts(paired)
    report = daylight_plots.issue(tmp_path, *parts, False)
    assert report["pages"] == (4 if paired else 2)
    assert report["links"] == report["pages"] * (report["pages"] - 1)
    assert daylight_plots.issue(tmp_path, *parts, True) == report
    with (tmp_path / "bands.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 48 * (report["pages"] - 1)
    pdf = pypdf.PdfReader(tmp_path / "drawings.pdf")
    assert len(pdf.pages) == report["pages"]
    ids = [p.indirect_reference.idnum for p in pdf.pages]
    for i, page in enumerate(pdf.pages):
        targets = [a.get_object()["/Dest"][0].idnum for a in page.annotations]
        assert sorted(targets) == sorted(ids[:i] + ids[i + 1 :])
        assert "HOLD" in page.extract_text()
    if paired:
        assert "Y +125.00" in pdf.pages[2].extract_text()
        assert {r["order_screen"] for r in rows[-48:]} == {"order_sensitive", "gain", "loss", "small"}
    for meta in report["sheets"][:-1]:
        doc = ezdxf.readfile(tmp_path / (meta["stem"] + ".dxf"))
        points = [e for e in doc.modelspace() if e.dxf.layer.startswith("E-POINT-")]
        assert len(points) == 48
        selected = [r for r in rows if r["drawing"] == meta["number"]]
        assert fsum(float(r["area_m2"]) for r in selected) == pytest.approx(48)
        for point, record in zip(points, selected, strict=True):
            assert point.dxf.layer == record["dxf_layer"]
            assert list(point.dxf.center)[:2] == pytest.approx(
                [float(record[a + "_m"]) * 1000 for a in ("x", "y")]
            )
    book = daylight_plots.layout(*parts)
    view = book.views[-2]
    p = points[0]
    layer = p.dxf.layer
    p.dxf.layer = "E-POINT-X"
    with pytest.raises(ValueError, match="band"):
        audit.inspect(book, view, doc)
    p.dxf.layer = layer
    p.dxf.center = (p.dxf.center.x + 1, p.dxf.center.y)
    with pytest.raises(ValueError, match="position"):
        audit.inspect(book, view, doc)
    with (tmp_path / "bands.csv").open("ab") as f:
        f.write(b"changed")
    with pytest.raises(ValueError, match="bands.csv"):
        daylight_plots.issue(tmp_path, *parts, True)


def test_replay_rejects_missing_extra_and_tampered_numbered_sheets(tmp_path):
    parts = _parts(False)
    report = daylight_plots.issue(tmp_path, *parts, False)
    (tmp_path / "review-notes.pdf").write_bytes(b"unrelated")
    assert daylight_plots.issue(tmp_path, *parts, True) == report
    for suffix in (".json", ".dxf", ".pdf"):
        sheet = tmp_path / ("sheet-01" + suffix)
        extra = tmp_path / ("sheet-99" + suffix)
        sheet.rename(extra)
        with pytest.raises(ValueError, match="Missing or external"):
            daylight_plots.issue(tmp_path, *parts, True)
        sheet.write_bytes(extra.read_bytes())
        with pytest.raises(ValueError, match="Unexpected.*sheet-99"):
            daylight_plots.issue(tmp_path, *parts, True)
        extra.unlink()
    with (tmp_path / "sheet-01.pdf").open("ab") as stream:
        stream.write(b"changed")
    with pytest.raises(ValueError, match="PDF differs"):
        daylight_plots.issue(tmp_path, *parts, True)


def test_duplicate_page_is_rejected_before_binding(tmp_path, monkeypatch):
    parts = _parts(False)
    book = daylight_plots.layout(*parts)
    monkeypatch.setattr(daylight_plots.sheets, "views", lambda _: (book.views[0],) * 2)
    with pytest.raises(ValueError, match="Duplicate sheet name sheet-01"):
        daylight_plots.issue(tmp_path, *parts, False)
    assert not (tmp_path / "drawings.pdf").exists()
