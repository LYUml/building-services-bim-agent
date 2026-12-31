"""Allocate inherited supply flows to the declared terminal positions in each room."""
import math

from shapely.geometry import Polygon, box, mapping

from . import air_allocation
from .module_contract import validate


def room_boundary(schema, space):
    if schema == 'bsa.spatial-polygons/1':
        return Polygon(space['boundary_vertices']).normalize()
    x, y, _ = space['origin_m']
    width, depth, _ = space['size_m']
    return box(x, y, x + width, y + depth).normalize()


def prepare(balance,producer,bases):
    if producer['execution']['status']!='completed' or producer['payload_schema'] not in ('bsa.spatial-boxes/1','bsa.spatial-polygons/1'):raise ValueError('Verified supported source spaces required')
    validate(producer['payload'])
    calculated=balance['calculation']['room_balances']
    spaces={s['id']:s for s in producer['payload']['spaces']}
    if set(calculated)!=set(spaces) or not isinstance(bases,dict) or set(bases)!=set(spaces):raise ValueError('Terminal choices must cover every balanced space exactly')
    allocations={};ids=set()
    classes={'given','measured','assumed','secondary_transcription','design_choice'}
    def sourced(row):
        return isinstance(row.get('source'),str) and bool(row['source'].strip()) and isinstance(row.get('classification'),str) and row['classification'] in classes
    for guid,space in spaces.items():
        basis=bases[guid]
        if not isinstance(basis,dict) or set(basis)!={'terminals','turndown'}:raise ValueError('Exact terminal choices and sourced turndown required;replacement flows/areas forbidden')
        turn=basis['turndown']
        if not isinstance(turn,dict) or set(turn)!={'value','unit','source','classification'} or turn['unit']!='1' or not sourced(turn):raise ValueError('Source-classified dimensionless turndown required')
        if not isinstance(basis['terminals'],list) or not basis['terminals']:raise ValueError('At least one declared terminal required per space')
        for terminal in basis['terminals']:
            if not isinstance(terminal,dict) or set(terminal)!={'id','center_m','unit','source','classification'} or terminal['unit']!='m' or not sourced(terminal) or not isinstance(terminal['id'],str) or not terminal['id'].strip() or terminal['id'] in ids:raise ValueError('Unique source-classified metre terminal IDs/centres required across spaces')
            ids.add(terminal['id'])
        boundary = room_boundary(producer['payload_schema'], space)
        result=air_allocation.prepare(mapping(boundary),[{k:t[k] for k in ('id','center_m')} for t in basis['terminals']],calculated[guid]['inputs'],turn['value'])
        if result['load']!=calculated[guid]:raise ValueError('Terminal allocation changed inherited room thermal/flow inputs')
        allocations[guid]=dict(allocation=result,design_basis=basis,floor_elevation_m=space['floor_elevation_m'] if producer['payload_schema']=='bsa.spatial-polygons/1' else space['origin_m'][2])
    maximum=math.fsum(t['maximum_flow_L_s'] for r in allocations.values() for t in r['allocation']['terminals'])
    minimum=math.fsum(t['minimum_flow_L_s'] for r in allocations.values() for t in r['allocation']['terminals'])
    if not math.isclose(maximum,balance['calculation']['totals']['supply_flow_L_s'],rel_tol=1e-10):raise ValueError('Whole-space terminal maximum flows do not conserve inherited total')
    return dict(schema='bsa.spatial-air-allocation/1',coordinate_frame=producer['payload']['coordinate_frame'],units=dict(length='m',area='m2',flow='L/s'),rooms=allocations,maximum_flow_L_s=maximum,minimum_flow_L_s=minimum,terminal_count=len(ids),simulation_executed=False,
        ADPI_verified=False,installed_geometry_verified=False,design_accepted=False,
        scope='Declared planar terminal design choices and nearest-centre area/flow allocation only;not air coverage,ADPI,flex/duct routing or installed design acceptance')
