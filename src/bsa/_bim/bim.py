"""Source-backed IFC4 MEP envelopes and explicit straight circular wall solids."""
import argparse
import json
import math
import uuid
from pathlib import Path
from .source_refs import file_hash as digest
from .engine import ProjectError
from . import circular_geometry as circular
from . import circular_elbow as elbow
from . import rectangular_geometry as rectangular
from . import rectangular_elbow

CONCEPT_SCOPE='axis-aligned concept space envelopes'
_WALLS = {module.WALL: module for module in (circular, elbow, rectangular, rectangular_elbow)}

CLASSES={'IfcLightFixture','IfcOutlet','IfcElectricDistributionBoard','IfcAirTerminal',
         'IfcFan','IfcPump','IfcPipeSegment','IfcDuctSegment','IfcSensor',
         'IfcUnitaryEquipment','IfcPipeFitting','IfcDuctFitting','IfcFireSuppressionTerminal','IfcSanitaryTerminal'}


def validate(p):
    if not isinstance(p,dict) or p.get('geometry_scope') not in ('axis-aligned bounding envelopes',CONCEPT_SCOPE,circular.MIXED_SCOPE,elbow.SCOPE,rectangular.SCOPE,rectangular_elbow.SCOPE):
        raise ProjectError('explicit bounding-envelope geometry scope required')
    if not isinstance(p.get('name'),str) or not p['name'].strip():raise ProjectError('name required')
    if 'project_uuid' in p:
        try:
            if not isinstance(p['project_uuid'],str) or str(uuid.UUID(p['project_uuid']))!=p['project_uuid']:raise ValueError()
        except (ValueError,AttributeError):raise ProjectError('project_uuid must be a canonical project namespace UUID')
    sources=p.get('sources')
    if not isinstance(sources,dict) or not sources or any(not isinstance(v,str) or not v.strip() for v in sources.values()):
        raise ProjectError('source descriptions required')
    def sourced(row):
        if not isinstance(row,dict) or not isinstance(row.get('source'),str) or row['source'] not in sources:
            raise ProjectError('every space/system/device/port/connection needs a known source')
        properties=row.get('properties',{})
        if not isinstance(properties,dict):raise ProjectError('additional properties must be a dictionary')
        for key,value in properties.items():
            if not isinstance(key,str) or not key or key in ('Source','InputID','GeometryScope','BodyShape','ElectricalInput_kW'):
                raise ProjectError('invalid or reserved property name')
            if type(value) not in (str,int,float,bool) or (type(value) in (int,float) and not math.isfinite(value)):
                raise ProjectError('properties must be finite scalar values')
    def vector(row,key,positive=False):
        v=row.get(key)
        if not isinstance(v,list) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or (positive and x<=0) for x in v):
            raise ProjectError(f'{key}: three finite SI coordinates/dimensions required')
    def collection(key):
        rows=p.get(key)
        if not isinstance(rows,list) or not rows and not (p['geometry_scope']==CONCEPT_SCOPE and key in ('systems','devices')):raise ProjectError(f'nonempty {key} required')
        ids=set()
        for r in rows:
            sourced(r)
            if not isinstance(r.get('id'),str) or not r['id'].strip() or r['id'] in ids:
                raise ProjectError(f'unique {key} IDs required')
            ids.add(r['id'])
        return {r['id']:r for r in rows}
    spaces,systems,devices=(collection(k) for k in ('spaces','systems','devices'))
    for row in spaces.values():vector(row,'origin_m');vector(row,'size_m',True)
    if p['geometry_scope']==CONCEPT_SCOPE:
        if p['systems'] or p['devices'] or p.get('connections') or p.get('floor_area_basis')!='gross concept footprint; no deductions':raise ProjectError('concept spaces require empty MEP collections and explicit gross-footprint area basis')
        storeys=collection('storeys');levels=set()
        for row in storeys.values():
            z,h=row.get('elevation_m'),row.get('height_m')
            if type(z) not in (int,float) or not math.isfinite(z) or type(h) not in (int,float) or not math.isfinite(h) or h<.001 or z in levels:raise ProjectError('distinct finite storey levels and positive heights required')
            levels.add(z)
        for row in spaces.values():
            if row.get('storey') not in storeys:raise ProjectError('concept space requires known storey')
            level=storeys[row['storey']]
            if not math.isclose(row['origin_m'][2],level['elevation_m'],abs_tol=1e-8,rel_tol=0) or not math.isclose(row['size_m'][2],level['height_m'],abs_tol=1e-8,rel_tol=0):raise ProjectError('concept space/storey elevation and height differ')
        if set(row['storey'] for row in spaces.values())!=set(storeys):raise ProjectError('every concept storey needs a space')
        rows=list(spaces.values())
        for i,a in enumerate(rows):
            for b in rows[i+1:]:
                overlap=[min(a['origin_m'][k]+a['size_m'][k],b['origin_m'][k]+b['size_m'][k])-max(a['origin_m'][k],b['origin_m'][k]) for k in range(3)]
                if all(v>1e-8 for v in overlap):raise ProjectError('concept space volumes overlap')

    for row in systems.values():
        if row.get('predefined_type') not in ('ELECTRICAL','LIGHTING','VENTILATION','AIRCONDITIONING','CHILLEDWATER','CONDENSERWATER','HEATING','DOMESTICCOLDWATER','DOMESTICHOTWATER','DRAINAGE','FIREPROTECTION'):
            raise ProjectError('unsupported distribution system type')
    ports={}
    for d in devices.values():
        if not isinstance(d.get('ifc_class'),str) or d['ifc_class'] not in CLASSES:raise ProjectError('unsupported MEP device class')
        if not isinstance(d.get('space'),str) or not isinstance(d.get('system'),str) or d['space'] not in spaces or d['system'] not in systems:raise ProjectError('unknown space or system')
        if 'rotation' in d:raise ProjectError('rotation is not supported by this envelope adapter')
        vector(d,'origin_m');vector(d,'size_m',True)
        space=spaces[d['space']]
        for o,size,so,ss in zip(d['origin_m'],d['size_m'],space['origin_m'],space['size_m']):
            if o<so-1e-8 or o+size>so+ss+1e-8:raise ProjectError(f'device {d["id"]} lies outside its space')
        if 'electrical_kw' in d and (type(d['electrical_kw']) not in (int,float) or not math.isfinite(d['electrical_kw']) or d['electrical_kw']<0):
            raise ProjectError('electrical_kw must be finite and nonnegative')
        ps=d.get('ports',[])
        if not isinstance(ps,list):raise ProjectError('ports must be a list')
        for port in ps:
            sourced(port);vector(port,'offset_m')
            if not isinstance(port.get('id'),str) or not port['id'] or '.' in port['id']:raise ProjectError('port id required without dot')
            key=d['id']+'.'+port['id']
            if key in ports or port.get('direction') not in ('SOURCE','SINK','SOURCEANDSINK'):raise ProjectError('unique directed or explicit bidirectional ports required')
            ports[key]=(d,port)
        shape=d.get('body_shape','bounding envelope')
        if shape not in ('bounding envelope',circular.WALL,elbow.WALL,rectangular.WALL,rectangular_elbow.WALL):raise ProjectError('unsupported explicit body_shape')
        if shape==rectangular_elbow.WALL:
            if p['geometry_scope']!=rectangular_elbow.SCOPE:raise ProjectError('rectangular bends require explicit geometry scope')
            rectangular_elbow.specification(d)
        if shape==rectangular.WALL:
            if p['geometry_scope'] not in (rectangular.SCOPE,rectangular_elbow.SCOPE):raise ProjectError('rectangular walls require explicit geometry scope')
            rectangular.specification(d)
        if shape==circular.WALL:
            if p['geometry_scope'] not in (circular.MIXED_SCOPE,elbow.SCOPE):raise ProjectError('circular bodies require explicit mixed geometry scope')
            circular.specification(d)
        if shape==elbow.WALL:
            if p['geometry_scope']!=elbow.SCOPE:raise ProjectError('elbows require explicit fitting geometry scope')
            elbow.specification(d)
    connections=p.get('connections',[])
    if not isinstance(connections,list):raise ProjectError('connections must be list')
    used=set()
    for c in connections:
        sourced(c)
        if not isinstance(c.get('from'),str) or not isinstance(c.get('to'),str) or c['from'] not in ports or c['to'] not in ports:raise ProjectError('unknown connection endpoint')
        a,ap=ports[c['from']];b,bp=ports[c['to']]
        if a['id']==b['id'] or a['system']!=b['system'] or (ap['direction'],bp['direction']) not in (('SOURCE','SINK'),('SOURCEANDSINK','SOURCEANDSINK')):
            raise ProjectError('connections require source-to-sink or two bidirectional ports between distinct devices in the same system')
        if c['from'] in used or c['to'] in used:raise ProjectError('port connected more than once')
        used.update((c['from'],c['to']))
    return p


