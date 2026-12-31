"""Declarative 2D CAD authoring through pinned ezdxf and isolated AutoCAD.

Coordinates and engineering decisions belong to the caller. This module authors
editable geometry; it does not infer a building design from a brief.
"""
from bsa import module_source
import argparse
import json
import math
from pathlib import Path

import ezdxf

from . import drawing_frame, drawing_plot, workspace
from .cad_intake import export_dwg
from .cad_path_checks import equivalent as equivalent
from .drawing_readback import audit as audit, compare_documents as compare_documents
from .cad_sheet import plot
from .project_inputs import load_json, parse_json, relative_file, same_json
from .source_refs import file_hash as digest
from .native_cad import execute, lisp_string


FIELDS = {
    'line': {'start', 'end'}, 'polyline': {'points', 'closed'},
    'circle': {'center', 'radius'}, 'arc': {'center', 'radius', 'start_angle', 'end_angle'},
    'text': {'insert', 'text', 'height', 'rotation'},
    'insert': {'block', 'insert', 'scale', 'rotation'},
    'dimension': {'p1', 'p2', 'distance', 'text_height'},
}


def number(value, *, positive=False):
    if type(value) not in (float, int) or not math.isfinite(value) or (positive and value <= 0):
        raise ValueError('Finite numeric drawing value required')
    return value


def point(value):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError('Explicit XY drawing coordinates required')
    for x in value: number(x)
    return value


def text(value):
    if not isinstance(value, str) or not value.strip() or '\x00' in value or '\n' in value or '\r' in value:
        raise ValueError('Nonempty single-line text required')
    return value


