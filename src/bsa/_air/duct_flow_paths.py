"""Resolve the source schedule and trace serial pressure losses."""
import json
import math
import numpy as np
from .source_refs import file_hash as digest


def source_schedule(plan, workflow, native_task, *, verify, local_path):
    if not verify(workflow)['integrity_pass']: raise ValueError('Original native source workflow changed')
    report = json.loads((workflow/'workflow.json').read_text(encoding='utf-8'))
    if report['inputs'].get(str(plan)) != digest(plan): raise ValueError('Source plan/workflow mismatch')
    tasks = {t['id']: t for t in json.loads(plan.read_text(encoding='utf-8'))['tasks']}
    name = native_task
    for kind in ('duct_sheet_native', 'duct_sheet', 'duct_schedule'):
        task = tasks.get(name, {})
        if task.get('kind') != kind or report['tasks'].get(name, {}).get('status') != 'pass': raise ValueError('Passing native/sheet/schedule source ancestry required')
        if kind != 'duct_schedule': name = task.get('depends_on')
    path = workflow/name/'results.json'; project = local_path(plan.parent, task['project'])
    saved = json.loads(path.read_text(encoding='utf-8'))
    if saved.get('status') != 'pass' or saved.get('input_sha256') != digest(project) or any(r.get('failures') for r in saved['sections']): raise ValueError('Source selected schedule/project correspondence required')
    rows = {r['id']: r['inputs'] for r in saved['sections']}
    if len(rows) != len(saved['sections']): raise ValueError('Unique source sections required')
    return saved['air'], rows, path, project


def section_at_port(obj, port):
    body = obj.Representation.Representations[0].Items[0]
    if obj.is_a('IfcDuctSegment'):
        profile = body.SweptArea; return profile.XDim-2*profile.WallThickness, profile.YDim-2*profile.WallThickness
    if obj.PredefinedType == 'JUNCTION':
        profile = body.SecondOperand.FirstOperand.SweptArea; return profile.XDim, profile.YDim
    if obj.PredefinedType == 'TRANSITION':
        points = np.asarray([p.Coordinates for face in body.SecondOperand.Outer.CfsFaces for bound in face.Bounds for p in bound.Bound.Polygon])
        station = points[:, 2].min() if port.Name == 'start' else points[:, 2].max()
        ring = points[np.isclose(points[:, 2], station, atol=1e-10, rtol=0)]
        return float(np.ptp(ring[:, 0])), float(np.ptp(ring[:, 1]))
    raise ValueError('Unsupported saved fitting cross-section')


def boundary_paths(ports, products, interfaces, straight, missing, boundaries):
    """Trace a divergent local tree; never add losses from parallel outlets."""
    edges = {g: [] for g in ports}; indegree = dict.fromkeys(ports, 0)
    def add(a, b, kind, product=None, known=None):
        if a not in ports or b not in ports or a == b:
            raise ValueError('Invalid directed pressure-path edge')
        edges[a].append(dict(inlet_port_guid=a, outlet_port_guid=b, kind=kind,
            product_guid=product, straight_friction_Pa=known))
        indegree[b] += 1
    for row in interfaces:
        add(row['source_port'], row['sink_port'], 'shared_cap_interface')
        # The legacy kind denotes graph adjacency, not material-cap acceptance.
        if 'interface_basis' in row or 'physical_cap_verified' in row:
            basis = row.get('interface_basis')
            verified = row.get('physical_cap_verified')
            if basis is not None and (not isinstance(basis, str) or not basis.strip()):
                raise ValueError('Nonempty interface basis required')
            if verified is not None and type(verified) is not bool:
                raise ValueError('Physical cap evidence must be boolean or unknown')
            if basis == 'logical_equipment_connection':
                if verified is True:
                    raise ValueError('Logical equipment connection cannot certify physical caps')
                verified = False
            edges[row['source_port']][-1].update(interface_basis=basis, physical_cap_verified=verified)
    for row in straight:
        owned = {g: p for g, p in ports.items() if p['owner_guid'] == row['guid']}
        ins = [g for g, p in owned.items() if p['direction'] == 'SINK']
        outs = [g for g, p in owned.items() if p['direction'] == 'SOURCE']
        if len(ins) != 1 or len(outs) != 1: raise ValueError('One-in/one-out pressure span required')
        add(ins[0], outs[0], 'straight', row['guid'], row['straight_friction_Pa'])
    for row in missing:
        add(row['inlet_port_guid'], row['outlet_port_guid'], 'fitting', row['product_guid'])
    roots = [g for g in boundaries if ports[g]['direction'] == 'SINK']
    leaves = {g for g in boundaries if ports[g]['direction'] == 'SOURCE'}
    if len(roots) != 1 or not leaves or any(n != (0 if g in roots else 1) for g, n in indegree.items()):
        raise ValueError('One-inlet divergent pressure tree required; merging and cycles unsupported')
    if {g for g, rows in edges.items() if not rows} != leaves:
        raise ValueError('Pressure-path leaves must match saved outlet boundaries')
    stack = [(roots[0], [], frozenset())]; paths = []; visited = set()
    while stack:
        node, steps, ancestors = stack.pop()
        if node in ancestors: raise ValueError('Cyclic pressure path')
        visited.add(node)
        if node in leaves:
            paths.append(dict(inlet_port_guid=roots[0], outlet_port_guid=node,
                outlet_flow_m3_s=ports[node]['flow_m3_s'], steps=steps,
                known_straight_friction_Pa=math.fsum(s['straight_friction_Pa'] for s in steps if s['kind'] == 'straight'),
                missing_fitting_path_count=sum(s['kind'] == 'fitting' for s in steps),
                complete_total_pressure_drop_Pa=None, status='pending'))
            if len(paths) > 256: raise ValueError('Local pressure-path budget exceeded')
        for step in sorted(edges[node], key=lambda s: s['outlet_port_guid'], reverse=True):
            stack.append((step['outlet_port_guid'], steps+[step], ancestors|{node}))
    if visited != set(ports) or {s['product_guid'] for p in paths for s in p['steps'] if s['product_guid']} != {p['guid'] for p in products}:
        raise ValueError('Pressure paths do not cover the complete saved model')
    return paths
