"""Native save/reopen and scaled plotting of a prepared single-line duct sheet."""
import json
import math
import shutil
from pathlib import Path
import ezdxf
from .source_refs import file_hash as digest
from .native_cad import execute,lisp_string
from .cad_intake import export_dwg
from . import duct_flow_labels, workspace
from .cad_sheet import check_text_line_clearance,check_window_entities,plot


def compare(source, reopened, layers):
    """Compare explicit generated layers, not uninspected base-building semantics."""
    if not isinstance(layers,list) or not layers or any(not isinstance(x,str) or not x for x in layers) or len(set(layers))!=len(layers):
        raise ValueError('Explicit unique layer inventory required')
    docs=[ezdxf.readfile(p) for p in (source,reopened)]
    if docs[0].units!=docs[1].units:raise ValueError('Native drawing units changed')
    inventories=[[e for e in d.modelspace() if e.dxf.layer in layers] for d in docs]
    if set(e.dxf.layer for e in inventories[0])!=set(layers):raise ValueError('Every reviewed layer must have entities')
    if len(inventories[0])!=len(inventories[1]):raise ValueError('Native entity count mismatch')
    def equal(a,b):
        if isinstance(a,(int,float)) and isinstance(b,(int,float)):
            return math.isclose(a,b,rel_tol=0,abs_tol=1e-7)
        if hasattr(a,'x') and hasattr(b,'x'):return all(equal(x,y) for x,y in zip(a,b))
        return a==b
    for a,b in zip(*inventories):
        if a.dxftype()!=b.dxftype() or a.dxftype() not in ('LINE','TEXT','CIRCLE','POINT','LWPOLYLINE'):
            raise ValueError('Native type/order differs or unsupported generated entity')
        keys=(set(a.dxf.all_existing_dxf_attribs())|set(b.dxf.all_existing_dxf_attribs()))-{'handle','owner'}
        if any(not equal(getattr(a.dxf,k),getattr(b.dxf,k)) for k in keys):
            raise ValueError('Native effective entity attributes differ')
        if a.dxftype()=='LWPOLYLINE':
            p,q=list(a.get_points()),list(b.get_points())
            if len(p)!=len(q) or any(not equal(x,y) for u,v in zip(p,q) for x,y in zip(u,v)):
                raise ValueError('Native polyline vertices differ')
    return dict(generated_entity_count=len(inventories[0]),layers=layers,
        comparison='Ordered effective DXF attributes and polyline vertices; handles/owners excluded; 1e-7 drawing-unit absolute tolerance',
        generated_native_correspondence=True)


def verify_airflow_review(output, settings, native):
    """Replay the configured check against the saved native export and pin its DWG."""
    if 'flow_labels' not in settings:
        if 'airflow_review' in native:
            raise ValueError('Unexpected native airflow review')
        return
    check = settings['flow_labels']
    basis = output / 'airflow-source.json'
    if json.loads(basis.read_bytes()) != check['source']:
        raise ValueError('Saved airflow design basis differs from publication settings')
    receipt = output / 'airflow-review.json'
    expected = dict(status='pass', receipt_sha256=digest(receipt),
                    dwg_sha256=digest(output / 'Supply Air Distribution.dwg'))
    if native.get('airflow_review') != expected:
        raise ValueError('Native airflow review or DWG identity differs')
    replay = duct_flow_labels.run(output / 'reopened/source-export.dxf', basis, check['binding'])
    if replay['status'] != 'pass' or replay != json.loads(receipt.read_bytes()):
        raise ValueError('Native airflow review differs from independent replay')