def inspect_spaces(model,source):
    """Check a saved concept model against an independently supplied declaration."""
    from .ifc_concept_spaces import readback
    p=validate(source)
    if p['geometry_scope']!=CONCEPT_SCOPE:raise ProjectError('explicit concept space scope required')
    return readback(model,p)


def _source(project):
    before = digest(project)
    return before, validate(json.loads(project.read_text(encoding='utf-8-sig')))


def _identities(project):
    if not project.get('project_uuid'):
        return None
    import ifcopenshell

    namespace = uuid.UUID(project['project_uuid'])

    def stable_guid(cls, *keys):
        key = json.dumps([cls, *keys], ensure_ascii=False, separators=(',', ':'))
        return ifcopenshell.guid.compress(uuid.uuid5(namespace, key).hex)

    return stable_guid


def _box_mesh(size):
    """The local eight corners and oriented quadrilaterals written by this author."""
    w, d, h = size
    vertices = [(0., 0., 0.), (w, 0., 0.), (w, d, 0.), (0., d, 0.),
                (0., 0., h), (w, 0., h), (w, d, h), (0., d, h)]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return vertices, faces


def _device_properties(project, row):
    values = dict(Source=project['sources'][row['source']], GeometryScope=project['geometry_scope'],
                  InputID=row['id'], BodyShape=row.get('body_shape', 'bounding envelope'))
    values.update(row.get('properties', {}))
    if 'electrical_kw' in row:
        values['ElectricalInput_kW'] = float(row['electrical_kw'])
    return values


