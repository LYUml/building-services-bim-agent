"""Render checked route rows and re-open their linked DXF entities."""

from collections import Counter
import html
import json
import math

from . import route_annotations
from .cad_overlay import identity, reconcile, snapshot
from .engine import ProjectError
from .route_annotation_audit import audit_saved, label_text


def draw(rows, settings, out, obstacles=()):
    import ezdxf
    axes = [{'X':0,'Y':1,'Z':2}[a] for a in settings['projection_axes']]
    height = settings['annotation_height_m']
    boxes=[o['bounds_m'] for o in obstacles]
    annotation = (route_annotations.layout(rows, axes, height, boxes) if obstacles
                  else route_annotations.layout(rows, axes, height))
    plans = {p['guid']:p for p in annotation['pieces']}
    doc = ezdxf.new('R2018'); doc.header['$INSUNITS'] = 6
    doc.appids.new('BSA_IFC')
    for name, color in (('BSA_PIPE_AXIS',4),('BSA_PIPE_OUTLINE',7),('BSA_LABEL',7),('BSA_LEADER',8)):
        doc.layers.new(name, dxfattribs={'color':color})
    ms = doc.modelspace(); svg = []
    if obstacles:doc.layers.new('BSA_OBSTACLE',dxfattribs={'color':3})
    def add(entity, row):
        entity.set_xdata('BSA_IFC', [(1000,row['guid'])])
        return entity
    def line(a,b,layer,row):
        add(ms.add_line(a,b,dxfattribs={'layer':layer}),row)
        svg.append(f'<line x1="{a[0]}" y1="{-a[1]}" x2="{b[0]}" y2="{-b[1]}" stroke="black" stroke-width="{height/12}"/>')
    for obstacle in obstacles:
        x0,y0,x1,y1=obstacle['bounds_m'];corners=[[x0,y0],[x1,y0],[x1,y1],[x0,y1]]
        for a,b in zip(corners,corners[1:]+corners[:1]):line(a,b,'BSA_OBSTACLE',obstacle)
        label=obstacle['id'];position=(x0+height/2,y0+height)
        width=max(.01,min(1.,(x1-x0-height)/(height*max(1,len(label)))))
        add(ms.add_text(label,dxfattribs={'height':height,'width':width,'insert':position,'layer':'BSA_OBSTACLE'}),obstacle)
        svg.append(f'<text x="{position[0]}" y="{-position[1]}" font-size="{height}" textLength="{height*len(label)*width*.7}" lengthAdjust="spacingAndGlyphs">{html.escape(label)}</text>')
    for row in sorted(rows, key=lambda r:plans[r['guid']]['label_position_m'][1]):
        a,b = [[p[i] for i in axes] for p in (row['start_world_m'],row['end_world_m'])]
        if row['centreline_radius_m'] is None:
            line(a,b,'BSA_PIPE_AXIS',row)
            length = math.dist(a,b);normal = [-(b[1]-a[1])/length,(b[0]-a[0])/length]
            for sign in (-1,1):
                offset = [sign*row['outside_diameter_m']/2*n for n in normal]
                line([x+y for x,y in zip(a,offset)],[x+y for x,y in zip(b,offset)],'BSA_PIPE_OUTLINE',row)
        else:
            c = row['projected_centre_m'];radius = row['centreline_radius_m']
            start,end = row['start_angle_deg'],row['end_angle_deg']
            for r, layer in ((radius,'BSA_PIPE_AXIS'),(radius-row['outside_diameter_m']/2,'BSA_PIPE_OUTLINE'),(radius+row['outside_diameter_m']/2,'BSA_PIPE_OUTLINE')):
                add(ms.add_arc(c,r,start,end,dxfattribs={'layer':layer}),row)
                p,q = [[c[0]+r*math.cos(math.radians(t)),c[1]+r*math.sin(math.radians(t))] for t in (start,end)]
                svg.append(f'<path d="M {p[0]} {-p[1]} A {r} {r} 0 0 0 {q[0]} {-q[1]}" fill="none" stroke="black" stroke-width="{height/12}"/>')
        plan = plans[row['guid']]
        label_x, label_y = plan['label_position_m']
        label = label_text(row)
        for p,q in zip(plan['leader_points_m'],plan['leader_points_m'][1:]):
            line(p,q,'BSA_LEADER',row)
        add(ms.add_text(label,dxfattribs={'height':height,'insert':(label_x,label_y),'layer':'BSA_LABEL'}),row)
        svg.append(f'<text x="{label_x}" y="{-label_y}" font-size="{height}">{html.escape(label)}</text>')
    titles = [' / '.join(settings['projection_axes'])+f" route plane {rows[0]['plane_coordinate_m']:g} m; coordinates m",
              'Axis and OD outlines; generic geometry; product/installation acceptance pending']
    drawing_bottom=min([p['bounds_m'][1] for p in plans.values()]
                       +[q[1] for p in plans.values() for q in p['leader_points_m']]
                       +[p['label_position_m'][1] for p in plans.values()]
                       +[o['bounds_m'][1] for o in obstacles])
    for i,title in enumerate(titles):
        x = min(p['bounds_m'][0] for p in plans.values());y = drawing_bottom-(3+i*1.8)*height
        ms.add_text(title,dxfattribs={'height':height,'insert':(x,y),'layer':'BSA_LABEL'})
        svg.append(f'<text x="{x}" y="{-y}" font-size="{height}">{html.escape(title)}</text>')
    path = out/'segments.dxf';doc.saveas(path)
    reconcile(snapshot(doc),path)
    saved = ezdxf.readfile(path)
    if saved.header['$INSUNITS'] != 6 or len(saved.modelspace().query('*[layer=="BSA_PIPE_AXIS"]')) != len(rows):
        raise ProjectError('saved route units/axis entity coverage mismatch')
    if identity(doc) != identity(saved):
        raise ProjectError('saved route IFC identity mismatch')
    def key(guid,a,b):return (guid,tuple(round(v,9) for v in a[:2]),tuple(round(v,9) for v in b[:2]))
    expected = Counter(key(p['guid'],a,b) for p in plans.values() for a,b in zip(p['leader_points_m'],p['leader_points_m'][1:]))
    actual = Counter(key(e.get_xdata('BSA_IFC')[0].value,list(e.dxf.start),list(e.dxf.end)) for e in saved.modelspace().query('LINE[layer=="BSA_LEADER"]'))
    if expected != actual:raise ProjectError('saved annotation leaders differ from proven layout')
    annotation['saved_leader_paths_match'] = True
    annotation['independent_saved_audit'] = audit_saved(path,rows,axes,height,annotation,boxes)
    (out/'annotation-layout.json').write_text(json.dumps(annotation,indent=2),encoding='utf-8')
    from ezdxf import bbox
    bounds = bbox.extents(saved.modelspace());margin = 2*height
    lo,hi = bounds.extmin,bounds.extmax
    (out/'preview.svg').write_text(f'<svg xmlns="http://www.w3.org/2000/svg" font-family="monospace" viewBox="{lo.x-margin} {-hi.y-margin} {hi.x-lo.x+2*margin} {hi.y-lo.y+2*margin}">'+''.join(svg)+'</svg>',encoding='utf-8')
    return annotation
