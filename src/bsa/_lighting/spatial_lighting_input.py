"""Classified office lighting bases for verified neutral spaces."""
import copy

from .regulations import evaluate


def prepare(result,bases,pack):
    if result['execution']['status']!='completed' or result['payload_schema'] not in ('bsa.spatial-boxes/1','bsa.spatial-polygons/1'):raise ValueError('Completed supported neutral spaces required')
    if result['payload_schema']=='bsa.spatial-polygons/1':
        from .module_contract import validate
        validate(result['payload'])
    if not pack.get('rules') or any(r['method']!='office_lighting_power_density' for r in pack['rules']):raise ValueError('Only the existing office LPD rule method is supported')
    spaces={s['id']:s for s in result['payload']['spaces']}
    if not isinstance(bases,dict) or set(bases)!=set(spaces):raise ValueError('Explicit lighting bases must cover every neutral space exactly')
    projects={};ids=set()
    for guid,space in spaces.items():
        basis=bases[guid]
        if not isinstance(basis,dict) or set(basis)!={'jurisdiction','rule_pack','edition_decisions','facts','lighting_space'}:raise ValueError('Exact sourced lighting basis required')
        if basis['jurisdiction']!=pack['jurisdiction'] or basis['rule_pack']!=pack['id']:raise ValueError('Explicit matching jurisdiction and rule pack required')
        if not isinstance(basis['lighting_space'],dict) or set(basis['lighting_space'])!={'luminaires'}:raise ValueError('Lighting basis must not repeat or replace inherited area')
        lights=basis['lighting_space']['luminaires']
        if not isinstance(lights,list):raise ValueError('Declared luminaire inventory required')
        for light in lights:
            if not isinstance(light,dict) or not isinstance(light.get('id'),str) or not light['id'] or light['id'] in ids:raise ValueError('Unique luminaire identities across all spaces required')
            ids.add(light['id'])
        project=copy.deepcopy(basis)
        project['lighting_space']['internal_floor_area']=dict(value=space['floor_area_m2'],unit='m2',
            source='Geometry-derived neutral saved-space '+guid+';statutory internal-area applicability requires the separate sourced fact')
        projects[guid]=project
    return projects


def assess(data, projects, sources):
    checks = {guid: evaluate(data, project, sources) for guid, project in projects.items()}
    exceeded = any(c['status'] == 'review_required' for r in checks.values() for c in r['checks'])
    passed = all(r['supported_checks_pass'] for r in checks.values())
    return checks, 'fail' if exceeded else 'pass' if passed else 'pending'
