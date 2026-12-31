"""Adversarial readback of printed geometry, without an installed CAD host."""

from io import BytesIO

import ezdxf
import pytest

from bsa.sheet_templates import binding, cad, pdf
from bsa.sheet_templates.canvas import Frame, Sheet

pytest.importorskip("reportlab")
pytest.importorskip("shapely")
pypdf = pytest.importorskip("pypdf")

LAYERS = {name: (7, weight, "#111111") for name, weight in (
    ("BSA-GRID", 50), ("BSA-INK", 25), ("M-DIM", 18),
)}
REFERENCE = ((20, 20), (120, 20))


@pytest.fixture
def sheet():
    s = Sheet(Frame(100, -1500, 800, ()), "source", None, LAYERS)
    s.line(*REFERENCE)
    s.text(100, 100, "TEST LABEL", bold=True)
    s.dim((40, 170), (70, 210), 10)
    s.circle((110, 101), 16, "BSA-GRID")
    return s


def check(sheet, edit=None):
    spec = sheet.spec(10000, "Proof", "M-01")
    data = BytesIO(pdf.render(spec, LAYERS))
    if edit:
        writer = pypdf.PdfWriter()
        page = writer.add_page(pypdf.PdfReader(data).pages[0])
        edit(page)
        data = BytesIO()
        writer.write(data)
    return pdf.inspect(data, REFERENCE, spec, [])


def test_clear_text_inside_a_circle_and_rotated_dimensions(sheet):
    sheet.dim((270, 240), (270, 120), -15)
    sheet.dim((80, 55), (40, 55), 8)
    sheet.path([(70, 30), (80, 45), (110, 30)], "BSA-GRID", closed=True)
    proof = check(sheet)
    assert proof["text"]["strings"] == 4
    assert proof["text"]["position_or_height_error_mm"] < 0.001
    assert proof["reference_measured_mm"] == pytest.approx(100, abs=0.001)


@pytest.mark.parametrize("curve", [True, False])
def test_symbol_and_stroke_edge_cannot_cut_text(sheet, curve):
    if curve:
        sheet.circle((102, 103), 2, "BSA-GRID")
    else:
        # The centreline clears the cap by 0.15 mm. The pen reaches 0.25 mm.
        sheet.line((96, 102.4), (124, 102.4))
    with pytest.raises(ValueError, match="Line through printed text: TEST LABEL"):
        check(sheet)


@pytest.mark.parametrize(("old", "new", "reason"), [
    (b"11.35 Tm", b"14.35 Tm", "position or height"),
    (b"1 0 0 1 100 100 Tm", b"0 1 -1 0 100 100 Tm", "text transform"),
    (b"/F2 ", b"/F1 ", "typeface"),
    (b"100 100 Tm", b"100 100 Tm 3 Tr", "Unsupported review PDF"),
    (b".5 w", b".13 w", "lineweight"),
    (b"126 101 m", b"126 103 m", "linework"),
    (b"120 20 l S", b"120 20 l n", "linework"),
])
def test_print_defects_independent_of_model_and_file_hash(sheet, old, new, reason):
    def edit(page):
        stream = pypdf.generic.DecodedStreamObject()
        data = page.get_contents().get_data()
        assert old in data
        stream.set_data(data.replace(old, new, 1))
        page.replace_contents(stream)

    with pytest.raises(ValueError, match=reason):
        check(sheet, edit)


def test_crop_cannot_hide_geometry_even_when_paper_size_and_reference_match(sheet):
    def crop(page):
        page.cropbox.upper_right = (370, 400)

    with pytest.raises(ValueError, match="Cropped"):
        check(sheet, crop)


@pytest.mark.parametrize("change", ["crop", "rotate", "scale"])
def test_bound_drawing_retains_its_view_and_physical_scale(sheet, change):
    source = BytesIO(pdf.render(sheet.spec(10000, "Proof", "M-01"), LAYERS))
    pages = [("M-01", source)]
    writer = pypdf.PdfWriter(clone_from=BytesIO(binding.join("Proof", pages)))
    page = writer.pages[0]
    if change == "crop":
        page.cropbox.upper_right = (360, 420)
    elif change == "rotate":
        page.rotate(180)
    else:
        page[pypdf.generic.NameObject("/UserUnit")] = pypdf.generic.NumberObject(2)
    book = BytesIO()
    writer.write(book)
    with pytest.raises(ValueError, match="PDF assembly changed"):
        binding.inspect(book, pages)


@pytest.mark.parametrize("change", ["unweighted", "scaled", "plotter", "offset", "target", "clipped"])
def test_dxf_plot_settings_match_the_measured_window(sheet, change):
    doc = ezdxf.new()
    spec = sheet.spec(10000, "Proof", "M-01")["sheet"]
    cad.setup(doc, spec)
    layout = doc.active_layout()
    assert not cad.inspect(doc, spec)["native_plot_verified"]
    if change == "unweighted":
        layout.print_lineweights(False)
    elif change == "scaled":
        layout.scale_lineweights(True)
    elif change == "plotter":
        layout.dxf.plot_configuration_file = "other.pc3"
    elif change == "offset":
        layout.dxf.plot_origin_x_offset = 1
    else:
        view = next(v for v in layout.viewports() if v.dxf.id != 1)
        if change == "clipped":
            view.dxf.flags |= ezdxf.lldxf.const.VSF_NON_RECTANGULAR_CLIPPING
        else:
            view.dxf.view_target_point = (100, 10, 0)
    with pytest.raises(ValueError, match="Changed"):
        cad.inspect(doc, spec)