def run(source,settings,output,exe,*,inherited_source_sha256=None):
    source,settings,output,exe=map(lambda p:Path(p).resolve(),(source,settings,output,exe))
    if output.exists() or any(output==p or output in p.parents for p in (source,settings,exe)):
        raise ValueError('New isolated output required')
    if source.suffix.lower()!='.dxf' or not exe.is_file():raise ValueError('Prepared DXF and explicit AutoCAD executable required')
    pins={str(p):digest(p) for p in (source,settings,exe)}
    spec=json.loads(settings.read_text(encoding='utf-8-sig'))
    if inherited_source_sha256 is not None:
        if 'source_sha256' in spec:raise ValueError('Inherited drawing hash cannot be overridden')
        if pins[str(source)]!=inherited_source_sha256:raise ValueError('Inherited drawing producer changed')
        spec['source_sha256']=inherited_source_sha256
    if set(spec) - {'flow_labels'} != {'source_sha256','layers','sheet'} or spec['source_sha256']!=pins[str(source)]:
        raise ValueError('Exact source hash, layers and sheet settings required')
    if 'flow_labels' in spec:
        check = spec['flow_labels']
        if (not isinstance(check, dict) or set(check) != {'source', 'binding'}
                or not isinstance(check['source'], dict) or not isinstance(check['binding'], dict)
                or not workspace.intake_output(output)):
            raise ValueError('Expected independent flow source, inline layer binding and project output')
    sheet = spec['sheet']
    scoped_plot_checks = isinstance(sheet, dict) and bool(
        {'required_window_handles', 'text_line_clearance'} & sheet.keys())
    if scoped_plot_checks:
        document = ezdxf.readfile(source)
        if 'required_window_handles' in sheet:
            check_window_entities(document, sheet['required_window_handles'], sheet.get('window_drawing_units'))
        if 'text_line_clearance' in sheet:
            check_text_line_clearance(document, sheet['text_line_clearance'])
    compare(source,source,spec['layers'])
    output.mkdir(parents=True);copied=output/'Supply Air Distribution.dxf';shutil.copyfile(source,copied)
    dwg=output/'Supply Air Distribution.dwg';script=output/'save.scr'
    condition=f'(= (strcase (vl-string-translate (chr 92) "/" (strcat (getvar "DWGPREFIX") (getvar "DWGNAME")))) (strcase {lisp_string(copied)}))'
    script.write_text(f'(if {condition} (progn (setvar "FILEDIA" 0) (setvar "CMDDIA" 0) (command "_.SAVEAS" "2018" {lisp_string(dwg)})))\n_.QUIT\n_Y\n',encoding='ascii')
    execute(exe,copied,script,output/'save.log',120)
    if not dwg.is_file():raise ValueError('Native DWG missing')
    exported=export_dwg(dwg,output/'reopened',exe)
    checked=compare(copied,exported,spec['layers'])
    flow_report = None
    if 'flow_labels' in spec:
        basis = output / 'airflow-source.json'
        basis.write_text(json.dumps(check['source'], indent=2), encoding='utf-8')
        flow_report = duct_flow_labels.run(exported, basis, check['binding'])
        receipt = output / 'airflow-review.json'
        receipt.write_text(json.dumps(flow_report, indent=2), encoding='utf-8')
        if flow_report['status'] != 'pass':
            issues = [row for group in ('sections', 'labels', 'label_coverage') for row in flow_report[group]
                      if row['status'] != 'pass']
            raise ValueError(f"Reopened duct airflow review {flow_report['status']}: {issues}; see {receipt}")
    plot_reference = exported if scoped_plot_checks else copied
    plotted=plot(dwg,plot_reference,sheet,output/'Supply Air Distribution.pdf',exe)
    if any(digest(Path(p))!=sha for p,sha in pins.items()) or digest(copied)!=pins[str(source)]:
        raise ValueError('Source, settings, runtime or copied DXF changed')
    result=dict(inputs=pins,native_reopen_pass=True,generated_geometry=checked,plot=plotted,
                scope='Explicit generated-layer native correspondence and physical plot reference; base-building semantic fidelity, routing and engineering acceptance separate',
                plot_visual_review='pending',design_accepted=False)
    if flow_report is not None:
        result['airflow_review'] = dict(status='pass', receipt_sha256=digest(receipt), dwg_sha256=digest(dwg))
    (output/'native-sheet.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source');p.add_argument('settings');p.add_argument('--out',required=True);p.add_argument('--autocad',required=True)
    a=p.parse_args();run(a.source,a.settings,a.out,a.autocad)
    print('Native reopening and plot reference checked; actual visual/engineering review pending')
