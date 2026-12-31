"""Rebuild polygon spaces from the original IFC and compare the saved audit."""
from pathlib import Path

from bsa import module_source
from ..module_contract import read_json, validate
from ..source_refs import file_hash as digest

EVIDENCE_METHODS = ('spatial_results/__init__.py', 'providers/ifc_polygon_spaces.py')
CAPABILITY='spatial.ifc-room-recognition'
PAYLOAD='bsa.spatial-polygons/1'
DESCRIPTION=dict(id='ifcopenshell.polygon-spaces',version='0.8.5',license='LGPL-3.0-or-later')
ACCEPTANCE_SCOPE='Saved IFC vertical polygon-space body correspondence only;architectural interpretation,thermal/MEP/regulatory readiness and full acceptance remain pending'


def validate_request(request):
    if request['capability']!=CAPABILITY or set(request['sources'])!={'ifc','settings'}:
        raise ValueError('Native polygon spaces require exact ifc/settings sources')


def calculate(request,paths):
    from ..ifc_space_surfaces import prepare,read_settings
    _,declaration,audit=prepare(paths['ifc'],**read_settings(paths['settings']))
    metadata={s['guid']:s for s in audit['spaces']}
    payload=validate(dict(schema=PAYLOAD,coordinate_frame=request['coordinate_frame'],units=dict(length='m',area='m2'),
        spaces=[dict(id=r['id'],recognized_id=r['id'],boundary_vertices=r['boundary_vertices'],floor_area_m2=metadata[r['id']]['floor_area_m2'],height_m=r['height_m'],floor_elevation_m=r['floor_elevation_m']) for r in declaration['expected']],
        point_grid_m=None,source_geometry_matches=True,simulation_ready=False,design_accepted=False))
    return dict(native_audit=audit,payload=payload)


def verify_evidence(result,result_path):
    if result['execution']['status']!='completed':return
    request_path=Path(result['request']['path']);request=read_json(request_path)
    paths={k:(request_path.parent/v['path']).resolve() for k,v in request['sources'].items()}
    report=read_json(Path(result_path).parent/'native-space-audit.json')
    expected=calculate(request,paths)
    if expected!=report or report['payload']!=result['payload']:raise ValueError('Native polygon space evidence differs from saved-source replay')
    for name in ('ifc_space_surfaces.py','solid_clash.py'):
        p=module_source(name)
        if result['inputs'].get(str(p))!=digest(p):raise ValueError('Native polygon method evidence differs')
