"""Bind neutral box geometry to a thermal model without reading workflow or provider records."""
import copy

from .annual_energy import validate
from .thermal_binding import validate_contract
from .thermal_geometry import adjacency, boxes


def prepare(module_result,template,binding):
    if module_result['execution']['status']!='completed' or module_result['payload_schema']!='bsa.spatial-boxes/1':raise ValueError('Completed neutral box-space producer required')
    if set(binding)!={'source','spaces','north_axis_deg'}:raise ValueError('Thermal mapping requires explicit source,space IDs and north axis;equipment binding unsupported')
    validate_contract(template,binding)
    payload=module_result['payload'];source={row['id']:row for row in payload['spaces']}
    if len(source)!=len(binding['spaces']) or set(source)!={r['guid'] for r in binding['spaces']}:raise ValueError('Thermal mapping must cover every neutral space exactly')
    rows=[dict(id=r['id'],source=r['source']+'; inherited neutral space '+r['guid'],origin_m=source[r['guid']]['origin_m'],size_m=source[r['guid']]['size_m']) for r in binding['spaces']]
    boxes(dict(spaces=rows))
    guids={r['id']:r['guid'] for r in binding['spaces']}
    def contacts(values,mapping):return sorted((tuple(sorted(mapping[v] for v in r['spaces'])),r['axis'],round(r['area_m2'],9)) for r in values)
    if contacts(adjacency(rows),guids)!=contacts(payload['contacts'],{k:k for k in source}):raise ValueError('Inherited contact geometry differs')
    project=copy.deepcopy(template);project['building']['spaces']=rows;project['building']['north_axis_deg']=binding['north_axis_deg'];validate(project)
    return project
