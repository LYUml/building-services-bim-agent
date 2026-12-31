"""Compare declared CAD geometry to vector paths measured on a physical plot."""

from itertools import pairwise
from math import dist, isfinite

from . import drawing_text
from .pdf_geometry import measure_reference, paper_projection, read_sheet, strokes
from .plot_coverage import PrintedLines
from .project_inputs import same_json

# Same physical tolerance as the original AutoCAD paper check. Reserve a share
# for each curve approximation instead of adding error to the acceptance limit.
TOLERANCE_MM = 0.2
CURVE_ERROR_MM = 0.005


def _half(a, b):
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def _flatten(a, b, c, d):
    """Bound the difference from the chord by its two inner control offsets."""
    p = ((2 * a[0] + d[0]) / 3, (2 * a[1] + d[1]) / 3)
    q = ((a[0] + 2 * d[0]) / 3, (a[1] + 2 * d[1]) / 3)
    if max(dist(b, p), dist(c, q)) <= CURVE_ERROR_MM:
        yield a, d
        return
    ab, bc, cd = _half(a, b), _half(b, c), _half(c, d)
    left, right = _half(ab, bc), _half(bc, cd)
    mid = _half(left, right)
    yield from _flatten(a, ab, left, mid)
    yield from _flatten(mid, right, cd, d)


def _segments(entity, scale):
    kind = entity.dxftype()
    if kind == 'LINE':
        yield entity.dxf.start, entity.dxf.end
    elif kind == 'LWPOLYLINE':
        points = list(entity.get_points('xy'))
        if entity.closed:
            points.append(points[0])
        yield from pairwise(points)
    elif kind in ('CIRCLE', 'ARC'):
        if kind == 'ARC':
            # ezdxf treats nearly equal angles as an empty arc. Preserve a sweep
            # that wraps past zero (e.g. 90 to 89.99999999 is almost a circle).
            start, end = entity.dxf.start_angle, entity.dxf.end_angle
            entity = entity.copy()
            entity.dxf.start_angle = start % 360
            entity.dxf.end_angle = start % 360 + (end - start) % 360
        sagitta = min(CURVE_ERROR_MM / scale, entity.dxf.radius / 2)
        emitted = False
        for a, b in pairwise(entity.flattening(sagitta)):
            if a != b:
                yield a, b
                emitted = True
        if not emitted:
            raise ValueError('Cannot verify an empty drawing curve')
    elif kind in ('INSERT', 'DIMENSION'):
        # Aligned dimensions include witness lines and inserted tick marks.
        for part in entity.virtual_entities():
            yield from _segments(part, scale)


def _check_visibility(page):
    """Reject hidden or discontinuous paths in BSA's continuous monochrome plots."""
    catalog = page.indirect_reference.pdf.root_object
    if '/OCProperties' in catalog:
        layers = catalog['/OCProperties']
        default = layers['/D']
        if default.get('/OFF') or default.get('/BaseState', '/ON') != '/ON':
            raise ValueError('Hidden drawing PDF layers')
        for item in layers['/OCGs']:
            layer = item.get_object()
            usage = layer['/Usage'] if '/Usage' in layer else {}
            for mode in ('View', 'Print'):
                key = '/' + mode
                if key in usage and usage[key].get(key + 'State') == '/OFF':
                    raise ValueError('Hidden drawing PDF layers')


def _check_operation(page, args, op):
    if op == b'gs':
        group = page['/Resources']['/ExtGState'][args[0]]
        if (group.get('/CA', 1) != 1 or group.get('/ca', 1) != 1
                or group.get('/SMask', '/None') != '/None'
                or group.get('/BM', '/Normal') != '/Normal'):
            raise ValueError('Unsupported transparency in drawing PDF')
        if '/D' in group and group['/D'][0]:
            raise ValueError('Unsupported drawing PDF stroke style')
    elif op in (b'G', b'RG', b'K', b'g', b'rg', b'k'):
        if (not any(args) if op.upper() == b'K' else all(v == 1 for v in args)):
            raise ValueError('White fill or stroke in drawing PDF')
    elif op in (b'Do', b'INLINE IMAGE', b'sh', b'f', b'f*', b'F'):
        raise ValueError('Unsupported overlay in drawing PDF')
    elif op == b'Tr' and args[0] >= 3:
        raise ValueError('Unsupported hidden or clipping text in drawing PDF')
    elif op in (b'SC', b'SCN', b'sc', b'scn') or (op == b'd' and args[0]):
        raise ValueError('Unsupported drawing PDF stroke style')


def check(document, reference, sheet, path, *, receipt=None):
    """Reconcile plot geometry and supported labels. Visual approval remains separate."""
    page, paper = read_sheet(path)
    target = {'A4': (297, 210), 'A3': (420, 297), 'A1': (841, 594)}[sheet['paper']]
    if any(abs(v - e) > TOLERANCE_MM for v, e in zip(paper, target)):
        raise ValueError('Drawing PDF paper changed')
    if page.cropbox != page.mediabox or page.mediabox.left or page.mediabox.bottom:
        raise ValueError('Drawing PDF page origin or crop changed')
    scale = (1 if document.units == 4 else 1000) / sheet['scale']
    project = paper_projection(paper, sheet['window'], scale)
    _check_visibility(page)
    lines, curves, text_ops = [], [], []

    def observe(args, op, matrix, clip):
        _check_operation(page, args, op)
        if op in drawing_text.TEXT_OPS:
            text_ops.append((args, op, matrix, clip))

    for stroke in strokes(page, require_visible=True, observe=observe):
        if any(not isfinite(x) for p in stroke.points for x in p):
            raise ValueError('Invalid PDF path coordinates')
        if len(stroke.points) == 2:
            lines.append(stroke.points)
        else:
            curves.extend(_flatten(*stroke.points))
    ref = document.entitydb[reference]
    a, b = project(ref.dxf.start), project(ref.dxf.end)
    measurement = measure_reference(lines, a, b, TOLERANCE_MM)
    if receipt is not None:
        expected = dict(paper_mm=paper, scale_denominator=sheet['scale'],
                        reference_handle=reference, **measurement)
        if (not same_json({k: receipt.get(k) for k in expected}, expected)
                or receipt.get('pdf_reference_pass') is not True
                or receipt.get('dwg_unchanged') is not True
                or receipt.get('visual_review') != 'pending'
                or receipt.get('design_accepted') is not False):
            raise ValueError('Drawing PDF plot record differs from measured sheet')

    segments = lines + curves
    ink = PrintedLines(paper, segments)
    checked = 0
    edges = ((entity, project(start), project(end)) for entity in document.modelspace()
             for start, end in _segments(entity, scale))
    for entity, a, b in edges:
        if a == b:
            continue
        if not ink.covers(a, b, TOLERANCE_MM - 2 * CURVE_ERROR_MM):
            key = entity.get_xdata('BSA_DRAWING')[0].value if entity.has_xdata('BSA_DRAWING') else entity.dxf.layer
            raise ValueError(f'Drawing PDF missing geometry at {key} on {entity.dxf.layer}')
        checked += 1
    labels = drawing_text.inspect(document, sheet, page, project, scale, segments, text_ops)
    return dict(paper_segments=checked, paper_text=labels)
