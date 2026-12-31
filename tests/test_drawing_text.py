"""Paper-space text checks with synthetic glyphs, no CAD host or system fonts."""

from io import BytesIO
import json

import ezdxf
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject
import pytest

from bsa import drawing_text
from bsa.pdf_geometry import MM, strokes


def dictionary(**fields):
    return DictionaryObject({NameObject("/" + key): value for key, value in fields.items()})


def synthetic_face(chars='AB', first_left=50):
    """Two visible rectangles and a space in the AutoCAD Identity-H convention."""
    face = FontBuilder(1000, isTTF=True)
    names = [".notdef", "A", "B", "space"]
    face.setupGlyphOrder(names)
    face.setupCharacterMap({ord(chars[0]): "A", ord(chars[1]): "B", 32: "space"})

    def box(left):
        pen = TTGlyphPen(None)
        pen.moveTo((left, 0))
        pen.lineTo((left, 700))
        pen.lineTo((550, 700))
        pen.lineTo((550, 0))
        pen.closePath()
        return pen.glyph()

    empty = TTGlyphPen(None).glyph()
    face.setupGlyf(dict(zip(names, [empty, box(first_left), box(50), empty], strict=True)))
    face.setupHorizontalMetrics({k: (600, first_left if k == "A" else 50) for k in names})
    face.setupHorizontalHeader(ascent=800, descent=-200)
    face.setupNameTable({"psName": "ArialMT"})
    face.setupOS2(sCapHeight=700)
    face.setupPost()
    data = BytesIO()
    face.save(data)
    program = DecodedStreamObject()
    program.set_data(data.getvalue())
    widths = ArrayObject([NumberObject(1), ArrayObject([NumberObject(600)] * 3)])
    child = dictionary(Subtype=NameObject("/CIDFontType2"), W=widths,
                       FontDescriptor=dictionary(FontFile2=program))
    return dictionary(BaseFont=NameObject("/ArialMT"), Subtype=NameObject("/Type0"),
                      Encoding=NameObject("/Identity-H"), DescendantFonts=ArrayObject([child]))


def label(doc, ref, x=20, y=40, angle=0):
    entity = doc.modelspace().add_text("AB", dxfattribs=dict(
        style="BSA_BODY", height=3.5, insert=(x, y), rotation=angle))
    entity.set_xdata("BSA_DRAWING", [(1000, ref)])
    return entity


@pytest.fixture
def sheet():
    doc = ezdxf.new()
    doc.appids.new("BSA_DRAWING")
    doc.modelspace().add_lwpolyline([(5, 5), (95, 5), (95, 75), (5, 75)], close=True,
                                    dxfattribs=dict(layer="BSA_DOC_FRAME"))
    label(doc, "one")
    page = PdfWriter().add_blank_page(width=100 / MM, height=80 / MM)
    page[NameObject("/Resources")] = dictionary(Font=dictionary(F1=synthetic_face()))
    return doc, page


RUN = "1 0 0 1 20 40 Tm <00010002> Tj"


def audit(sheet, run, *, lines="", typeface="sans"):
    doc, page = sheet
    contents = DecodedStreamObject()
    commands = f"{1/MM} 0 0 {1/MM} 0 0 cm {lines} BT /F1 5 Tf ET {run} "
    contents.set_data(commands.encode("ascii"))
    page[NameObject("/Contents")] = contents
    ops = []

    def observe(args, op, matrix, clip):
        if op in drawing_text.TEXT_OPS:
            ops.append((args, op, matrix, clip))

    segments = [s.points for s in strokes(page, require_visible=True, observe=observe)]
    return drawing_text.inspect(doc, dict(typeface=typeface), page, lambda p: (p[0], p[1]), 1, segments, ops)


def test_saved_font_transform_clip_and_rotated_text(sheet):
    label(sheet[0], "two", 70, 40, angle=90)
    run = ("q 0 0 1 1 re W n 2 0 0 2 10 10 cm BT /F1 2 Tf ET Q "
           f"BT {RUN} 0 1 -1 0 70 40 Tm <00010002> Tj ET")
    assert audit(sheet, run) == dict(status="pass", labels=2, minimum_cap_mm=3.5, issues=[])


