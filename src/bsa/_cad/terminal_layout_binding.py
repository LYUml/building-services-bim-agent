"""Discover bindings for a supported single-line drawing from declared source evidence."""
from collections import Counter
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import ezdxf

from . import air_terminal_drawing, air_tree_flow, duct_flow_labels, workspace
from .cad_intake import METRES_PER_UNIT
from .source_refs import file_hash as digest


CELL_ROLES = ('section', 'flow', 'dimensions', 'velocity', 'friction')


def positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def bounds(values, count):
    return (isinstance(values, list) and len(values) == count
            and all(type(v) in (int, float) and math.isfinite(v) for v in values)
            and all(a < b for a, b in zip(values, values[1:])))


def decision(candidates, *, missing='no_matching_entity', multiple='multiple_matching_entities'):
    result = dict(candidates=list(candidates))
    if len(candidates) == 1:
        result['handle'] = candidates[0]['handle']
    else:
        result['reason'] = multiple if candidates else missing
    return result


def table_cells(texts, sections, table, table_objects):
    if table is None:
        return {sid: {role: dict(candidates=[row for layer in texts.values() for row in layer if row['text'] == sid]
                                 if role == 'section' else [], reason='schedule_grid_requires_source_evidence')
                      for role in CELL_ROLES} for sid in sections}
    if (not isinstance(table, dict) or set(table) != {'layer', 'column_bounds_m', 'y_bounds_m', 'row_tolerance_m'}
            or not bounds(table['column_bounds_m'], 6) or not bounds(table['y_bounds_m'], 2)
            or not positive(table['row_tolerance_m'])):
        raise ValueError('Expected a schedule TEXT layer, six column boundaries, two Y bounds and positive row tolerance')
    layer = duct_flow_labels.layer_names([table['layer']]).pop()
    native_objects = [row for row in table_objects if row['layer'].casefold() == layer]
    if native_objects:
        return {sid: {role: dict(candidates=native_objects, reason='native_table_object_requires_explicit_conversion')
                      for role in CELL_ROLES} for sid in sections}
    xs, (y0, y1), tolerance = table['column_bounds_m'], table['y_bounds_m'], table['row_tolerance_m']
    unplaced = [row for row in texts.get(layer, []) if row['anchor_m'] is None]
    table_texts = [row for row in texts.get(layer, []) if row['anchor_m'] is not None
                   and y0 < row['anchor_m'][1] < y1 and xs[0] <= row['anchor_m'][0] <= xs[-1]]
    columns = [[row for row in table_texts if left <= row['anchor_m'][0] <= right]
               for left, right in zip(xs, xs[1:])]
    rows = {sid: [row for row in columns[0] if row['text'] == sid] for sid in sections}
    results = {}
    for sid, identities in rows.items():
        first = decision(identities, missing='section_row_not_found', multiple='section_row_repeated')
        cells = {CELL_ROLES[0]: first}
        results[sid] = cells
        y_candidates = [row['anchor_m'][1] for row in identities]
        for role, column in zip(CELL_ROLES[1:], columns[1:]):
            matches = [row for row in column if any(abs(row['anchor_m'][1] - y) <= tolerance for y in y_candidates)]
            cells[role] = decision(matches) if 'handle' in first else dict(candidates=matches, reason='section_row_unresolved')
        if unplaced:
            for cell in cells.values():
                cell.pop('handle', None)
                cell['candidates'].extend(unplaced)
                cell['reason'] = 'schedule_layer_contains_unlocated_text'
            continue
        if 'handle' not in first:
            continue
        y = y_candidates[0]
        if any(abs(other['anchor_m'][1] - y) <= 2 * tolerance
               for key, entries in rows.items() if key != sid for other in entries):
            for cell in cells.values():
                cell.pop('handle', None)
                cell['reason'] = 'schedule_row_bands_overlap'
        for cell in cells.values():
            if 'handle' not in cell:
                continue
            row = cell['candidates'][0]
            if row['anchor_m'][0] in xs or not row['supported_schedule_text']:
                cell.pop('handle')
                cell['reason'] = 'schedule_column_boundary_or_unsupported_text'
    return results


