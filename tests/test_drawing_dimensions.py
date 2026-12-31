"""Aligned dimensions must survive both the editable round trip and the plot."""

from pypdf import PdfWriter
from pypdf.generic import NameObject
import pytest

from bsa import drawing_document as drawing
from bsa.pdf_geometry import MM
from test_drawing_plot import audit as check_plot, document, geometry, print_sheet
from test_drawing_text import audit as check_text, dictionary, synthetic_face


def dimension(end=(50, 20), *, sans=True):
    spec = document()
    if sans:
        spec["sheet"]["typeface"] = "sans"
    spec["blocks"] = {}
    spec["entities"] = [geometry("D1", "dimension", p1=[40, 20], p2=list(end),
                                 distance=8, text_height=3.5)]
    return spec


def test_native_caption_and_visible_precision_survive_disk(tmp_path):
    for end, expected in [((50, 20), "10"), ((40.25, 20), "0.25"), ((40, 2457.5), "2437.5")]:
        doc = drawing.editable_content(dimension(end))
        dim = doc.modelspace().query("DIMENSION").first
        label = dim.get_geometry_block().query("MTEXT").first
        assert label.text == expected and label.dxf.style == "BSA_BODY"
        assert dim.get_dim_style().dxf.dimtxsty == "BSA_BODY"
        first, second = tmp_path / "source.dxf", tmp_path / "returned.dxf"
        doc.saveas(first)
        label.dxf.flow_direction = 5  # Native writer emits ByStyle on a horizontal style.
        label.dxf.width = 0
        tick = dim.get_geometry_block().query("INSERT").first
        tick.dxf.rotation += 360
        doc.saveas(second)
        assert drawing.audit(first, second)["editable_entity_correspondence"]


@pytest.mark.parametrize("change", [
    "value", "missing", "position", "rotation", "height", "typeface", "flow", "width", "origin",
    "witness", "tick", "symbol", "layer", "scale", "precision", "override", "angle", "flip",
])
def test_same_measurement_does_not_prove_visible_dimension(change):
    original = drawing.editable_content(dimension())
    copy = drawing.editable_content(dimension())
    dim = copy.modelspace().query("DIMENSION").first
    block = dim.get_geometry_block()
    label = block.query("MTEXT").first
    tick = block.query("INSERT").first
    if change == "value":
        label.text = "987654"
    elif change == "missing":
        block.delete_entity(label)
    elif change == "position":
        label.dxf.insert += (1, 0, 0)
    elif change == "rotation":
        label.set_rotation(15)
    elif change == "height":
        label.dxf.char_height *= 0.5
    elif change == "typeface":
        copy.styles.get("BSA_BODY").dxf.width = 0.5
    elif change == "flow":
        label.dxf.flow_direction = 3
    elif change == "width":
        label.dxf.width = 1
    elif change == "origin":
        block.block.dxf.base_point = (1, 0, 0)
    elif change == "witness":
        block.query("LINE").first.dxf.end += (0, 1, 0)
    elif change == "tick":
        tick.dxf.xscale *= 3
    elif change == "symbol":
        copy.blocks.get(tick.dxf.name).query("LWPOLYLINE").first.dxf.const_width = 0.8
    elif change == "layer":
        copy.layers.get("MODEL").off()
    elif change in ("scale", "precision"):
        overrides = dim.override()
        if change == "scale":
            overrides["dimlfac"] = 2
        else:
            overrides["dimdec"] = 0
        overrides.commit()
    elif change == "override":
        dim.dxf.text = "100"
    elif change == "angle":
        dim.dxf.text_rotation = 15
    elif change == "flip":
        dim.dxf.flip_arrow_1 = 1
    assert dim.get_measurement() == 10
    with pytest.raises(ValueError):
        drawing.compare_documents(original, copy)


@pytest.mark.parametrize("end,c,s", [((50, 20), 1, 0), ((40, 30), 0, 1), ((46, 28), 0.6, 0.8)])
def test_visible_digit_centre_in_local_text_axes(end, c, s):
    doc = drawing.editable_content(dimension(end))
    doc.modelspace().add_lwpolyline([(5, 5), (95, 5), (95, 75), (5, 75)], close=True,
                                    dxfattribs=dict(layer="BSA_DOC_FRAME"))
    page = PdfWriter().add_blank_page(width=100 / MM, height=80 / MM)
    face = synthetic_face("10", first_left=250)
    page[NameObject("/Resources")] = dictionary(Font=dictionary(F1=face))
    # The 5 mm em gives ink from 1.25 to 5.75 mm. The mid-advance is 3 mm.
    x, y, _ = doc.modelspace().query("DIMENSION").first.dxf.text_midpoint
    x, y = x - c * 3.5 + s * 1.75, y - s * 3.5 - c * 1.75

    def run(dx=0, digits="00010002"):
        return f"BT {c} {s} {-s} {c} {x + dx} {y} Tm <{digits}> Tj ET"

    sheet = doc, page
    assert check_text(sheet, run()) == dict(status="pass", labels=1, minimum_cap_mm=3.5, issues=[])
    for text, message in [("", "Missing"), (run(0.21), "Moved"), (run(digits="00020001"), "Changed"),
                          (run().replace("BT ", "BT /F1 4 Tf "), "resized")]:
        with pytest.raises(ValueError, match=message):
            check_text(sheet, text)


def test_each_extension_line_tick_and_dimension_line_must_print(tmp_path):
    path = tmp_path / "print.pdf"
    spec = dimension(sans=False)
    # 5 mm paper offset. Neither the two ticks nor the extensions can
    # substitute for the stroke joining the two measured points.
    ink = dict(left="45 26.05 m 45 34.75 l S", right="55 26.05 m 55 34.75 l S",
               first="43.95 31.95 m 46.05 34.05 l S", last="53.95 31.95 m 56.05 34.05 l S",
               line="45 33 m 55 33 l S")
    print_sheet(path, segments=ink)
    result = check_plot(path, spec)
    assert result["paper_text"]["status"] == "pending"
    assert result["paper_segments"] == 10
    for omit in ink:
        print_sheet(path, segments={k: v for k, v in ink.items() if k != omit})
        with pytest.raises(ValueError, match="missing geometry at D1"):
            check_plot(path, spec)
