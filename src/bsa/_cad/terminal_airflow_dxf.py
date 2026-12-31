"""Project source rooms and terminal flows into an editable monochrome DXF."""
import importlib.metadata
import math

import ezdxf

LAYERS = ('BSA_ROOM', 'BSA_TERMINAL_CENTER', 'BSA_FLOW', 'BSA_ROOM_LABEL')


def check_runtime():
    if importlib.metadata.version('ezdxf') != '1.4.5':
        raise ValueError('Pinned ezdxf1.4.5 required')


def layout(report,producer,settings):
    if set(settings)-{'title_block'}!={'annotation_height_m','source'} or not isinstance(settings['source'],str) or not settings['source'].strip():raise ValueError('Explicit sourced annotation settings required')
    height=settings['annotation_height_m']
    if type(height) not in (int,float) or not math.isfinite(height) or not .001<=height<=1:raise ValueError('Annotation height must be .001 to1 metre')
    rows=[];flow_labels=[]
    bindings = {}
    for room_number,space in enumerate(producer['payload']['spaces'],1):
        room=report['calculation']['rooms'][space['id']]
        tag = f"R{room_number}"
        bindings[tag] = dict(room_id=space['id'], terminals={})
        if producer['payload_schema']=='bsa.spatial-polygons/1':vertices=space['boundary_vertices']
        else:
            x,y,_=space['origin_m'];a,b,_=space['size_m'];vertices=[[x,y],[x+a,y],[x+a,y+b],[x,y+b]]
        rows.append(dict(kind='LWPOLYLINE',layer='BSA_ROOM',points=[[float(x),float(y)] for x,y in vertices],closed=True))
        for terminal_number,terminal in enumerate(room['allocation']['terminals'],1):
            x,y=terminal['center_m'];q=terminal['maximum_flow_L_s'];minimum=terminal['minimum_flow_L_s']
            rows.append(dict(kind='POINT',layer='BSA_TERMINAL_CENTER',point=[float(x),float(y),0.]))
            text = f"{tag}-T{terminal_number}"
            bindings[tag]['terminals'][text] = terminal['id']
            rows.append(dict(kind='TEXT',layer='BSA_FLOW',text=text,point=[float(x-height*1.5),float(y+height),0.],height=height))
            flow_labels.append(f'{text}   {q:.1f} / {minimum:.1f} L/s')
        x=min(p[0] for p in vertices);y=min(p[1] for p in vertices)
        rows.append(dict(kind='TEXT',layer='BSA_ROOM_LABEL',text=f"{tag} | floor z={room['floor_elevation_m']:.3f} m",point=[float(x),float(y-height*2),0.],height=height))
    boundaries=[r for r in rows if r['kind']=='LWPOLYLINE']
    x=min(p[0] for r in boundaries for p in r['points']);y=min(p[1] for r in boundaries for p in r['points'])
    notes=['TERMINAL AIRFLOW SCHEMATIC','Crosses: terminal centres. Values: maximum/minimum airflow in L/s.',
        'Plan projection only. No equipment size,duct routing or installation approval.']
    for index,text in enumerate(notes,1):
        rows.append(dict(kind='TEXT',layer='BSA_ROOM_LABEL',text=text,point=[x,y-height*(4+index*2),0.],height=height))
    for index,text in enumerate(flow_labels):
        rows.append(dict(kind='TEXT',layer='BSA_FLOW',text=text,point=[x,y-height*(12+index*2),0.],height=height))
    if 'title_block' in settings:
        block=settings['title_block']
        fields=('project','title','drawing_id','status')
        if (not isinstance(block,dict) or set(block)!={*fields,'scale_denominator'}
                or any(not isinstance(block[name],str) or not block[name].strip() or not block[name].isprintable() for name in fields)
                or type(block['scale_denominator']) is not int or block['scale_denominator']<1):
            raise ValueError('A sheet title requires project, drawing title, identifier, issue status and positive scale denominator')
        lines=[block['project'],block['title'],f"{block['drawing_id']}  |  1:{block['scale_denominator']}  |  Model units: m  |  {block['status']}"]
        bottom=max(p[1] for r in boundaries for p in r['points'])+3*height
        top=bottom+7*height
        right=x+(max(map(len,lines))+4)*height
        rows.append(dict(kind='LWPOLYLINE',layer='BSA_ROOM_LABEL',points=[[x,bottom],[right,bottom],[right,top],[x,top]],closed=True))
        for index,line in enumerate(lines):
            rows.append(dict(kind='TEXT',layer='BSA_ROOM_LABEL',text=line,point=[x+height,top-(2+2*index)*height,0.],height=height))
    return rows, bindings


def expected(report, producer, settings):
    return layout(report, producer, settings)[0]


def inspect(doc):
    if doc.units!=ezdxf.units.M:raise ValueError('Saved schematic must use metres')
    rows=[]
    for entity in doc.modelspace():
        if entity.dxf.invisible:
            raise ValueError('Visible schematic entities required')
        kind=entity.dxftype();row=dict(kind=kind,layer=entity.dxf.layer)
        if kind=='LWPOLYLINE':
            if entity.dxf.elevation!=0 or any(p[2]!=0 or p[3]!=0 or p[4]!=0 for p in entity.get_points()):raise ValueError('Unmodified planar room boundaries required')
            row.update(points=[[float(x),float(y)] for x,y in entity.get_points('xy')],closed=entity.closed)
        elif kind=='POINT':row['point']=list(entity.dxf.location)
        elif kind=='TEXT':
            if entity.dxf.rotation!=0 or entity.dxf.width!=1 or entity.dxf.oblique!=0 or entity.dxf.style!='Standard' or entity.dxf.halign!=0 or entity.dxf.valign!=0 or tuple(entity.dxf.extrusion)!=(0.,0.,1.):raise ValueError('Unmodified plain schematic text required')
            row.update(text=entity.dxf.text,point=list(entity.dxf.insert),height=entity.dxf.height)
        else:raise ValueError('Unexpected schematic entity')
        rows.append(row)
    return rows


def save(path, rows, height):
    doc=ezdxf.new('R2013');doc.units=ezdxf.units.M
    for name in LAYERS:
        doc.layers.new(name, dxfattribs={'color': 7})
    model=doc.modelspace()
    for row in rows:
        attrs=dict(layer=row['layer'])
        if row['kind']=='LWPOLYLINE':model.add_lwpolyline(row['points'],close=True,dxfattribs=attrs)
        elif row['kind']=='POINT':model.add_point(row['point'],dxfattribs=attrs)
        else:model.add_text(row['text'],dxfattribs=dict(attrs,height=row['height'],insert=row['point']))
    doc.header['$PDMODE']=3;doc.header['$PDSIZE']=height
    doc.saveas(path)


def read(path, height):
    doc = ezdxf.readfile(path)
    if doc.header.get('$PDMODE') != 3 or doc.header.get('$PDSIZE') != height:
        raise ValueError('Terminal cross markers differ from source replay')
    for name in LAYERS:
        if name not in doc.layers:
            raise ValueError('Required schematic layer missing')
        layer = doc.layers.get(name)
        if layer.is_off() or layer.is_frozen() or not layer.dxf.plot:
            raise ValueError('Visible, plottable schematic layers required')
    return inspect(doc)
