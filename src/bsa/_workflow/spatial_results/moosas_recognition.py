"""Check recognized MOOSAS rooms against the saved surface model and source expectations."""
from pathlib import Path

from ..module_contract import read_json, validate
from ..source_refs import file_hash as digest

EVIDENCE_METHODS = ('spatial_results/__init__.py', 'providers/moosas_recognition.py')
PIN='dbf4eb6ed955a1ba9d5052ed0e1d4a9f3411a66c'
CAPABILITY='spatial.surface-room-recognition'
PAYLOAD='bsa.spatial-polygons/1'
DESCRIPTION=dict(id='moosas.surface-room-recognition',version='1',license='Apache-2.0',upstream_commit=PIN)
ACCEPTANCE_SCOPE='Declared polygonal room boundary,height and elevation correspondence only;architectural interpretation,thermal/MEP/regulatory readiness and full acceptance remain pending'


def validate_request(request):
    if request['capability']!=CAPABILITY or set(request['sources']) not in ({'geometry','expectations'},{'geometry','expectations','ifc_source'}):
        raise ValueError('Surface recognition requires exact geometry/expectations sources')


def projection(request,paths,report):
    from ..spatial_recognition_check import check

    expected=read_json(paths['expectations'])
    if set(expected)!={'source_sha256','classification','length_unit','expected','length_tolerance_m','area_tolerance_m2'} or expected['source_sha256']!=digest(paths['geometry']) or expected['length_unit']!='m' or not isinstance(expected['classification'],str) or not expected['classification'].strip():
        raise ValueError('Exact metre source expectations bound to geometry required')
    for room in expected['expected']:
        if set(room)!={'id','boundary_vertices','height_m','floor_elevation_m'}:raise ValueError('Exact source room boundary,height and floor elevation required')
    if 'ifc_source' in paths:
        from ..ifc_space_surfaces import prepare
        text,declaration,_=prepare(paths['ifc_source'],length_tolerance_m=expected['length_tolerance_m'],area_tolerance_m2=expected['area_tolerance_m2'])
        if text.encode('utf-8')!=paths['geometry'].read_bytes() or declaration!=expected:raise ValueError('Recognition inputs differ from saved IFC source replay')
    if report['execution']!='completed' or not report['saved_reload_matches'] or report['point_grid_m']!=1e-9 or report['point_grid_restored'] is not True or report['simulation_executed'] is not False or report['upstream_commit']!=PIN:
        raise ValueError('Completed pinned geometry-only recognition/reload required')
    assessment=check(report['spaces'],expected['expected'],length_tolerance_m=expected['length_tolerance_m'],area_tolerance_m2=expected['area_tolerance_m2'])
    if not assessment['source_geometry_matches']:raise ValueError('Recognized spaces differ from source geometry expectations')
    spaces={r['id']:r for r in report['spaces']};rows=[]
    for row in assessment['rooms']:
        r=spaces[row['matching_ids'][0]]
        rows.append(dict(id=row['source_id'],recognized_id=r['id'],boundary_vertices=r['boundary_vertices'],floor_area_m2=r['area_m2'],height_m=r['height_m'],floor_elevation_m=r['floor_elevation_m']))
    return validate(dict(schema=PAYLOAD,coordinate_frame=request['coordinate_frame'],units=dict(length='m',area='m2'),spaces=rows,point_grid_m=1e-9,source_geometry_matches=True,simulation_ready=False,design_accepted=False))


def verify_evidence(result,result_path):
    if result['execution']['status']!='completed':return
    request_path=Path(result['request']['path']);request=read_json(request_path)
    paths={k:(request_path.parent/v['path']).resolve() for k,v in request['sources'].items()}
    report=read_json(Path(result_path).parent/'recognition/probe.json')
    if any(result['inputs'].get(p)!=sha for p,sha in report['inputs'].items()):raise ValueError('Recognition source/method pins differ')
    if report['inputs'].get(str(paths['geometry']))!=digest(paths['geometry']):raise ValueError('Recognition input identity differs')
    for name,sha in report['artifacts'].items():
        path=(Path(result_path).parent/'recognition'/name).resolve()
        if not path.is_relative_to(Path(result_path).parent/'recognition') or digest(path)!=sha:raise ValueError('Recognition artifact identity differs')
    if projection(request,paths,report)!=result['payload']:raise ValueError('Spatial polygon payload differs from source check')