def validate(spec):
    if not isinstance(spec, dict) or set(spec) != {'schema', 'source', 'units', 'layers', 'blocks', 'entities', 'sheet'}:
        raise ValueError('Exact drawing-document fields required')
    if spec['schema'] != 'bsa.drawing-document/1' or spec['units'] not in ('mm', 'm'):
        raise ValueError('Supported drawing schema and explicit mm/m units required')
    if not isinstance(spec['sheet'], dict):
        raise ValueError('Explicit drawing sheet required')
    text(spec['source'])
    if not isinstance(spec['layers'], dict) or not spec['layers']:
        raise ValueError('Explicit layer definitions required')
    for name, layer in spec['layers'].items():
        text(name)
        if name.startswith('BSA_DOC_') or set(layer) != {'color', 'lineweight'}:
            raise ValueError('Reserved layer name or invalid layer definition')
        if type(layer['color']) is not int or not 1 <= layer['color'] <= 255:
            raise ValueError('Layer ACI color must be 1..255')
        if layer['lineweight'] not in ezdxf.lldxf.const.VALID_DXF_LINEWEIGHTS:
            raise ValueError('Supported DXF lineweight required')
    if not isinstance(spec['blocks'], dict): raise ValueError('Explicit symbol block dictionary required')
    for name in spec['blocks']:
        text(name)
        if name.startswith('*'): raise ValueError('Anonymous block names reserved for CAD')
    ids = set()
    def entities(rows, block=False):
        if not isinstance(rows, list) or not rows: raise ValueError('Nonempty entity list required')
        for e in rows:
            if not isinstance(e, dict) or e.get('kind') not in FIELDS:
                raise ValueError('Supported declarative entity kind required')
            kind = e['kind']
            optional = {'text': {'emphasis'}, 'dimension': {'decimals'}}.get(kind, set())
            if 'decimals' in e and (type(e['decimals']) is not int or e['decimals'] not in (0, 1, 2)):
                raise ValueError('Use zero, one or two decimals for dimension text')
            if set(e) - optional != {'id', 'kind', 'layer', 'source', 'classification'} | FIELDS[kind]:
                raise ValueError('Exact fields required for '+kind)
            if 'emphasis' in e and (e['emphasis'] != 'bold' or spec['sheet'].get('typeface') != 'sans'):
                raise ValueError('Bold text requires the sans sheet typeface')
            text(e['id']);text(e['source'])
            if e['id'] in ids: raise ValueError('Globally unique drawing entity IDs required')
            ids.add(e['id'])
            if e['layer'] not in spec['layers'] or e['classification'] not in ('given', 'assumed', 'design_target', 'secondary_transcription', 'calculated'):
                raise ValueError('Declared layer and explicit fact classification required')
            if block and kind in ('insert', 'dimension'):
                raise ValueError('Nested blocks and dimensions inside symbol definitions are not supported')
            for key in ('start', 'end', 'center', 'insert', 'p1', 'p2'):
                if key in e: point(e[key])
            if kind == 'line' and e['start'] == e['end']: raise ValueError('Nonzero line required')
            if kind == 'polyline':
                if type(e['closed']) is not bool or not isinstance(e['points'], list) or len(e['points']) < (3 if e['closed'] else 2):
                    raise ValueError('Explicit polyline closure and vertices required')
                for p in e['points']: point(p)
                if len({tuple(p) for p in e['points']}) == 1:
                    raise ValueError('Nonzero polyline required')
            for key in ('radius', 'height', 'scale', 'text_height'):
                if key in e: number(e[key], positive=True)
            for key in ('rotation', 'start_angle', 'end_angle', 'distance'):
                if key in e: number(e[key])
            if kind == 'arc' and (e['end_angle']-e['start_angle']) % 360 == 0: raise ValueError('Nonzero arc sweep required')
            if kind == 'text': text(e['text'])
            if kind == 'insert' and e['block'] not in spec['blocks']: raise ValueError('Declared symbol block required')
            if kind == 'dimension' and (e['p1'] == e['p2'] or e['distance'] == 0):
                raise ValueError('Distinct dimension endpoints and nonzero offset required')
    for rows in spec['blocks'].values(): entities(rows, True)
    entities(spec['entities'])
    s = spec['sheet']
    if set(s) - {'typeface', 'not_to_scale', 'title_block'} != {'paper', 'window', 'scale', 'title', 'number', 'reference_length'}:
        raise ValueError('Explicit sheet paper/window/scale/title/number/reference required')
    if 'typeface' in s and s['typeface'] != 'sans':
        raise ValueError('Unsupported sheet typeface')
    if s['paper'] not in ('A4', 'A3', 'A1') or not isinstance(s['window'], list) or len(s['window']) != 4:
        raise ValueError('Supported sheet paper and four window coordinates required')
    for v in s['window']: number(v)
    x0, y0, x1, y1 = s['window']
    if x0 >= x1 or y0 >= y1: raise ValueError('Positive sheet window required')
    number(s['scale'], positive=True);number(s['reference_length'], positive=True)
    if 'not_to_scale' in s:
        # NTS describes the whole diagram. Paper millimetres still plot at 1:1.
        if s['not_to_scale'] is not True or s['scale'] != 1 or spec['units'] != 'mm':
            raise ValueError('NTS requires an explicit true flag and 1:1 paper coordinates in mm')
        if any(e['kind'] == 'dimension' for e in spec['entities']):
            raise ValueError('NTS cannot relabel measured drawing dimensions')
    text(s['title']);text(s['number'])
    drawing_frame.check_title_block(spec)
    return spec


