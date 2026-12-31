"""Bind independently verified IFC spaces to the concept layout geometry."""
from .bim import inspect_spaces


def measured_envelope(ifc,source):
    """Return the measured spaces and exposed areas before any layout decisions."""
    from .thermal_binding import extract
    from .thermal_geometry import boxes,adjacency
    inspected=inspect_spaces(ifc,source)
    binding=dict(spaces=[dict(guid=r['guid'],id=r['id'],source='Concept geometry only; not established thermal boundary') for r in inspected])
    rows,audit=extract(ifc,binding)
    boxes(dict(spaces=rows));pairs=adjacency(rows)
    total_walls=sum(2*(r['size_m'][0]+r['size_m'][1])*r['size_m'][2] for r in rows)
    exterior_walls=total_walls-2*sum(r['area_m2'] for r in pairs if r['axis']!=2)
    horizontal=sum(r['size_m'][0]*r['size_m'][1] for r in rows)
    horizontal_contacts=sum(r['area_m2'] for r in pairs if r['axis']==2)
    exposed=horizontal-horizontal_contacts
    return rows,dict(geometry=audit,adjacency=pairs,exterior_vertical_face_area_m2=exterior_walls,
                     exposed_top_face_area_m2=exposed,exposed_bottom_face_area_m2=exposed)
