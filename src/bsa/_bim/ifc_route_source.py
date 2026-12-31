"""Check saved IFC route walls, ports and optional obstacle boxes against their sources."""

import json
import math
import uuid

from . import circular_elbow as elbow
from . import circular_geometry as circular
from .engine import ProjectError
from .ifc_drawing import open_drawing_model, validate_settings
from .route_obstacles import contract


def extract(ifc, source_model, settings, obstacle_guids=()):
    import numpy as np
    import ifcopenshell
    import ifcopenshell.geom
    import ifcopenshell.util.element as element
    import ifcopenshell.util.placement as placement
    import ifcopenshell.util.system as system
    import ifcopenshell.util.unit as unit
    from .bim import validate
    validate(source_model)
    validate_settings(settings)
    model = open_drawing_model(ifc)
    projects = model.by_type('IfcProject')
    if len(projects) != 1 or not projects[0].UnitsInContext:
        raise ProjectError('one route project with explicit metre units required')
    units = [u for u in projects[0].UnitsInContext.Units if getattr(u, 'UnitType', None) == 'LENGTHUNIT']
    if len(units) != 1 or not units[0].is_a('IfcSIUnit') or units[0].Name != 'METRE' or units[0].Prefix is not None or unit.calculate_unit_scale(model) != 1:
        raise ProjectError('source-checked route drawing currently requires explicit SI metres')
    roots = [r.GlobalId for r in model.by_type('IfcRoot')]
    if len(roots) != len(set(roots)):
        raise ProjectError('duplicate route IFC identity')
    physical = [o for o in model.by_type('IfcElement') if not o.is_a('IfcFeatureElement') and not o.is_a('IfcVirtualElement')]
    if not set(obstacle_guids)<={o.GlobalId for o in physical}:raise ProjectError('declared drawing obstacles missing from IFC')
    physical = [o for o in physical if o.GlobalId not in obstacle_guids]
    source = {d['id']: d for d in source_model['devices']}
    objects = {o.Name: o for o in physical}
    if len(objects) != len(physical) or set(objects) != set(source) or not objects:
        raise ProjectError('exact complete source/physical route element coverage required')
    namespace = uuid.UUID(source_model['project_uuid']) if source_model.get('project_uuid') else None
    def stable(cls, *keys):
        return ifcopenshell.guid.compress(uuid.uuid5(namespace, json.dumps([cls,*keys], ensure_ascii=False, separators=(',',':'))).hex)
    axes = [{'X':0,'Y':1,'Z':2}[a] for a in settings['projection_axes']]
    omitted_axis = next(i for i in range(3) if i not in axes)
    geom_settings = ifcopenshell.geom.settings()
    geom_settings.set(geom_settings.USE_WORLD_COORDS, True)
    circular.configure(geom_settings)
    rows = []
    for name, d in source.items():
        obj = objects[name]
        module = elbow if d.get('body_shape') == elbow.WALL else circular
        if d.get('body_shape') not in (elbow.WALL, circular.WALL) or obj.is_a() != d['ifc_class']:
            raise ProjectError('route drawing requires explicit supported straight or elbow walls')
        if namespace and obj.GlobalId != stable(d['ifc_class'], name):
            raise ProjectError('saved route object GUID differs from source namespace')
        props = element.get_psets(obj).get('BSA_DesignInputs', {})
        if props.get('InputID') != name or props.get('BodyShape') != d['body_shape'] or props.get('Source') != source_model['sources'][d['source']]:
            raise ProjectError('saved route identity/body/provenance differs from source')
        container = element.get_container(obj)
        if container is None or container.Name != d['space'] or {s.Name for s in system.get_element_systems(obj)} != {d['system']}:
            raise ProjectError('saved route space/system membership differs from source')
        spec = module.specification(d)
        shape = circular.native_shape(geom_settings, obj)
        vertices = np.asarray(shape.geometry.verts).reshape(-1,3)
        expected_bounds = np.asarray([d['origin_m'],np.asarray(d['origin_m'])+d['size_m']])
        if not len(vertices) or not np.isfinite(vertices).all() or not np.allclose([vertices.min(axis=0),vertices.max(axis=0)],expected_bounds,atol=circular.BOUNDS_TOLERANCE_M,rtol=0):
            raise ProjectError('saved route wall world bounds differ from source; ports alone do not prove body position')
        checks = module.verify(obj, d, shape)
        native_ports = system.get_ports(obj)
        ports = {p.Name:p for p in native_ports}
        if len(native_ports) != 2 or len(ports) != 2 or set(ports) != {p['id'] for p in d['ports']}:
            raise ProjectError('exact route port identities required')
        points = []
        for p in d['ports']:
            saved = ports[p['id']]
            if not saved.ObjectPlacement:
                raise ProjectError('saved route port placement required')
            matrix = placement.get_local_placement(saved.ObjectPlacement)
            if saved.FlowDirection != p['direction'] or not np.allclose(matrix[:3,3], np.asarray(d['origin_m'])+p['offset_m'], atol=1e-8, rtol=0) or not np.allclose(matrix[:3,2], spec['normals'][p['id']], atol=1e-8, rtol=0):
                raise ProjectError('saved route port direction/position/tangent differs from source')
            if namespace and saved.GlobalId != stable('IfcDistributionPort', name, p['id']):
                raise ProjectError('saved route port GUID differs from source namespace')
            if element.get_psets(saved).get('BSA_DesignInputs', {}).get('Source') != source_model['sources'][p['source']]:
                raise ProjectError('saved route port provenance differs from source')
            points.append(matrix[:3,3].tolist())
        row = dict(guid=obj.GlobalId, name=name, ifc_class=obj.is_a(), body_shape=d['body_shape'],
                   source=source_model['sources'][d['source']], inner_diameter_m=spec['inner_m'], outside_diameter_m=spec['outer_m'],
                   length_m=spec['length_m'], analytic_wall_volume_m3=spec['volume_m3'],
                   start_world_m=points[0], end_world_m=points[1], port_guids=[ports[p['id']].GlobalId for p in d['ports']],
                   native_wall_checks=checks, centreline_radius_m=None)
        if module is elbow:
            saved_length, ends, radius = elbow.saved_arc_length(obj)
            if not math.isclose(saved_length, spec['length_m'], abs_tol=1e-9):
                raise ProjectError('saved arc length differs from source')
            centre = spec['centre_m']
            if abs(spec['normal'][omitted_axis]) != 1:
                raise ProjectError('elbow plane must be parallel to selected drawing plane; oblique/end-on arc unsupported')
            row.update(centre_world_m=centre, centreline_radius_m=radius)
            a, b = [[p[i] for i in axes] for p in ends]
            c = [centre[i] for i in axes]
            angle = lambda p: math.degrees(math.atan2(p[1]-c[1],p[0]-c[0])) % 360
            start, end = angle(a), angle(b)
            if not math.isclose((end-start)%360, 90, abs_tol=1e-7):
                start, end = end, start
            if not math.isclose((end-start)%360, 90, abs_tol=1e-7):
                raise ProjectError('projected arc must preserve exact 90-degree circle')
            row.update(projected_centre_m=c, start_angle_deg=start, end_angle_deg=end, projected_length_m=saved_length)
        else:
            if abs(points[0][omitted_axis]-points[1][omitted_axis]) > 1e-8:
                raise ProjectError('route line must lie parallel to drawing plane')
            row['projected_length_m'] = math.dist(*[[p[i] for i in axes] for p in points])
        row['plane_coordinate_m'] = points[0][omitted_axis]
        rows.append(row)
    if max(r['plane_coordinate_m'] for r in rows)-min(r['plane_coordinate_m'] for r in rows) > 1e-8:
        raise ProjectError('one coplanar route required; separated levels must not overlap invisibly')
    return rows