def editable_content(spec):
    """Author validated editable entities before applying a particular sheet frame."""
    validate(spec)
    if ezdxf.__version__ != '1.4.5': raise ValueError('Pinned ezdxf1.4.5 required')
    doc = ezdxf.new('R2018', setup=True);doc.units = 4 if spec['units'] == 'mm' else 6
    doc.appids.new('BSA_DRAWING')
    body_style = title_style = 'Standard'
    if spec['sheet'].get('typeface') == 'sans':
        body_style, title_style = 'BSA_BODY', 'BSA_HEADING'
        for name, font, bold in [(body_style, 'arial.ttf', False), (title_style, 'arialbd.ttf', True)]:
            style = doc.styles.new(name, dxfattribs={'font': font})
            style.set_extended_font_data('Arial', bold=bold)
        if any(e['kind'] == 'dimension' for e in spec['entities']):
            doc.dimstyles.duplicate_entry("EZDXF", "BSA_DIM").dxf.dimtxsty = body_style
    for name, attrs in spec['layers'].items():
        if name in doc.layers:
            layer=doc.layers.get(name);layer.dxf.color=attrs['color'];layer.dxf.lineweight=attrs['lineweight']
        else: doc.layers.new(name, dxfattribs=dict(attrs))
    def add(layout, e):
        a={'layer':e['layer']};k=e['kind']
        if k=='line': obj=layout.add_line(e['start'],e['end'],dxfattribs=a)
        elif k=='polyline': obj=layout.add_lwpolyline(e['points'],close=e['closed'],dxfattribs=a)
        elif k=='circle': obj=layout.add_circle(e['center'],e['radius'],dxfattribs=a)
        elif k=='arc': obj=layout.add_arc(e['center'],e['radius'],e['start_angle'],e['end_angle'],dxfattribs=a)
        elif k=='text':
            style = title_style if e.get('emphasis') == 'bold' else body_style
            obj=layout.add_text(e['text'],dxfattribs=dict(a,insert=e['insert'],height=e['height'],rotation=e['rotation'],style=style))
        elif k=='insert': obj=layout.add_blockref(e['block'],e['insert'],dxfattribs=dict(a,xscale=e['scale'],yscale=e['scale'],rotation=e['rotation']))
        else:
            height = e['text_height']
            style = dict(dimlfac=1., dimscale=1., dimtxt=height, dimasz=height*.6,
                         dimgap=height*.3, dimexo=height*.3, dimexe=height*.5,
                         dimdec=e.get('decimals', 2))
            sans = body_style == 'BSA_BODY'
            if sans:
                style.update(dimzin=8, dimdsep=ord('.'))
            dim = layout.add_aligned_dim(e['p1'], e['p2'], e['distance'],
                                         dimstyle='BSA_DIM' if sans else 'EZDXF',
                                         override=style, dxfattribs=a)
            dim.render()
            obj = dim.dimension
        obj.set_xdata('BSA_DRAWING',[(1000,e['id'])])
    for name, rows in spec['blocks'].items():
        layout=doc.blocks.new(name)
        for e in rows: add(layout,e)
    for e in spec['entities']: add(doc.modelspace(),e)
    return doc


def author(spec):
    doc=editable_content(spec)
    return doc, drawing_frame.add(doc, spec)


def methods():
    return {name:digest(module_source(name)) for name in
            ('drawing_document.py','drawing_frame.py','drawing_readback.py','drawing_plot.py','plot_coverage.py','pdf_geometry.py',
             'drawing_text.py','cad_path_checks.py','project_inputs.py',
             'cad_sheet.py','cad_intake.py','native_cad.py')}


