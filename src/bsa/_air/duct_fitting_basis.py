"""Source-linked duct fitting tables and supported quantities, independent of native engines."""
import hashlib
import json
import math
from pathlib import Path
import re

from . import source_refs, workspace

ANGLE_QUANTITIES = {'taper_width_angle_deg', 'taper_height_angle_deg', 'major_taper_angle_deg',
    'taper_angle_difference_deg'}
TRANSITION_QUANTITIES = ANGLE_QUANTITIES | {'taper_length_m', 'inlet_straight_length_m', 'outlet_straight_length_m',
    'total_length_m', 'outlet_hydraulic_diameter_m', 'taper_length_over_outlet_hydraulic_diameter',
    'total_length_over_outlet_hydraulic_diameter'}

FAMILIES = {'centred_one_plane', 'centred_equal_angle_pyramidal'}
ELBOW_QUANTITIES = {'bend_radius_over_radial_width','bend_height_over_radial_width','bend_angle_deg',
    'bend_centerline_radius_m','bend_centerline_arc_length_m','bend_radial_internal_width_m',
    'bend_normal_internal_height_m','bend_hydraulic_diameter_m','bend_hydraulic_reynolds'}
QUANTITIES = {'outlet_to_inlet_flow_ratio', 'outlet_to_inlet_area_ratio',
    'outlet_to_inlet_width_ratio', 'outlet_to_inlet_height_ratio',
    'outlet_to_inlet_velocity_ratio', 'inlet_aspect_ratio', 'outlet_aspect_ratio', 'deflection_deg', 'inlet_to_outlet_area_ratio'} | TRANSITION_QUANTITIES | ELBOW_QUANTITIES
ANGLES = ANGLE_QUANTITIES | {'deflection_deg','bend_angle_deg'}


def methods():
    """The files governing source access and table validation, separate from project evidence."""
    return tuple(Path(p).resolve() for p in (__file__, source_refs.__file__, workspace.__file__))


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def _valid_value(quantity, value):
    return number(value) and (0 <= value <= 180 if quantity in ANGLES else value > 0)


def _check_grid(grid, axes):
    if not axes:
        if grid is not None and not number(grid):
            raise ValueError('Finite signed coefficients or explicit null required')
        return
    if not isinstance(grid, list) or len(grid) != len(axes[0]['values']):
        raise ValueError('Coefficient grid shape differs from axes')
    for child in grid:
        _check_grid(child, axes[1:])


def _check_tables(data):
    keys = set()
    required = {'source_id', 'citation_location', 'classification', 'applicability_note', 'friction_scope',
        'product_guid', 'geometry_sha256', 'inlet_port_guid', 'outlet_port_guid', 'reference_port_guid', 'axes', 'coefficients'}
    for table in data['tables']:
        if (not isinstance(table, dict) or not required <= set(table)
                or set(table) - required - {'conditions', 'transition_flow_change', 'transition_family'}
                or any(not isinstance(table[k], str) or not table[k].strip()
                       for k in required - {'axes', 'coefficients'})):
            raise ValueError('Exact source-linked fitting-table record required')
        if table['source_id'] not in data['sources'] or not re.fullmatch('[0-9a-f]{64}', table['geometry_sha256']):
            raise ValueError('Known source and native body hash required')
        if (table['classification'] not in ('published correlation', 'manufacturer data', 'synthetic')
                or table['friction_scope'] not in ('local_dynamic_only', 'whole_fitting_including_internal_straights')):
            raise ValueError('Explicit source classification and friction convention required')
        if 'transition_flow_change' in table:
            flow = table['transition_flow_change']
            if not isinstance(flow, str) or flow not in ('contraction', 'expansion', 'mixed_width_height_change'):
                raise ValueError('Explicit supported transition source flow class required')
        if 'transition_family' in table:
            if not isinstance(table['transition_family'],str) or table['transition_family'] not in FAMILIES:
                raise ValueError('Supported centred transition family required')
        key = tuple(table[k] for k in ('product_guid', 'inlet_port_guid', 'outlet_port_guid'))
        if key in keys:
            raise ValueError('Duplicate fitting path table')
        keys.add(key)
        conditions = table.get('conditions', [])
        if not isinstance(conditions, list):
            raise ValueError('Native conditions must be a list')
        condition_names = set()
        for c in conditions:
            if (not isinstance(c, dict) or set(c) != {'quantity', 'minimum', 'maximum'}
                    or not isinstance(c['quantity'], str) or c['quantity'] not in QUANTITIES
                    or c['quantity'] in condition_names):
                raise ValueError('Unique supported native conditions required')
            condition_names.add(c['quantity'])
            lo, hi = c['minimum'], c['maximum']
            if not _valid_value(c['quantity'], lo) or not _valid_value(c['quantity'], hi) or lo > hi:
                raise ValueError('Finite ordered native condition bounds required')
        axes = table['axes']
        if not isinstance(axes, list) or not 1 <= len(axes) <= 3:
            raise ValueError('One to three bounded native quantity axes required')
        names = set()
        for axis in axes:
            if (not isinstance(axis, dict) or set(axis) != {'quantity', 'values'}
                    or not isinstance(axis['quantity'], str) or axis['quantity'] not in QUANTITIES
                    or axis['quantity'] in names):
                raise ValueError('Unique supported native quantity axes required')
            names.add(axis['quantity'])
            values = axis['values']
            if (not isinstance(values, list) or len(values) < 2
                    or not all(_valid_value(axis['quantity'], v) for v in values)
                    or any(b <= a for a, b in zip(values, values[1:]))):
                raise ValueError('Finite valid strictly increasing table axes required')
        _check_grid(table['coefficients'], axes)


def _read_basis(path):
    raw = path.read_bytes()
    data = json.loads(raw.decode('utf-8-sig'))
    if (not isinstance(data, dict) or set(data) != {'sources', 'tables'}
            or not isinstance(data['sources'], dict) or not data['sources']
            or not isinstance(data['tables'], list) or not data['tables']):
        raise ValueError('Nonempty source map and fitting tables required')
    return data, hashlib.sha256(raw).hexdigest()


def prepare(path):
    """Bind the parsed bytes and every cited document to one host workspace selection."""
    with workspace.input_batch() as selected:
        basis = selected.resolve(path)
        if basis is None:
            raise ValueError('Selected workspace fitting basis required')
        data, sha = _read_basis(basis)
        pins = {str(basis): sha}
        references = [(path, basis)]
        for source in data['sources'].values():
            if (not isinstance(source, dict) or set(source) != {'document', 'sha256', 'citation', 'edition'}
                    or any(not isinstance(value, str) or not value.strip() for value in source.values())):
                raise ValueError('Exact source document,hash,citation,edition required')
            link = basis.parent / source['document']
            document = selected.resolve(link)
            if (document is None or not document.is_file()
                    or source_refs.file_hash(document) != source['sha256']):
                raise ValueError('Source document hash or repository location differs')
            if pins.setdefault(str(document), source['sha256']) != source['sha256']:
                raise ValueError('Conflicting fitting source hashes for the same document')
            references.append((link, document))
        _check_tables(data)
        if (any(selected.resolve(link) != target for link, target in references)
                or any(source_refs.file_hash(name) != digest for name, digest in pins.items())):
            raise ValueError('Fitting basis or source document changed during validation')
    return data, pins
