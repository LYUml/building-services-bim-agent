"""Check planar arm extents against source rays."""
import math
import numpy as np
from . import rectangular_tee as tee, rectangular_transition as transition


def assess(review, spec, children, binding):
    if not isinstance(binding, dict) or set(binding) != {'source', 'node', 'arms'} or not isinstance(binding['source'], str) or not binding['source'].strip():
        raise ValueError('Exact source/node/arm binding required')
    arms = binding['arms']
    if not isinstance(arms, dict) or set(arms) != set(tee.NAMES) or any(not isinstance(v, str) or not v.strip() for v in arms.values()) or len(set(arms.values())) != 3:
        raise ValueError('Three unique explicit arm-to-section bindings required')
    if review.get('source_correspondence_pass') is not True: raise ValueError('Source-correspondent node review required')
    matches = [n for n in review['nodes'] if n['node'] == binding['node']]
    if len(matches) != 1 or matches[0]['degree'] != 3: raise ValueError('Exactly one three-section source node required')
    node = matches[0]; incidents = {i['section']: i for i in node['incidents']}
    if len(incidents) != 3 or set(incidents) != set(arms.values()): raise ValueError('Exact node incident-section coverage required')
    point = node['point_m']; origin = spec['placement']['origin_m']
    if math.dist(origin[:2], point[:2]) > 1e-8: raise ValueError('Fitting origin differs from source node XY')
    frames = tee.port_frames(spec); rows = []
    for arm, sid in arms.items():
        incident = incidents[sid]; frame = transition.port_frames(children[arm])['end'] if arm in children else frames[arm]
        direction = incident['outward_unit_vector']
        if not np.allclose(frame[:3, 2], direction, atol=1e-8, rtol=0) or abs(frame[2, 2]) > 1e-8:
            raise ValueError('Fitting outward arm differs from source planar ray')
        expected_direction = 'SINK' if incident['role'] == 'incoming' else 'SOURCE'
        if spec['port_directions'][arm] != expected_direction: raise ValueError('Declared supply direction differs from source tree')
        width, height = children[arm]['end_section_m'] if arm in children else [spec['internal_width_m'], spec['internal_height_m']]
        if not np.allclose([width, height], [incident['width_m'], incident['height_m']], atol=1e-10, rtol=0): raise ValueError('External fitting section differs from selected source size')
        delta = frame[:2, 3]-np.array(point[:2]); projected = float(np.dot(delta, direction[:2]))
        if projected <= 0 or np.linalg.norm(delta-projected*np.array(direction[:2])) > 1e-8: raise ValueError('Fitting end is not on its source forward ray')
        length = incident['source_centreline_length_m']
        if type(length) not in (int, float) or not math.isfinite(length) or length <= 0: raise ValueError('Positive source centreline length required')
        rows.append(dict(arm=arm, section=sid, source_line_handle=incident['line_handle'], width_m=width, height_m=height,
            outward_reach_m=projected, source_centreline_length_m=length, remaining_centreline_m=length-projected,
            extent_within_source_segment=projected <= length, external_end_xy_m=frame[:2, 3].tolist()))
    passed = all(r['extent_within_source_segment'] for r in rows)
    return dict(node=binding['node'], binding_source=binding['source'], arms=rows, plan_extent_check_pass=passed,
        status='review_required' if passed else 'fail', installation_elevation_verified=False, section_roll_verified=False,
        neighbouring_end_fitting_trim_verified=False, design_accepted=False,
        pending=['Opposite-end fitting consumption on each source segment', 'Actual installation elevation and section roll',
            'Outer-envelope/obstacle and product-joint clearances', 'Sheet-normal construction/product selection', 'Fitting loss and full network/requirement acceptance'],
        scope='Necessary XY source-ray/end-size/extent checks for one local fitting composition; remaining centreline is not installed straight length or proof of available space')