def obstacle_rows(ifc,routing,heights,settings,routing_hash,height_hash):
    import ifcopenshell
    import ifcopenshell.geom
    import ifcopenshell.util.element as element
    import numpy as np
    from .box_geometry import box_mesh
    if settings['projection_axes']!=['X','Y']:raise ProjectError('routing obstacle drawings require explicit X/Y projection')
    rows=contract(routing,heights);model=ifcopenshell.open(str(ifc))
    projects=model.by_type('IfcProject')
    if len(projects)!=1:raise ProjectError('one obstacle drawing project required')
    namespace=uuid.UUID(hex=ifcopenshell.guid.expand(projects[0].GlobalId))
    geom=ifcopenshell.geom.settings();geom.set(geom.USE_WORLD_COORDS,True)
    for row in rows:
        name='ROUTING_OBSTACLE_'+row['id'];guid=ifcopenshell.guid.compress(uuid.uuid5(namespace,name).hex)
        matches=[o for o in model.by_type('IfcBuildingElementProxy') if o.GlobalId==guid and o.Name==name]
        if len(matches)!=1:raise ProjectError('exact sourced obstacle identity required')
        obj=matches[0];props=element.get_psets(obj).get('BSA_RoutingObstacle',{})
        expected={'InputID':row['id'],'Source':row['source'],'RoutingInputSHA256':routing_hash,'HeightInputSHA256':height_hash}
        if any(props.get(k)!=v for k,v in expected.items()):raise ProjectError('saved obstacle provenance differs from drawing sources')
        shape=ifcopenshell.geom.create_shape(geom,obj)
        lo,size,volume=box_mesh(np.array(shape.geometry.verts).reshape(-1,3),np.array(shape.geometry.faces).reshape(-1,3))
        if not np.allclose(lo,row['origin_m'],atol=1e-8,rtol=0) or not np.allclose(size,row['size_m'],atol=1e-8,rtol=0):raise ProjectError('saved obstacle geometry differs from drawing sources')
        row.update(guid=guid,bounds_m=[float(lo[0]),float(lo[1]),float(lo[0]+size[0]),float(lo[1]+size[1])],volume_m3=volume)
    return rows
