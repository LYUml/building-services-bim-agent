"""Synthetic paper geometry tests. No CAD host or automatic visual approval."""

from itertools import pairwise
import json
import shutil

import pytest
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject

from bsa import drawing_document as drawing
from bsa import drawing_plot
from bsa.pdf_geometry import MM, pdf_lines
from bsa.plot_coverage import PrintedLines
from bsa.source_refs import file_hash


def geometry(key, kind, **fields):
    return dict(id=key, kind=kind, layer='MODEL', classification='given',
                source='Synthetic CAD regression', **fields)


def document():
    return dict(
        schema='bsa.drawing-document/1', source='Synthetic plot regression', units='mm',
        layers=dict(MODEL=dict(color=7, lineweight=25)),
        sheet=dict(paper='A4', window=[0, 0, 287, 200], scale=1, title='Trial',
                   number='TEST', reference_length=50),
        blocks=dict(TICK=[geometry('part', 'line', start=[10, 5], end=[20, 5])]),
        entities=[
            geometry('branch', 'line', start=[30, 40], end=[120, 40]),
            geometry('triangle', 'polyline', points=[[140, 50], [170, 70], [140, 70]], closed=True),
            geometry('circle', 'circle', center=[100, 125], radius=10),
            geometry('bend', 'arc', center=[140, 130], radius=10, start_angle=0, end_angle=90),
            geometry('marker', 'insert', block='TICK', insert=[210, 100], rotation=90, scale=2),
        ],
    )


# The window is centred with a 5 mm paper offset on every side.
FRAME = '10 10 277 190 re S'
SCALE = '13 21 m 63 21 l S'
SEGMENTS = {
    'branch': '35 45 m 66 45 l 125 45 l S',
    'triangle': '145 55 m 175 75 l 145 75 l s',
    'circle': ('115 130 m 115 135.52285 110.52285 140 105 140 c '
               '99.47715 140 95 135.52285 95 130 c 95 124.47715 99.47715 120 105 120 c '
               '110.52285 120 115 124.47715 115 130 c S'),
    'bend': '155 135 m 155 140.52285 150.52285 145 145 145 c S',
    'marker': '205 145 m 205 125 l S',
}


def print_sheet(path, *, segments=SEGMENTS, prefix='', crop=False, hidden=False, bar=SCALE):
    writer = PdfWriter()
    page = writer.add_blank_page(width=297 / MM, height=210 / MM)
    if crop:
        page.cropbox.upper_right = (220 / MM, 190 / MM)
    if hidden:
        layer = DictionaryObject({NameObject('/Type'): NameObject('/OCG')})
        groups = ArrayObject([layer])
        writer.root_object[NameObject('/OCProperties')] = DictionaryObject({
            NameObject('/OCGs'): groups,
            NameObject('/D'): DictionaryObject({NameObject('/OFF'): groups}),
        })
    content = DecodedStreamObject()
    operations = [f'{1 / MM} 0 0 {1 / MM} 0 0 cm', prefix, FRAME, bar, *segments.values()]
    content.set_data(('\n'.join(operations) + '\n').encode('ascii'))
    page[NameObject('/Contents')] = content
    writer.write(str(path))


def audit(path, spec=None):
    spec = spec or document()
    doc, reference = drawing.author(spec)
    return drawing_plot.check(doc, reference, spec['sheet'], path)


def test_rotated_block_curve_closure_and_split_strokes(tmp_path):
    path = tmp_path / 'lines.pdf'
    print_sheet(path, prefix='0 0 297 210 re W n')
    result = audit(path)
    assert result['paper_segments'] > 10
    assert result['paper_text']['status'] == 'pending'


def test_reference_length_must_match_even_when_both_ends_are_nearby(tmp_path):
    path = tmp_path / 'scale.pdf'
    print_sheet(path, bar='13.15 21 m 62.85 21 l S')
    with pytest.raises(ValueError, match='reference position/physical scale'):
        audit(path)
    print_sheet(path, bar='63 21 m 13 21 l S')
    assert audit(path)['paper_segments'] > 10


@pytest.mark.parametrize('omit', list(SEGMENTS))
def test_every_primitive_is_checked_even_with_an_intact_frame_and_scale(tmp_path, omit):
    path = tmp_path / 'lost.pdf'
    print_sheet(path, segments={key: value for key, value in SEGMENTS.items() if key != omit})
    with pytest.raises(ValueError, match='missing geometry at ' + omit):
        audit(path)


def test_segment_interior_is_checked_without_fixed_sampling(tmp_path):
    path = tmp_path / 'gap.pdf'
    print_sheet(path, segments=dict(SEGMENTS, branch='35 45 m 92.14 45 l 92.55 45 m 125 45 l S'))
    with pytest.raises(ValueError, match='branch'):
        audit(path)
    print_sheet(path, segments=dict(SEGMENTS, triangle='145 55 m 175 75 l 145 75 l S'))
    with pytest.raises(ValueError, match='triangle'):
        audit(path)


@pytest.mark.parametrize('prefix', [
    '0 0 150 210 re W n', '10.12 0 286 210 re W n', '1 1 1 RG', '[2 2] 0 d', 'BT 7 Tr ET',
])
def test_clipping_white_and_dashed_paths_do_not_prove_continuous_ink(tmp_path, prefix):
    path = tmp_path / 'invisible.pdf'
    print_sheet(path, prefix=prefix)
    with pytest.raises(ValueError, match='clip|stroke'):
        audit(path)


def test_overlay_and_hidden_layers_require_separate_review(tmp_path):
    path = tmp_path / 'overlay.pdf'
    print_sheet(path, segments=dict(SEGMENTS, veil='0.9999 g 0 0 297 210 re f'))
    with pytest.raises(ValueError, match='overlay'):
        audit(path)
    print_sheet(path, hidden=True)
    with pytest.raises(ValueError, match='Hidden drawing PDF layers'):
        audit(path)