@pytest.mark.parametrize("run,error", [
    ("", "Missing"),
    (f"BT {RUN} {RUN} ET", "additional"),
    (f"BT 3 Tr {RUN} ET", "Hidden"),
    (f"q 0 0 10 10 re W n BT {RUN} ET Q", "Clipped"),
    (f"q 0 0 24 50 re W n BT {RUN} ET Q", "Clipped"),
    ("BT 1 0 0 1 20 40 Tm <00010001> Tj ET", "Changed"),
    ("BT 1 0 0 1 20.21 40 Tm <00010002> Tj ET", "Moved"),
    ("BT 0 1 -1 0 20 40 Tm <00010002> Tj ET", "rotated"),
    (f"BT /F1 5.1 Tf {RUN} ET", "resized"),
])
def test_unprinted_or_changed_label_fails(sheet, run, error):
    with pytest.raises(ValueError, match=error):
        audit(sheet, run)


def test_ink_inside_page_but_outside_frame_fails(sheet):
    sheet[0].modelspace().query("TEXT").first.dxf.insert = (90, 40)
    with pytest.raises(ValueError, match="outside sheet frame"):
        audit(sheet, "BT 1 0 0 1 90 40 Tm <00010002> Tj ET")


def test_altered_character_advance_cannot_move_later_glyphs(sheet):
    font = sheet[1]["/Resources"]["/Font"]["/F1"]
    font["/DescendantFonts"][0]["/W"][1][0] = NumberObject(900)
    with pytest.raises(ValueError, match="advance"):
        audit(sheet, f"BT {RUN} ET")


def test_intersections_are_review_only_without_disclosing_text(sheet):
    label(sheet[0], "two", 25)
    result = audit(sheet, f"BT {RUN} 1 0 0 1 25 40 Tm <00010002> Tj ET", lines="10 41 m 22 41 l S")
    assert result["status"] == "review" and result["labels"] == 2
    assert result["issues"] == [dict(reason="overlapping_glyph_boxes", entities=["one", "two"]),
                                dict(reason="stroke_through_glyph_box", entities=["one"])]
    assert "AB" not in json.dumps(result)


def test_inclined_dimension_line_only_hits_empty_corners_of_paper_bounds(sheet):
    from math import degrees, atan2

    doc, _ = sheet
    doc.modelspace().query("TEXT").first.dxf.rotation = degrees(atan2(0.8, 0.6))
    run = "BT 0.6 0.8 -0.8 0.6 20 40 Tm <00010002> Tj ET"
    # The first stroke runs parallel to the baseline, 0.5 mm below it.
    assert audit(sheet, run, lines="20.4 39.7 m 24 44.5 l S")["status"] == "pass"
    hit = audit(sheet, run, lines="19.6 40.3 m 23.2 45.1 l S")
    assert hit["issues"] == [dict(reason="stroke_through_glyph_box", entities=["one"])]


def test_parallel_rotated_labels_keep_the_gap_between_rows(sheet):
    from math import degrees, atan2

    doc, _ = sheet
    angle = degrees(atan2(0.8, 0.6))
    doc.modelspace().query("TEXT").first.dxf.rotation = angle
    second = label(doc, "two", angle=angle)

    def rows(gap):
        x, y = 20 - 0.8 * gap, 40 + 0.6 * gap
        second.dxf.insert = (x, y)
        run = (f"BT 0.6 0.8 -0.8 0.6 20 40 Tm <00010002> Tj "
               f"0.6 0.8 -0.8 0.6 {x} {y} Tm <00010002> Tj ET")
        return audit(sheet, run)

    assert rows(4)["status"] == "pass"
    assert rows(3)["issues"] == [dict(reason="overlapping_glyph_boxes", entities=["one", "two"])]


def test_whitespace_and_unsupported_inputs(sheet):
    doc, page = sheet
    entity = doc.modelspace().query("TEXT").first
    entity.dxf.text = "A B"
    run = "BT 1 0 0 1 20 40 Tm <000100030002> Tj ET"
    assert audit(sheet, run, lines="24 30 m 24 50 l S")["status"] == "pass"
    assert audit(sheet, "BT 1 0 0 1 20 40 Tm [<000100030002>] TJ ET")["status"] == "pending"
    assert audit(sheet, run, typeface="shx")["status"] == "pending"
    page["/Resources"]["/Font"]["/F1"][NameObject("/BaseFont")] = NameObject("/Other")
    assert audit(sheet, run)["status"] == "pending"
    doc.modelspace().delete_entity(entity)
    assert audit(sheet, "")["issues"] == [dict(reason="no_text")]