def prepare(drawing, old_allocation, duct_project, interpretation, output, *, current_schedule=None):
    paths = [Path(path).resolve() for path in (drawing, old_allocation, duct_project, interpretation)]
    drawing, old_allocation, duct_project, interpretation = paths
    output = Path(output).resolve()
    if (drawing.suffix.lower() != '.dxf' or not all(workspace.allowed(path) for path in paths)
            or not workspace.intake_output(output)):
        raise ValueError('Expected a saved DXF and explicit selected project inputs and output')
    if output.exists() or any(output == path or output in path.parents for path in paths):
        raise ValueError('New binding preparation output separate from existing files required')
    pins = {str(path): digest(path) for path in paths}
    allocation, project, spec = [json.loads(path.read_text(encoding='utf-8-sig')) for path in paths[1:]]
    required = {'basis', 'layers', 'nodes_m', 'label_layer', 'label_tolerance_m'}
    if (not isinstance(spec, dict) or set(spec) - {'schedule'} != required
            or not isinstance(spec['basis'], str) or not spec['basis'].strip()
            or not isinstance(spec['nodes_m'], dict)
            or not positive(spec['label_tolerance_m'])):
        raise ValueError('Expected a source basis, geometry layers, node coordinates, ID label layer and positive tolerance')
    label_layer = duct_flow_labels.layer_names([spec['label_layer']]).pop()
    layers = spec['layers']
    if (not isinstance(layers, dict) or set(layers) != {'supply', 'vav', 'terminal', 'flex'}
            or len(duct_flow_labels.layer_names(list(layers.values()))) != 4):
        raise ValueError('Four distinct scoped geometry layers required')
    tree = project['tree']
    topology = {row['id']: row for row in air_tree_flow.aggregate(tree, allocation['terminals'])['sections']}
    nodes = {name: duct_flow_labels.point(value) for name, value in spec['nodes_m'].items()}
    if (set(nodes) != {row[end] for row in topology.values() for end in ('from', 'to')}
            or any(abs(node.z) > air_terminal_drawing.CORRESPONDENCE_TOLERANCE_M for node in nodes.values())):
        raise ValueError('Independent planar coordinates for every directed tree node required')

    doc = ezdxf.readfile(drawing)
    if doc.units not in METRES_PER_UNIT:
        raise ValueError('Known drawing length units required')
    scale = METRES_PER_UNIT[doc.units]
    model = {entity.dxf.handle: entity for entity in doc.modelspace()}
    texts = {}
    table_objects = []
    for handle, entity in model.items():
        kind = entity.dxftype()
        if kind == 'ACAD_TABLE':
            table_objects.append(dict(handle=handle, entity_type=kind, layer=entity.dxf.layer))
        if kind in ('TEXT', 'MTEXT'):
            text = entity.dxf.text if kind == 'TEXT' else entity.plain_text()
            anchor = duct_flow_labels.label_anchor(entity, scale)
            row = dict(handle=handle, entity_type=kind, text=text, anchor_m=list(anchor) if anchor is not None else None)
            row['supported_schedule_text'] = (kind == 'TEXT' and anchor is not None and abs(anchor.z) <= 1e-8
                                              and entity.dxf.rotation % 360 == 0)
            texts.setdefault(entity.dxf.layer.casefold(), []).append(row)

    tolerance = air_terminal_drawing.CORRESPONDENCE_TOLERANCE_M
    centrelines = duct_flow_labels.section_candidates(model, {layers['supply'].casefold()}, topology, nodes, scale, tolerance)
    lines = {sid: decision([dict(handle=handle, endpoints_m=[list(p) for p in duct_flow_labels.line_points(model, handle, scale)])
                            for handle in handles], missing='no_line_at_both_directed_section_endpoints')
             for sid, handles in centrelines.items()}
    labels = {}
    for terminal in allocation['terminals']:
        tid = terminal['id']
        centre = duct_flow_labels.point([*terminal['center_m'], 0])
        matches = [row for row in texts.get(label_layer, []) if row['text'] == tid]
        row = decision(matches, missing='terminal_id_text_not_found', multiple='terminal_id_repeated')
        if 'handle' in row:
            match = matches[0]
            if (match['entity_type'] != 'TEXT' or match['anchor_m'] is None
                    or math.dist(match['anchor_m'], centre) > spec['label_tolerance_m']):
                row.pop('handle')
                row['reason'] = 'terminal_id_text_unsupported_or_outside_tolerance'
        labels[tid] = row
    cells = table_cells(texts, topology, spec.get('schedule'), table_objects)
    if current_schedule is not None:
        for sid, row in cells.items():
            for role, expected in zip(CELL_ROLES, current_schedule[sid], strict=True):
                cell = row[role]
                if 'handle' in cell and cell['candidates'][0]['text'] != expected:
                    cell.pop('handle')
                    cell.update(reason='saved_cell_differs_from_current_calculation', expected_current_text=expected)
    slots = [*lines.values(), *labels.values(), *(slot for row in cells.values() for slot in row.values())]
    counts = Counter(slot['handle'] for slot in slots if 'handle' in slot)
    for slot in slots:
        if 'handle' in slot and counts[slot['handle']] > 1:
            slot.pop('handle')
            slot['reason'] = 'entity_claimed_by_multiple_bindings'

    sections = {}
    for sid, line in lines.items():
        if 'handle' not in line:
            continue
        edge = topology[sid]
        start, end = edge['from'], edge['to']
        if math.dist(line['candidates'][0]['endpoints_m'][0], nodes[start]) > tolerance:
            start, end = end, start
        sections[sid] = dict(line_handle=line['handle'], from_node=start, to_node=end,
                             from_m=list(nodes[start]), to_m=list(nodes[end]))
    geometry_issue = None
    if len(sections) == len(topology):
        try:
            air_terminal_drawing.inspect(doc, allocation, tree, {'sections': sections}, layers)
        except ValueError as error:
            geometry_issue = str(error)
    prefilled = sum('handle' in slot for slot in slots)
    complete = prefilled == len(slots) and geometry_issue is None
    report = dict(status='ready' if complete else 'pending', inputs=pins, basis=spec['basis'],
                  prefilled_handle_count=prefilled, required_handle_count=len(slots),
                  centrelines=lines, terminal_labels=labels, schedule_cells=cells, geometry_issue=geometry_issue,
                  native_table_objects=table_objects)

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.terminal-bindings-', dir=output.parent) as temporary:
        stage = Path(temporary) / 'bindings'
        stage.mkdir()
        if complete:
            for sid, row in cells.items():
                sections[sid]['cells'] = [dict(handle=cell['handle'], expected_text=cell['candidates'][0]['text'])
                                          for cell in row.values()]
            binding = dict(source_sha256=pins[str(drawing)], basis=spec['basis'], sections=sections)
            settings = dict(layers=layers, basis=spec['basis'], labels={
                tid: dict(handle=row['handle'], expected_text=tid) for tid, row in labels.items()})
            for name, value in (('binding.json', binding), ('revision-settings.json', settings)):
                (stage / name).write_text(json.dumps(value, indent=2), encoding='utf-8')
            report['binding'] = 'binding.json'
            report['settings'] = 'revision-settings.json'
        (stage / 'binding-review.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        if any(digest(Path(path)) != sha for path, sha in pins.items()):
            raise ValueError('Binding sources changed during preparation')
        if output.exists():
            raise FileExistsError('Binding output appeared during preparation')
        stage.rename(output)
    return report