def test_crop_and_subresolution_circle(tmp_path):
    path = tmp_path / 'crop.pdf'
    print_sheet(path, crop=True)
    with pytest.raises(ValueError, match='crop'):
        audit(path)
    print_sheet(path)
    spec = document()
    spec['entities'].append(geometry('small', 'circle', center=[48, 133], radius=.001))
    with pytest.raises(ValueError, match='small'):
        audit(path, spec)


def test_nearly_complete_missing_arc_and_collapsed_polyline(tmp_path):
    path = tmp_path / 'wrap.pdf'
    print_sheet(path)
    spec = document()
    spec['entities'].append(geometry('wrapped', 'arc', center=[200, 80], radius=22,
                                     start_angle=90, end_angle=89.99999999))
    with pytest.raises(ValueError, match='missing geometry at wrapped'):
        audit(path, spec)
    spec['entities'][-1] = geometry('flat', 'polyline', points=[[60, 60]] * 3, closed=True)
    with pytest.raises(ValueError, match='Nonzero polyline'):
        drawing.validate(spec)


def test_interval_coverage_at_oblique_angles_and_across_index_cells():
    points = [(1, 1), (4, 5), (10, 13), (25, 33)]
    ink = PrintedLines((100, 100), reversed(list(pairwise(points))))
    assert ink.covers(points[-1], points[0], .1)
    assert not ink.covers((1.16, .88), (25.16, 32.88), .1)
    assert ink.covers((1.04, .97), (25.04, 32.97), .1)
    assert not ink.covers((3, 1), (3, 5), .1)


def test_dense_cross_hatching_cannot_replace_a_missing_vertical_or_horizontal_edge():
    hatch = [((10 + i * .35, 20), (10 + i * .35, 40)) for i in range(201)]
    ink = PrintedLines((100, 100), hatch)
    assert not ink.covers((10, 30), (80, 30), .19)
    assert not ink.covers((9.85, 30), (10.15, 30), .19)
    assert ink.covers((10, 40), (10, 20), .19)


def synthetic_plot(out, spec):
    """Populate a synthetic receipt using a temporary DXF stand-in for the host export."""
    pdf = out / 'Drawing.pdf'
    dxf = out / 'Drawing.dxf'
    dwg = out / 'Drawing.dwg'
    export = out / 'reopened/source-export.dxf'
    export.parent.mkdir()
    shutil.copyfile(dxf, export)
    dwg.write_bytes(b'Synthetic test only')
    print_sheet(pdf)
    _, reference = drawing.author(spec)
    paper, lines = pdf_lines(pdf)
    mock_plot = dict(pdf_sha256=file_hash(pdf), dwg_unchanged=True, paper_mm=paper,
                     scale_denominator=1, reference_handle=reference, reference_expected_mm=50.0,
                     reference_measured_mm=lines[4][1][0] - lines[4][0][0],
                     pdf_reference_pass=True, visual_review='pending', design_accepted=False)
    (out / 'Drawing.json').write_text(json.dumps(mock_plot))
    return dict(native_reopen_pass=True, native_audit=drawing.audit(dxf, export),
                native_export_sha256=file_hash(export), dwg_sha256=file_hash(dwg),
                plot=mock_plot, **audit(pdf, spec))


def test_receipt_replay_checks_pdf_content_even_if_its_hash_is_updated(tmp_path, monkeypatch):
    monkeypatch.setenv('BSA_PROJECT_ROOT', str(tmp_path))
    project = tmp_path / 'spec.json'
    spec = document()
    project.write_text(json.dumps(spec))
    out = tmp_path / 'trial'
    record = drawing.run(project, out)
    receipt = out / 'drawing-result.json'
    receipt.write_text(json.dumps(dict(record, paper_text=dict(status='pass'))))
    with pytest.raises(ValueError, match='requires a native plot'):
        drawing.verify(project, out)
    receipt.write_text(json.dumps(record))
    record.update(synthetic_plot(out, spec))
    with pytest.raises(ValueError, match='native reopen record'):
        drawing.verify(project, out)
    pdf = out / 'Drawing.pdf'
    plot_path = out / 'Drawing.json'
    mock_plot = record['plot']
    receipt.write_text(json.dumps(record))
    assert drawing.verify(project, out)['integrity_pass']
    receipt.write_text(json.dumps(dict(record, paper_text=dict(status='pass'))))
    with pytest.raises(ValueError, match='label inspection'):
        drawing.verify(project, out)
    receipt.write_text(json.dumps(dict(record, native_reopen_pass=1)))
    with pytest.raises(ValueError, match='Explicit native reopen'):
        drawing.verify(project, out)
    receipt.write_text(json.dumps(dict(record, paper_segments=record['paper_segments'] - 1)))
    with pytest.raises(ValueError, match='geometry count'):
        drawing.verify(project, out)
    for altered in (dict(mock_plot, reference_measured_mm=25.0), dict(mock_plot, scale_denominator=True)):
        receipt.write_text(json.dumps(dict(record, plot=altered)))
        with pytest.raises(ValueError, match='Inconsistent'):
            drawing.verify(project, out)
        plot_path.write_text(json.dumps(altered))
        with pytest.raises(ValueError, match='differs from measured'):
            drawing.verify(project, out)
        plot_path.write_text(json.dumps(mock_plot))
    print_sheet(pdf, segments={})
    record['plot']['pdf_sha256'] = file_hash(pdf)
    plot_path.write_text(json.dumps(record['plot']))
    receipt.write_text(json.dumps(record))
    with pytest.raises(ValueError, match='branch'):
        drawing.verify(project, out)
