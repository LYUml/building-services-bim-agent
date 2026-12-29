"""Revise explicit planar terminal symbols,ID labels and centreline flex endpoints."""
import argparse
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import ezdxf
from .air_terminal_drawing import inspect
from .cad_intake import METRES_PER_UNIT
from .source_refs import file_hash as digest
from .duct_sheet import snapshot


def run(drawing,old_allocation,new_allocation,duct_project,binding,settings,output):
    paths=[Path(p).resolve() for p in (drawing,old_allocation,new_allocation,duct_project,binding,settings)]
    output=Path(output).resolve()
    pins={str(p):digest(p) for p in paths}
    from . import air_terminal_drawing,air_tree_flow,duct_sheet
    for module in (air_terminal_drawing,air_tree_flow,duct_sheet):pins[str(Path(module.__file__).resolve())]=digest(Path(module.__file__))
    pins[str(Path(__file__).resolve())]=digest(Path(__file__))
    if output.exists() or any(output==Path(p) or output in Path(p).parents for p in pins):raise ValueError('New revision output separate from all source files required')
    old,new,project,spec,config=[json.loads(p.read_text(encoding='utf-8-sig')) for p in paths[1:]]
    if set(config)!={'layers','labels','basis'} or not isinstance(config['basis'],str) or not config['basis'].strip():raise ValueError('Explicit layers,ID-label bindings and revision basis required')
    if spec.get('source_sha256')!=pins[str(paths[0])]:raise ValueError('Original drawing binding hash differs')
    if old['load']!=new['load'] or old['turndown']!=new['turndown']:raise ValueError('Position-only revision cannot replace source load or turndown')
    for allocation in (old,new):
        if not math.isclose(math.fsum(t['maximum_flow_L_s'] for t in allocation['terminals']),allocation['load']['supply_flow_L_s'],rel_tol=1e-12):
            raise ValueError('Terminal allocation must conserve the unchanged total airflow')
    old_points={t['id']:t['center_m'] for t in old['terminals']};new_points={t['id']:t['center_m'] for t in new['terminals']}
    if len(old_points)!=len(old['terminals']) or len(new_points)!=len(new['terminals']) or set(old_points)!=set(new_points):raise ValueError('Exact unique original/new terminal identity coverage required')
    if set(config['labels'])!=set(old_points):raise ValueError('Complete explicit terminal ID-label inventory required')
    doc=ezdxf.readfile(paths[0]);before=snapshot(doc)
    prior=inspect(doc,old,project['tree'],spec,config['layers']);scale=METRES_PER_UNIT[doc.units]
    routes={r['terminal']:r for g in prior['groups'] for r in g['routes']}
    used=set();allowed=set();changes=[]
    for tid,point in old_points.items():
        label=config['labels'][tid]
        if not isinstance(label,dict) or set(label)!={'handle','expected_text'} or label['expected_text']!=tid:raise ValueError('Exact original ID label required')
        entity=doc.entitydb.get(label['handle'])
        if entity is None or entity.dxftype()!='TEXT' or entity.dxf.handle not in before or entity.dxf.handle in used or entity.dxf.text!=tid:
            raise ValueError('Unique modelspace TEXT ID label correspondence required')
        used.add(entity.dxf.handle)
        new_point=new_points[tid]
        if len(new_point)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in new_point):raise ValueError('Finite new planar metre centre required')
        dx,dy=[(v-u)/scale for u,v in zip(point,new_point)]
        if dx==0 and dy==0:continue
        route=routes[tid];panel=doc.entitydb[route['terminal_handle']];flex=doc.entitydb[route['flex_handle']]
        saved_endpoint = tuple(route['saved_terminal_endpoint_m'])
        for attribute in ('start', 'end'):
            endpoint = flex.dxf.get(attribute)
            if tuple(v * scale for v in endpoint) == saved_endpoint:
                flex.dxf.set(attribute, endpoint + (dx, dy, 0))
                break
        else:
            raise ValueError('Flex endpoint does not match original terminal')
        # Explicit XY vertices avoid introducing default elevation/extrusion
        # attributes that ezdxf legitimately omits again during serialization.
        panel.set_points([(x+dx,y+dy,start_width,end_width,bulge) for x,y,start_width,end_width,bulge in panel.get_points()])
        entity.translate(dx,dy,0)
        handles=[panel.dxf.handle,flex.dxf.handle,entity.dxf.handle]
        if allowed.intersection(handles):raise ValueError('Changed terminal geometry bindings overlap')
        allowed.update(handles);changes.append(dict(terminal=tid,old_center_m=point,new_center_m=new_point,handles=handles))
    after=snapshot(doc)
    if set(before)!=set(after) or any(tags!=after[h] for h,tags in before.items() if h not in allowed):raise ValueError('Unbound source entity changed during terminal revision')
    revised=inspect(doc,new,project['tree'],spec,config['layers'])
    if any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Terminal revision source changed during preparation')
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.terminal-revision-', dir=output.parent) as temporary:
        stage = Path(temporary) / 'revision'
        stage.mkdir()
        target = stage / 'Supply Air Distribution.dxf'
        serialized = snapshot(doc, for_write=True)
        doc.saveas(target)
        drawing_hash = digest(target)
        reopened = ezdxf.readfile(target)
        if snapshot(reopened)!=serialized:raise ValueError('Saved terminal revision differs from expected entities')
        saved=inspect(reopened,new,project['tree'],spec,config['layers'])
        if saved!=revised:raise ValueError('Saved terminal/group/route correspondence differs')
        result=dict(inputs=pins,dxf_sha256=drawing_hash,changes=changes,changed_entity_count=len(allowed),unchanged_unbound_modelspace=True,
            old_correspondence=prior,new_correspondence=saved,basis=config['basis'],saved_dxf_correspondence=True,
            native_reopen_pass=False,plot_visual_review='pending',design_accepted=False,
            scope='Explicit planar terminal symbol and ID-label translation;straight flex centreline endpoint revision only. Original rigid/VAV geometry and other entities preserved. New airflow sizing,native drawing,physical flex/products,elevations,obstacles and full engineering review remain separate.')
        (stage/'revision.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        if digest(target) != drawing_hash or any(digest(Path(p)) != sha for p,sha in pins.items()):
            raise ValueError('Terminal revision source or output changed during saved verification')
        if output.exists():
            raise FileExistsError('Terminal revision output appeared during verification')
        stage.rename(output)
    return result


def publish(drawing, old_allocation, new_allocation, duct_project, binding, settings,
            native_settings, output, autocad):
    """Deliver a revised terminal layout and its recalculated native duct sheet."""
    from . import air_terminal_drawing, duct_flow_labels, duct_schedule, duct_sheet, duct_sheet_native, workspace

    inputs = [Path(path).resolve() for path in
              (drawing, old_allocation, new_allocation, duct_project, binding, settings, native_settings)]
    drawing, old_allocation, new_allocation, duct_project, binding, settings, native_settings = inputs
    output, autocad = Path(output).resolve(), Path(autocad).resolve()
    if not all(workspace.allowed(path) for path in inputs) or not workspace.intake_output(output):
        raise ValueError('Explicit selected project inputs and output workspace required')
    if not autocad.is_file():
        raise ValueError('Explicit AutoCAD Core Console executable required')
    if output.exists() or any(output == path or output in path.parents for path in [*inputs, autocad]):
        raise ValueError('New delivery output separate from all sources required')

    pins = {str(path): digest(path) for path in inputs}
    config, spec, native = [json.loads(path.read_text(encoding='utf-8-sig'))
                            for path in (settings, binding, native_settings)]
    if 'source_sha256' in native:
        raise ValueError('Native settings inherit the revised sheet drawing hash')
    if 'flow_labels' in native:
        check = native['flow_labels']
        if not isinstance(check, dict) or set(check) != {'source', 'binding'}:
            raise ValueError('Explicit native airflow source and binding required')
        source_tree = check['source']['tree']
        project_tree = json.loads(duct_project.read_text(encoding='utf-8-sig'))['tree']
        terminals = json.loads(new_allocation.read_text(encoding='utf-8-sig'))['terminals']
        for tree in (source_tree, project_tree):
            if not isinstance(tree, dict):
                raise ValueError('Explicit airflow and schedule trees required')
        if (source_tree['root'] != project_tree['root']
                or sorted(source_tree['sections'], key=lambda row: row['id'])
                != sorted(project_tree['sections'], key=lambda row: row['id'])
                or {node: set(ids) for node, ids in source_tree['leaf_terminals'].items()}
                != {node: set(ids) for node, ids in project_tree['leaf_terminals'].items()}
                or sorted((row['id'], row['maximum_flow_L_s']) for row in check['source']['terminals'])
                != sorted((row['id'], row['maximum_flow_L_s']) for row in terminals)):
            raise ValueError('Independent airflow basis must match the revised terminal demands and duct tree')
        tolerance = check['binding']['endpoint_tolerance_m']
        if type(tolerance) not in (int, float) or not math.isfinite(tolerance) or tolerance <= 0:
            raise ValueError('Positive finite airflow endpoint tolerance required')
        nodes = check['source']['nodes_m']
        for section in spec['sections'].values():
            for end in ('from', 'to'):
                if math.dist(duct_flow_labels.point(nodes[section[f'{end}_node']]), section[f'{end}_m']) > tolerance:
                    raise ValueError('Independent airflow port coordinates differ from the bound duct section endpoints')
    revision = run(drawing, old_allocation, new_allocation, duct_project, binding, settings,
                   output / 'revision')
    revised = output / 'revision' / 'Supply Air Distribution.dxf'
    if digest(revised) != revision['dxf_sha256']:
        raise ValueError('Revised drawing changed before schedule handoff')
    doc = ezdxf.readfile(revised)
    labels = {row['handle'] for row in config['labels'].values()}
    cells = {cell['handle'] for section in spec['sections'].values() for cell in section.get('cells', [])}
    if labels & cells:
        raise ValueError('Terminal ID labels and schedule cells must bind separate entities')
    required_layers = set(config['layers'].values()) | {doc.entitydb[handle].dxf.layer for handle in labels}
    if any(handle not in doc.entitydb for handle in cells):
        raise ValueError('Missing bound schedule cell in revised drawing')
    required_layers.update(doc.entitydb[handle].dxf.layer for handle in cells)
    if 'flow_arrows' in spec:
        required_layers.add(spec['flow_arrows']['layer'])
    if not isinstance(native.get('layers'), list) or any(not isinstance(layer, str) for layer in native['layers']):
        raise ValueError('Explicit native review layers required')
    missing_layers = required_layers.difference(native['layers'])
    if missing_layers:
        raise ValueError(f'Native review must cover terminal, label and schedule layers: {sorted(missing_layers)}')

    schedule = duct_schedule.run(duct_project, output / 'schedule', allocation_path=new_allocation,
                                 allocation_sha256=pins[str(new_allocation)])
    if schedule['status'] != 'pass':
        raise ValueError(f"Revised duct schedule failed: {output / 'schedule' / 'results.json'}")
    schedule_file = output / 'schedule' / 'results.json'
    spec.pop('schedule_sha256', None)
    spec['source_sha256'] = revision['dxf_sha256']
    sheet_binding = output / 'sheet-binding.json'
    sheet_binding.write_text(json.dumps(spec, indent=2), encoding='utf-8')
    schedule_hash = digest(schedule_file)
    sheet = duct_sheet.run(revised, schedule_file, sheet_binding, output / 'sheet',
                           inherited_schedule_sha256=schedule_hash)
    if sheet['inputs'][str(revised)] != revision['dxf_sha256']:
        raise ValueError('Sheet input differs from verified terminal revision')

    native_output = output / 'native'
    prepared = output / 'sheet' / 'Supply Air Distribution.dxf'
    publication = duct_sheet_native.run(prepared, native_settings, native_output, autocad,
                                        inherited_source_sha256=sheet['dxf_sha256'])
    reopened = native_output / 'reopened' / 'source-export.dxf'
    connections_file = output / 'terminal-connections.json'
    connections = air_terminal_drawing.run(reopened, new_allocation, duct_project, binding,
                                           connections_file, layers=config['layers'])
    if (any(digest(Path(path)) != sha for path, sha in pins.items())
            or digest(reopened) != connections['inputs'][str(reopened)]
            or digest(schedule_file) != schedule_hash):
        raise ValueError('Delivery inputs changed during terminal revision')

    products = dict(dwg=native_output / 'Supply Air Distribution.dwg',
                    pdf=native_output / 'Supply Air Distribution.pdf', reopened_dxf=reopened,
                    schedule=schedule_file, terminal_connections=connections_file,
                    native_receipt=native_output / 'native-sheet.json', revision_receipt=output / 'revision' / 'revision.json')
    result = dict(inputs=pins, artifacts={name: dict(path=path.relative_to(output).as_posix(), sha256=digest(path))
                                         for name, path in products.items()},
                  revised_terminal_count=len(revision['changes']), changed_terminal_entity_count=revision['changed_entity_count'],
                  verified_terminal_count=connections['terminal_count'], native_reopen_pass=publication['native_reopen_pass'],
                  airflow_review=publication.get('airflow_review', dict(status='not_requested')),
                  plot_visual_review=publication['plot_visual_review'], design_accepted=False)
    with (output / 'terminal-delivery.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('drawing','old_allocation','new_allocation','duct_project','binding','settings'):p.add_argument(name)
    p.add_argument('--out',required=True);a=p.parse_args()
    r=run(a.drawing,a.old_allocation,a.new_allocation,a.duct_project,a.binding,a.settings,a.out)
    print(len(r['changes']),'terminals revised in saved DXF;native and engineering acceptance pending')