def verify(project, output):
    """Reconstruct declared geometry and check actual saved artifacts, without CAD execution."""
    project,output=Path(project).resolve(),Path(output).resolve()
    if not workspace.allowed(project) or not workspace.intake_output(output):raise ValueError('Host project workspace required')
    before = digest(project)
    result = load_json(relative_file(output, 'drawing-result.json'))
    if (result.get('schema') != 'bsa.drawing-result/1' or result['source_sha256'] != before
            or result['methods'] != methods()
            or result['design_accepted'] is not False or result.get('visual_review') != 'pending'):
        raise ValueError('Drawing source, methods or acceptance record changed')
    spec = load_json(project)
    expected, reference = author(spec)
    dxf = relative_file(output, 'Drawing.dxf')
    if digest(dxf)!=result['dxf_sha256']:raise ValueError('Drawing DXF changed')
    checked=compare_documents(expected,ezdxf.readfile(dxf))
    if type(result.get('native_reopen_pass')) is not bool:
        raise ValueError('Explicit native reopen status required')
    if not result['native_reopen_pass'] and any((output / name).exists() for name in ('Drawing.dwg', 'Drawing.pdf')):
        raise ValueError('Native drawing files require a native reopen record')
    paper = {}
    if result['native_reopen_pass']:
        dwg = relative_file(output, 'Drawing.dwg')
        pdf = relative_file(output, 'Drawing.pdf')
        if digest(dwg) != result['dwg_sha256'] or digest(pdf) != result['plot']['pdf_sha256']:
            raise ValueError('Drawing DWG or PDF changed')
        exported = relative_file(output, 'reopened/source-export.dxf')
        if digest(exported)!=result['native_export_sha256']:raise ValueError('Native export changed')
        native=audit(dxf,exported)
        if not same_json(native, result['native_audit']):
            raise ValueError('Native drawing audit changed')
        if not same_json(load_json(relative_file(output, 'Drawing.json')), result['plot']):
            raise ValueError('Inconsistent drawing PDF plot records')
        paper = drawing_plot.check(expected, reference, spec['sheet'], pdf, receipt=result['plot'])
        if type(result.get('paper_segments')) is not int or result['paper_segments'] != paper['paper_segments']:
            raise ValueError('Drawing PDF geometry count changed')
        if not same_json(result.get('paper_text'), paper['paper_text']):
            raise ValueError('Drawing PDF label inspection changed')
    elif 'paper_text' in result or 'paper_segments' in result:
        raise ValueError('Paper inspection requires a native plot')
    if digest(project)!=before:raise ValueError('Drawing source changed during inspection')
    artifacts=[]
    for name in ['Drawing.dxf']+(['Drawing.dwg','Drawing.pdf'] if result['native_reopen_pass'] else []):
        path=output/name;artifacts.append(dict(path=name,sha256=digest(path),bytes=path.stat().st_size))
    return dict(integrity_pass=True,native_reopen_pass=result['native_reopen_pass'],editable_entities=checked,
                artifacts=artifacts,visual_review='pending',design_accepted=False, **paper)


def run(project, output, *, autocad=None):
    project,output=Path(project).resolve(),Path(output).resolve()
    if not workspace.allowed(project) or not workspace.intake_output(output): raise ValueError('Host project workspace required')
    if output.exists() or output==project or output in project.parents: raise ValueError('Fresh output outside inputs required')
    raw = project.read_bytes()
    spec = parse_json(raw.decode('utf-8-sig'))
    doc, ref = author(spec)
    output.mkdir(parents=True);dxf=output/'Drawing.dxf';doc.saveas(dxf)
    result={'schema':'bsa.drawing-result/1','source_sha256':digest(project),'dxf_sha256':digest(dxf),'methods':methods(),
            'native_reopen_pass':False,'visual_review':'pending','design_accepted':False}
    if autocad is not None:
        exe=Path(autocad).resolve()
        if not exe.is_file(): raise ValueError('Explicit existing AutoCAD executable required')
        dwg=output/'Drawing.dwg';scr=output/'save.scr'
        condition=f'(= (strcase (vl-string-translate (chr 92) "/" (strcat (getvar "DWGPREFIX") (getvar "DWGNAME")))) (strcase {lisp_string(dxf)}))'
        scr.write_text(f'(if {condition} (progn (setvar "FILEDIA" 0) (setvar "CMDDIA" 0) (command "_.SAVEAS" "2018" {lisp_string(dwg)})))\n_.QUIT\n_Y\n',encoding='ascii')
        execute(exe,dxf,scr,output/'save.log',120)
        exported=export_dwg(dwg,output/'reopened',exe)
        result['native_export_sha256']=digest(exported)
        result['native_audit']=audit(dxf,exported)
        s=spec['sheet'];result['plot']=plot(dwg,dxf,dict(paper=s['paper'],source=spec['source'],window_drawing_units=s['window'],scale_denominator=s['scale'],reference_handle=ref,pdf_tolerance_mm=drawing_plot.TOLERANCE_MM),output/'Drawing.pdf',exe)
        result.update(drawing_plot.check(doc, ref, s, output / 'Drawing.pdf'))
        result.update(native_reopen_pass=True,dwg_sha256=digest(dwg),autocad_sha256=digest(exe))
    if project.read_bytes()!=raw: raise ValueError('Drawing input changed during authoring')
    (output/'drawing-result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    verify(project,output)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('project');p.add_argument('--out',required=True);p.add_argument('--autocad');a=p.parse_args()
    print(json.dumps(run(a.project,a.out,autocad=a.autocad),indent=2))


if __name__=='__main__':main()