def run(project,out):
    import ifcopenshell.api as api
    import numpy as np
    project,out=project.resolve(),out.resolve()
    if out==project or out in project.parents:raise ProjectError('output must not contain input')
    before, p = _source(project)
    out.mkdir(parents=True,exist_ok=False)
    model=api.run('project.create_file',version='IFC4')
    stable_guid = _identities(p)
    def create(cls,name,**kw):
        obj=api.run('root.create_entity',model,ifc_class=cls,name=name,**kw)
        if stable_guid:obj.GlobalId=stable_guid(cls,'Project' if cls=='IfcProject' else name)
        return obj
    pr=create('IfcProject',p['name'])
    unit=api.run('unit.add_si_unit',model,unit_type='LENGTHUNIT')
    units=[unit]
    if any(d.get('body_shape')==rectangular_elbow.WALL for d in p['devices']):units.append(api.run('unit.add_si_unit',model,unit_type='PLANEANGLEUNIT'))
    api.run('unit.assign_unit',model,units=units)
    context=api.run('context.add_context',model,context_type='Model')
    body=api.run('context.add_context',model,context_type='Model',context_identifier='Body',target_view='MODEL_VIEW',parent=context)
    site=create('IfcSite','Site');building=create('IfcBuilding','Building')
    for parent,child in ((pr,site),(site,building)):
        api.run('aggregate.assign_object',model,products=[child],relating_object=parent)
    storeys={}
    if p['geometry_scope']==CONCEPT_SCOPE:
        for row in p['storeys']:
            obj=create('IfcBuildingStorey',row['id']);obj.Elevation=row['elevation_m']
            api.run('aggregate.assign_object',model,products=[obj],relating_object=building)
            matrix=np.eye(4);matrix[2,3]=row['elevation_m']
            api.run('geometry.edit_object_placement',model,product=obj,matrix=matrix)
            storeys[row['id']]=obj
    else:
        storey=create('IfcBuildingStorey','Storey')
        api.run('aggregate.assign_object',model,products=[storey],relating_object=building)
    def props(obj,values):
        ps=api.run('pset.add_pset',model,product=obj,name='BSA_DesignInputs')
        api.run('pset.edit_pset',model,pset=ps,properties=values)
    if p['geometry_scope']==CONCEPT_SCOPE:
        for row in p['storeys']:
            props(storeys[row['id']],dict(Source=p['sources'][row['source']],GeometryScope=CONCEPT_SCOPE,InputID=row['id'],ConceptHeight_m=row['height_m']))
    def box(obj,origin,size):
        vertices, faces = _box_mesh(size)
        rep=api.run('geometry.add_mesh_representation',model,context=body,vertices=[vertices],faces=[faces])
        api.run('geometry.assign_representation',model,product=obj,representation=rep)
        matrix=np.eye(4);matrix[:3,3]=origin
        api.run('geometry.edit_object_placement',model,product=obj,matrix=matrix,is_si=True)
    spaces={};systems={};devices={};ports={}
    for s in p['spaces']:
        obj=create('IfcSpace',s['id']);spaces[s['id']]=obj
        api.run('aggregate.assign_object',model,products=[obj],relating_object=storeys[s['storey']] if p['geometry_scope']==CONCEPT_SCOPE else storey)
        box(obj,s['origin_m'],s['size_m'])
        props(obj,dict(Source=p['sources'][s['source']],GeometryScope=p['geometry_scope'],**(dict(InputID=s['id'],FloorAreaBasis=p['floor_area_basis']) if p['geometry_scope']==CONCEPT_SCOPE else {})))
    for s in p['systems']:
        obj=create('IfcDistributionSystem',s['id'],predefined_type=s['predefined_type']);systems[s['id']]=obj
        props(obj,dict(Source=p['sources'][s['source']],**s.get('properties',{})))
    for d in p['devices']:
        obj=create(d['ifc_class'],d['id']);obj.Tag=d['id'];devices[d['id']]=obj
        api.run('spatial.assign_container',model,products=[obj],relating_structure=spaces[d['space']])
        api.run('system.assign_system',model,products=[obj],system=systems[d['system']])
        wall = _WALLS.get(d.get('body_shape'))
        if wall:
            wall.author(model, body, obj, d)
        else:
            box(obj, d['origin_m'], d['size_m'])
        props(obj, _device_properties(p, d))
        normals = wall.specification(d)['normals'] if wall else None
        for port in d.get('ports',[]):
            objport=api.run('system.add_port',model,element=obj)
            objport.Name=port['id'];objport.FlowDirection=port['direction']
            if stable_guid:objport.GlobalId=stable_guid('IfcDistributionPort',d['id'],port['id'])
            matrix = circular.frame(normals[port['id']]) if wall else np.eye(4)
            matrix[:3,3]=np.array(d['origin_m'])+np.array(port['offset_m'])
            api.run('geometry.edit_object_placement',model,product=objport,matrix=matrix,is_si=True)
            props(objport,dict(Source=p['sources'][port['source']]))
            ports[d['id']+'.'+port['id']]=objport
    for c in p.get('connections',[]):
        direction='SOURCEANDSINK' if ports[c['from']].FlowDirection=='SOURCEANDSINK' else 'SOURCE'
        api.run('system.connect_port',model,port1=ports[c['from']],port2=ports[c['to']],direction=direction)
        for port,other in ((ports[c['from']],ports[c['to']]),(ports[c['to']],ports[c['from']])):
            for relation in port.ConnectedTo:
                if relation.RelatedPort==other:relation.Description=p['sources'][c['source']]
    path=out/'model.ifc';model.write(str(path))
    result, _ = _readback(project, path, before, p, schema_output=out/'schema-validation.json')
    (out/'bim-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    if not result['model_checks_pass']:raise ProjectError('IFC verification failed; inspect run evidence')
    return result


def inspect_saved(project, path):
    """Reopen an authored IFC against its original project without writing any files."""
    project = Path(project).resolve()
    return _readback(project, Path(path).resolve(), *_source(project))


def _check_box(obj, row):
    """Compare this author's native mesh and world placement to the declaration."""
    import ifcopenshell.util.placement as placement
    import numpy as np

    vertices, faces = _box_mesh(row['size_m'])
    body, = obj.Representation.Representations
    mesh, = body.Items
    if (body.RepresentationIdentifier != 'Body' or not mesh.is_a('IfcPolygonalFaceSet')
            or mesh.PnIndex or getattr(obj, 'HasOpenings', ())
            or any(face.is_a() != 'IfcIndexedPolygonalFace' for face in mesh.Faces)
            or [tuple(i - 1 for i in face.CoordIndex) for face in mesh.Faces] != faces
            or len(mesh.Coordinates.CoordList) != len(vertices)
            or not np.allclose(mesh.Coordinates.CoordList, vertices, atol=1e-7, rtol=0)):
        raise ProjectError('IFC envelope mesh differs from source')
    matrix = np.eye(4)
    matrix[:3, 3] = row['origin_m']
    if not np.allclose(placement.get_local_placement(obj.ObjectPlacement), matrix, atol=1e-7, rtol=0):
        raise ProjectError('IFC envelope placement differs from source')


def _check_inputs(obj, expected):
    """Check the occurrence's own sourced properties without inherited or duplicate values."""
    groups = [rel.RelatingPropertyDefinition for rel in obj.IsDefinedBy
              if rel.is_a('IfcRelDefinesByProperties')
              and rel.RelatingPropertyDefinition.is_a('IfcPropertySet')
              and rel.RelatingPropertyDefinition.Name == 'BSA_DesignInputs']
    if len(groups) != 1 or len(groups[0].HasProperties) != len(expected):
        raise ProjectError('IFC design property inventory differs')
    items = {prop.Name: prop for prop in groups[0].HasProperties}
    if set(items) != set(expected):
        raise ProjectError('IFC design property names differ')
    for name, value in expected.items():
        prop = items[name]
        if not prop.is_a('IfcPropertySingleValue') or prop.Unit is not None or prop.NominalValue is None:
            raise ProjectError('IFC design property type or unit differs: ' + name)
        actual = prop.NominalValue.wrappedValue
        if type(value) is not type(actual) or not (
            math.isclose(value, actual) if type(value) is float else value == actual
        ):
            raise ProjectError('IFC ' + obj.is_a() + ' property differs from source: ' + name)


def _check_context(model, project, stable_guid):
    root, = model.by_type('IfcProject')
    if root.Name != project['name'] or (stable_guid and root.GlobalId != stable_guid('IfcProject', 'Project')):
        raise ProjectError('IFC project identity differs from source')
    for kind, collection in (('IfcDistributionSystem', 'systems'), ('IfcSpace', 'spaces')):
        if kind == 'IfcSpace' and project['geometry_scope'] == CONCEPT_SCOPE:
            continue  # The concept readback checks the complete space and storey model.
        saved = model.by_type(kind)
        named = {obj.Name: obj for obj in saved}
        rows = project[collection]
        if len(saved) != len(rows) or set(named) != {row['id'] for row in rows}:
            raise ProjectError('IFC ' + collection + ' differ from source')
        for row in rows:
            obj = named[row['id']]
            if stable_guid and obj.GlobalId != stable_guid(kind, row['id']):
                raise ProjectError('IFC ' + collection + ' identity differs')
            source = project['sources'][row['source']]
            if kind == 'IfcSpace':
                _check_inputs(obj, dict(Source=source, GeometryScope=project['geometry_scope']))
                _check_box(obj, row)
            else:
                if obj.PredefinedType != row['predefined_type']:
                    raise ProjectError('IFC system type differs from source')
                _check_inputs(obj, dict(Source=source, **row.get('properties', {})))


def _check_ports(obj, device, sources, stable_guid, wall):
    import ifcopenshell.util.placement as placement
    import ifcopenshell.util.system as system_util
    import numpy as np

    ports = system_util.get_ports(obj)
    by_name = {port.Name: port for port in ports}
    declared = device.get('ports', [])
    if len(ports) != len(declared) or set(by_name) != {row['id'] for row in declared}:
        raise ProjectError('IFC port count or identity mismatch')
    normals = wall.specification(device)['normals'] if wall else None
    for row in declared:
        native = by_name[row['id']]
        _check_inputs(native, dict(Source=sources[row['source']]))
        if stable_guid and native.GlobalId != stable_guid('IfcDistributionPort', device['id'], row['id']):
            raise ProjectError('IFC stable port identity mismatch')
        matrix = placement.get_local_placement(native.ObjectPlacement)
        expected = np.array(device['origin_m']) + row['offset_m']
        if native.FlowDirection != row['direction'] or not np.allclose(matrix[:3, 3], expected, atol=1e-7, rtol=0):
            raise ProjectError('IFC port direction/coordinate mismatch')
        if wall and not np.allclose(matrix[:3, 2], normals[row['id']], atol=1e-8, rtol=0):
            raise ProjectError('IFC port outward axis mismatch')
    return {device['id'] + '.' + name: port for name, port in by_name.items()}


def _check_device(model, settings, project, row, stable_guid):
    import ifcopenshell.util.element as element
    import numpy as np

    matches = [obj for obj in model.by_type(row['ifc_class']) if obj.Name == row['id']]
    if len(matches) != 1 or matches[0].Tag != row['id'] or matches[0].is_a() != row['ifc_class']:
        raise ProjectError('IFC device identity or tag mismatch')
    obj = matches[0]
    if stable_guid and obj.GlobalId != stable_guid(row['ifc_class'], row['id']):
        raise ProjectError('IFC stable device identity mismatch')
    wall = _WALLS.get(row.get('body_shape'))
    if not wall:
        _check_box(obj, row)
    shape = circular.native_shape(settings, obj)
    vertices = np.array(shape.geometry.verts).reshape(-1, 3)
    bounds = np.array([vertices.min(axis=0), vertices.max(axis=0)])
    expected = np.array([row['origin_m'], np.array(row['origin_m']) + np.array(row['size_m'])])
    container = element.get_container(obj)
    groups = {r.RelatingGroup.Name for r in obj.HasAssignments if r.is_a('IfcRelAssignsToGroup')}
    tolerance = circular.BOUNDS_TOLERANCE_M if wall else 1e-7
    if (not np.allclose(bounds, expected, atol=tolerance, rtol=0) or not container
            or container.Name != row['space'] or groups != {row['system']}):
        raise ProjectError('IFC geometry/space/system mismatch')
    checks = wall.verify(obj, row, shape) if wall else None
    _check_inputs(obj, _device_properties(project, row))
    ports = _check_ports(obj, row, project['sources'], stable_guid, wall)
    if checks:
        checks['outward_port_axes_pass'] = True
    record = dict(id=row['id'], ifc_class=obj.is_a(), global_id=obj.GlobalId, space=container.Name,
                  systems=sorted(groups), bounds_m=bounds.tolist(), body_shape=row.get('body_shape', 'bounding envelope'),
                  circular_checks=checks if wall in (circular, elbow) else None,
                  rectangular_checks=checks if wall in (rectangular, rectangular_elbow) else None)
    return record, ports


def _check_connections(model, project, ports):
    if len(ports) != len(model.by_type('IfcDistributionPort')):
        raise ProjectError('IFC distribution port inventory differs')
    expected = {}
    for row in project.get('connections', []):
        a, b = ports[row['from']], ports[row['to']]
        source = project['sources'][row['source']]
        expected[a, b] = source
        if a.FlowDirection == 'SOURCEANDSINK':
            expected[b, a] = source
    links = model.by_type('IfcRelConnectsPorts')
    actual = {}
    for relation in links:
        actual[relation.RelatingPort, relation.RelatedPort] = relation.Description
    return len(links) == len(expected), actual == expected


def _readback(project, path, before, p, *, schema_output=None):
    import ifcopenshell.geom
    import ifcopenshell.validate
    import ifcopenshell.util.unit as unit_util

    stable_guid = _identities(p)
    try:
        reopened = ifcopenshell.open(path)
    except ifcopenshell.Error as exc:
        raise ProjectError('IFC cannot be reopened') from exc
    if reopened.schema != 'IFC4':
        raise ProjectError('Expected an authored IFC4 model')
    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(reopened, logger, express_rules=True)
    if schema_output is not None:
        schema_output.write_text(json.dumps(logger.statements, default=str, indent=2), encoding='utf-8')
    _check_context(reopened, p, stable_guid)
    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    circular.configure(settings)
    records, native_ports = [], {}
    for row in p['devices']:
        record, ports = _check_device(reopened, settings, p, row, stable_guid)
        records.append(record)
        native_ports.update(ports)
    count_match, endpoints_match = _check_connections(reopened, p, native_ports)
    concept_records=[]
    if p['geometry_scope']==CONCEPT_SCOPE:
        from .ifc_concept_spaces import readback
        concept_records=readback(reopened,p)
    checks=dict(schema_valid=not logger.statements,device_count_match=len(reopened.by_type('IfcDistributionElement'))==len(p['devices']),
                connection_count_match=count_match,
                connection_endpoints_match=endpoints_match,
                metre_units=math.isclose(unit_util.calculate_unit_scale(reopened),1),
                space_count_match=len(reopened.by_type('IfcSpace'))==len(p['spaces']),
                source_unchanged=digest(project)==before)
    result=dict(ifcopenshell_version=ifcopenshell.version,input_sha256=before,ifc_sha256=digest(path),
                checks=checks,devices=records,model_checks_pass=all(checks.values()),design_accepted=False,
                geometry_scope=p['geometry_scope'],pending=['visual BIM review','manufacturer shape fidelity','physical route/clash checks','domain performance and code acceptance'])
    if p['geometry_scope']==CONCEPT_SCOPE:
        result.update(spaces=concept_records,total_gross_footprint_area_m2=math.fsum(r['gross_footprint_area_m2'] for r in concept_records),floor_area_basis=p['floor_area_basis'],pending=['visual concept-model review','site/geolocation, walls/openings and facade design','net usable area/program and thermal boundary model','daylight/energy/MEP and full engineering acceptance'])
        if len(reopened.by_type('IfcBuildingStorey'))!=len(p['storeys']):raise ProjectError('saved concept storey coverage differs')
    result['connection_scope']='logical topology only; no physical route is inferred between separated ports'
    result['identity_scope']='stable namespace/class/input-ID object and port GUIDs' if stable_guid else 'generated GUIDs; no stable namespace supplied'
    result['project_uuid']=p.get('project_uuid')
    return result, logger.statements


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('project',type=Path);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();r=run(a.project,a.out)
    print(json.dumps(dict(checks=r['checks'],output=str(a.out),design_accepted=False),indent=2))

if __name__=='__main__':main()
