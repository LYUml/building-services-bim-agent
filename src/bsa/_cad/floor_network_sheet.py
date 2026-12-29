"""Author a dimensioned floor plan and schedule from an independently reopened native RVT."""
import math
from pathlib import Path

from . import drawing_document, workspace
from .source_refs import file_hash as digest
from .floor_branches import read, write
from .floor_network_check import check
from ._cad.ring_area import projected_area


def size_text(port):
    sizes=" x ".join(f"{v:.1f}" for v in port["size_mm"])
    return ("D" if port["shape"]=="Round" else "")+sizes


def duct_marks(duct, elements):
    """A shared row can identify a rigid runout and its same-size, same-duty flex."""
    names=[duct["mark"]]
    if not duct["mark"]:
        return names
    for p in duct["ports"]:
        for key,peer_id in p["peers"]:
            other=elements[key]
            tag=other.get("mark")
            if other["category"]!="OST_FlexDuctCurves" or not tag:
                continue
            peer=next(item for item in other["ports"] if item["id"]==peer_id)
            if peer["size_mm"]!=p["size_mm"] or abs(duct["flow_l_s"]-other["flow_l_s"])>0.01:
                continue
            if "-" in tag and tag.rpartition("-")[0]==duct["mark"].rpartition("-")[0]:
                names.append(duct["mark"]+" / -"+tag.rpartition("-")[2])
    return names


def recipe(native, checked):
    from shapely.geometry import Point, Polygon
    from ._cad.room_label import polylabel
    elements={e["id"]:e for e in native["elements"]}
    all_rooms=native["architecture"]["rooms"]
    rooms={r["number"]:r for r in all_rooms}
    selected=[rooms[b["room"]] for b in checked["branches"]]
    bounds=[Polygon([p[:2] for p in r["loops_mm"][0]]).bounds for r in selected]
    west,south=min(b[0] for b in bounds),min(b[1] for b in bounds)
    east,north=max(b[2] for b in bounds),max(b[3] for b in bounds)
    if east-west>12500 or north-south>4400 or len(selected)!=2:
        raise ValueError("This 1:50 A3 two-bay detail needs adjacent bays within 12500 by 4400 mm")
    x0,y0=west-1050,south-5250
    x1,y1=x0+20000,y0+13850
    layers={k:dict(color=c,lineweight=w) for k,c,w in [
        ("A-ROOM",8,25),("A-OPENING",8,13),("M-DUCT",5,35),("M-FLEX",4,25),("M-CL",4,13),
        ("M-EQUIP",3,35),("M-TEXT",7,18),("M-DIM",7,13),("M-TABLE",8,13),("A-KEY",8,13)]}
    rows=[]
    sheet_source="Native RVT SHA-256 "+checked["model_sha256"]
    def add(kind,layer,source,**fields):
        rows.append(dict(id="HV-"+str(len(rows)+1),kind=kind,layer=layer,classification="given",source=source,**fields))
    def line(a,b,layer="M-TABLE",source=sheet_source):
        if a!=b:add("line",layer,source,start=list(a),end=list(b))
    def poly(points,layer,source,closed=True):
        add("polyline",layer,source,points=[list(p) for p in points],closed=closed)
    def label(x,y,value,h=110,layer="M-TEXT",source=sheet_source):
        add("text",layer,source,insert=[x,y],text=value,height=h,rotation=0)
    def dimension(a,b,d,src):
        add("dimension","M-DIM",src,p1=list(a),p2=list(b),distance=d,text_height=95)
    def rect(ax,ay,bx,by,layer,src):
        poly([(ax,ay),(bx,ay),(bx,by),(ax,by)],layer,src)
    def tube(path,width,src,layer):
        pts=[]
        for p in path:
            if not pts or math.dist(p[:2],pts[-1])>.01:pts.append(p[:2])
        if len(pts)<2:return
        poly(pts,"M-CL",src,False)
        for a,b in zip(pts,pts[1:]):
            length=math.dist(a,b)
            nx,ny=-(b[1]-a[1])/length,(b[0]-a[0])/length
            for s in (-1,1):
                off=width*s/2
                line((a[0]+nx*off,a[1]+ny*off),(b[0]+nx*off,b[1]+ny*off),layer,src)
            if layer=="M-FLEX":
                for i in range(1,max(1,round(length/95))):
                    f=i/max(1,round(length/95))
                    cx,cy=a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f
                    line((cx-nx*width/2,cy-ny*width/2),(cx+nx*width/2,cy+ny*width/2),layer,src)
    for b in checked["branches"]:
        room=rooms[b["room"]]
        ring=[p[:2] for p in room["loops_mm"][0]]
        shape=Polygon(ring)
        if abs(projected_area(ring)/1e6-room["area_m2"])>.02:
            raise ValueError("Issued bay boundary does not reconcile with the native room area: "+room["number"])
        left,low,right,high=shape.bounds
        src=room["uid"]
        poly(ring,"A-ROOM",src)
        for op in native["architecture"].get("openings",[]):
            x,y=op["xyz_mm"][:2]
            if shape.boundary.distance(Point(x,y))<220 and shape.buffer(220).contains(Point(x,y)):
                nx,ny=op["axis"][:2]
                w=op["width_mm"]/2
                line((x-nx*w,y-ny*w),(x+nx*w,y+ny*w),"A-OPENING",op["uid"])
        label(left+170,high-240,room["name"].upper()+" "+b["room"],140,source=src)
        vav=elements[b["vav"]]
        terms=[elements[k] for k in b["terminals"]]
        for k in b["element_ids"]:
            e=elements[k]
            ports=e["ports"]
            if e.get("path_mm"):
                tube(e["path_mm"],ports[0]["size_mm"][0],e["uid"],
                     "M-FLEX" if e["category"]=="OST_FlexDuctCurves" else "M-DUCT")
            elif "takeoff" in e.get("family","").lower():
                trunk=next((elements[n] for p in ports for n,_ in p["peers"] if elements[n]["category"]=="OST_DuctCurves"
                            and len(elements[n]["ports"])>2),None)
                p=next((p for p in trunk["ports"] if any(n==k for n,_ in p["peers"])),None) if trunk else None
                if p:
                    ends=sorted(ports,key=lambda c:math.dist(c["xyz_mm"],p["xyz_mm"]))
                    tube([p["xyz_mm"],ends[-1]["xyz_mm"]],ends[-1]["size_mm"][0],e["uid"],"M-DUCT")
            elif "endcap" in e.get("family","").lower():
                x,y=e["xyz_mm"][:2];w=ports[0]["size_mm"][0]
                line((x,y-w/2),(x,y+w/2),"M-EQUIP",e["uid"])
        vlo,vhi=vav["bounds_mm"]
        rect(vlo[0],vlo[1],vhi[0],vhi[1],"M-EQUIP",vav["uid"])
        label(vlo[0],vhi[1]+105,vav["mark"],115,source=vav["uid"])
        for p in b["interfaces"]:
            primary=p["shape"]=="Round"
            x,y=(b["primary_handoff"]["xyz_mm"] if primary else p["xyz_mm"])[:2]
            add("circle","M-EQUIP",vav["uid"],center=[x,y],radius=38)
            dy=85 if primary else -85
            line((x+38,y),(x+165,y+dy),"M-EQUIP",vav["uid"])
            label(x+180,y+dy-30,"P" if primary else "S",90,source=vav["uid"])
        for t in terms:
            x,y=t["xyz_mm"][:2]
            lo,hi=t["bounds_mm"]
            rect(lo[0],lo[1],hi[0],hi[1],"M-EQUIP",t["uid"])
            line(lo[:2],hi[:2],"M-EQUIP",t["uid"])
            line((lo[0],hi[1]),(hi[0],lo[1]),"M-EQUIP",t["uid"])
            tx,ty=(hi[0]+95,y+60) if y>(low+high)/2 else (x-380,lo[1]-145)
            reserve = max(110*len(t["mark"]), 102*len(f'{t["flow_l_s"]:g} L/s'))
            if tx + reserve + 95 > right:
                tx = lo[0] - 95 - reserve
            label(tx,ty,t["mark"],110,source=t["uid"])
            label(tx,ty-145,f'{t["flow_l_s"]:g} L/s',102,source=t["uid"])
        main_port=next(p for p in vav["ports"] if p["direction"]=="Out")
        anchor=main_port["xyz_mm"]
        first_x=min(t["xyz_mm"][0] for t in terms)
        label(first_x+155,anchor[1]+240,size_text(main_port)+"   "+f'{b["discharge_l_s"]:g} L/s',96,source=vav["uid"])
        chain=[left,*sorted(t["xyz_mm"][0] for t in terms),right]
        for a,c in zip(chain,chain[1:]):
            dimension((a,high),(c,high),360,src)
        dimension((left,low),(right,low),-460,src)
        sy=y1-2800
        label(left,sy+620,vav["mark"]+"    /    AIRFLOW DIAGRAM    /    NTS",115,source=vav["uid"])
        box=(left+85,sy-125,left+1280,sy+145)
        rect(*box,"M-EQUIP",vav["uid"])
        label(left+180,sy-40,f'{b["discharge_l_s"]:g} L/s',110,source=vav["uid"])
        fork=left+1890
        line((box[2],sy),(fork,sy),"M-DUCT",vav["uid"])
        line((fork,sy-260),(fork,sy+260),"M-DUCT",vav["uid"])
        for t,dy in zip(terms,(260,-260)):
            line((fork,sy+dy),(fork+520,sy+dy),"M-DUCT",t["uid"])
            label(fork+615,sy+dy-55,f'{t["mark"]}   {t["flow_l_s"]:g} L/s',110,source=t["uid"])
    rx=x0+13580
    line((rx-205,y0+600),(rx-205,y1-985))
    label(x0+500,y1-1200,"SUPPLY AIR PLAN",170)
    label(x0+500,y1-1430,"Level 1    /    Linked architectural room boundaries    /    1:50",110)
    label(rx,y1-1200,"AIR DISTRIBUTION SCHEDULE",170)
    label(rx,y1-1430,"Dimensions in mm   |   Design supply flow in L/s",104)
    y=y1-1870
    for b in checked["branches"]:
        room=rooms[b["room"]]
        rmin=Polygon([p[:2] for p in room["loops_mm"][0]]).bounds
        vav=elements[b["vav"]]
        label(rx,y,room["name"].upper()+" "+b["room"]+f'   |   {b["area_m2"]:.2f} m2',134)
        y-=230
        line((rx,y),(x1-520,y));y-=230
        cols=(rx,rx+1420,rx+3110,rx+4080,rx+4940)
        for col,title in zip(cols,("MARK","DUCT / NECK","L/s","EAST*","NORTH*")):label(col,y,title,100)
        y-=230
        for e in [vav,*[elements[k] for k in b["terminals"]]]:
            p=next((p for p in e["ports"] if p["direction"]=="Out"),e["ports"][0])
            x,yy=e["xyz_mm"][:2]
            flow=b["discharge_l_s"] if e["id"]==b["vav"] else e["flow_l_s"]
            for col,val in zip(cols,(e["mark"],size_text(p),f'{flow:g}',f'{x-rmin[0]:.0f}',f'{yy-rmin[1]:.0f}')):
                label(col,y,val,100,source=e["uid"])
            y-=240
        label(rx,y,"* From the inside southwest room corner.",92)
        y-=490
    label(rx,y,"CONNECTIONS AND LEVELS",140);y-=255
    for desc in ("Main duct and flex sizes follow the saved RVT.",
                 "Each VAV supply discharge feeds two diffusers.",
                 "Each round branch takes off from the main.",
                 "The main terminates at its native end cap."):
        label(rx,y,desc,99);y-=195
    y-=120
    for b in checked["branches"]:
        v=elements[b["vav"]];term=elements[b["terminals"][0]]
        ip=next(p for p in b["interfaces"] if p["shape"]=="Round")
        label(rx,y,v["mark"]+f'  |  primary inlet {size_text(ip)}, {ip["flow_l_s"]:g} L/s',100);y-=185
        label(rx,y,f'Supply CL {v["xyz_mm"][2]:.0f}  /  ceiling {term["xyz_mm"][2]:.0f} above level',100);y-=280
    for desc in ("P   Primary supply tie-in point.",
                 "S   Secondary inlet draws plenum air.",
                 "Central plant and balancing are outside this issue."):
        label(rx,y,desc,98);y-=190
    y-=250
    label(rx,y,"DUCT SIZE AND VELOCITY CHECK",138);y-=260
    duct_columns=(rx,rx+1870,rx+3330,rx+4410)
    for col,title in zip(duct_columns,("DUCT","SIZE (mm)","L/s","m/s")):label(col,y,title,103)
    y-=125;line((rx,y),(x1-520,y));y-=215
    for b in checked["branches"]:
        for k in b["element_ids"]:
            e=elements[k]
            if e["category"]!="OST_DuctCurves":continue
            p=e["ports"][0]
            a=p["size_mm"]
            area=(math.pi*a[0]**2/4 if p["shape"]=="Round" else a[0]*a[1])/1e6
            speed=e["flow_l_s"]/1000/area
            for col,val in zip(duct_columns,(duct_marks(e,elements)[-1],size_text(p),f'{e["flow_l_s"]:g}',f'{speed:.2f}')):
                label(col,y,val,100,source=e["uid"])
            y-=205
        y-=90
    label(rx,y-70,"Mean velocity = saved flow / nominal duct area.",99)
    line((rx,y0+1550),(x1-520,y0+1550))
    label(rx,y0+1230,"MECHANICAL    /    COORDINATION ISSUE",140)
    label(rx,y0+940,"HV-01    |    LEVEL 1     |    A3     |    1:50",114)
    label(rx,y0+670,"Source RVT  "+checked["model_sha256"][:16],102)
    label(x0+500,y0+4300,"LEVEL 1 KEY PLAN",135)
    key_pts=[p for r in all_rooms for ring in r["loops_mm"] for p in ring]
    kx,ky=min(p[0] for p in key_pts),min(p[1] for p in key_pts)
    for r in all_rooms:
        for ring in r["loops_mm"]:
            pts=[[x0+550+(p[0]-kx)*0.21,y0+1280+(p[1]-ky)*0.21] for p in ring]
            poly(pts,"A-KEY",r["uid"])
            if r in selected:
                rect(min(p[0] for p in pts)+32,min(p[1] for p in pts)+32,
                     max(p[0] for p in pts)-32,max(p[1] for p in pts)-32,"M-EQUIP",r["uid"])
                centre=polylabel(Polygon(pts),tolerance=1.0)
                label(centre.x-27*len(r["number"]),centre.y-45,r["number"],100,source=r["uid"])
    lx=x0+6500;ly=y0+4200
    label(lx,ly,"PLAN LEGEND",135)
    for i,(name,layer) in enumerate((("Rigid supply duct","M-DUCT"),("Flexible final connection","M-FLEX"))):
        cy=ly-370-i*310;tube([[lx,cy],[lx+580,cy]],120,sheet_source,layer)
        label(lx+720,cy-42,name,110)
    label(lx,ly-1150,"VAV  Variable air volume unit",105)
    label(lx,ly-1380,"SA    Ceiling supply diffuser",105)
    label(lx,ly-1610,"D     Circular duct diameter",105)
    label(lx,ly-1840,"CL   Duct centreline",105)
    return dict(schema="bsa.drawing-document/1",source=sheet_source,units="mm",layers=layers,blocks={},
                entities=rows,sheet=dict(paper="A3",window=[x0,y0,x1,y1],scale=50,title="LEVEL 1    /    SALES OFFICES    /    SUPPLY AIR",
                number="HV-01",reference_length=1000))


def run(inventory,reopened,brief,model,out,*,autocad=None):
    out=Path(out).resolve()
    if not workspace.intake_output(out):
        raise ValueError("Expected a new project drawing output")
    verified=check(inventory,reopened,brief,model)
    native=read(reopened)
    spec=recipe(native,verified)
    out.mkdir(parents=True,exist_ok=False)
    project=out/"drawing.json"
    write(project,spec)
    drawing=drawing_document.run(project,out/"sheet",autocad=autocad)
    result=dict(model=verified,drawing=drawing,source_readback_sha256=digest(Path(reopened)))
    if autocad:
        result["native_sheet_correspondence"]=reconcile(native,verified,spec,out/"sheet/reopened/source-export.dxf")
    write(out/"floor-sheet.json",result)
    return result


def reconcile(native,verified,spec,reopened_dxf):
    """Measure reopened DWG entities with native Revit IDs and independent arithmetic."""
    from collections import defaultdict
    from decimal import Decimal
    import ezdxf
    from ezdxf import bbox
    from .floor_network_check import require

    indexed={r["id"]:r["source"] for r in spec["entities"]}
    actual=defaultdict(list)
    for e in ezdxf.readfile(reopened_dxf).modelspace():
        if e.has_xdata("BSA_DRAWING"):
            key=e.get_xdata("BSA_DRAWING")[0].value
            require(key in indexed,"Unknown native DWG entity identity")
            actual[indexed[key]].append(e)
    elements={e["id"]:e for e in native["elements"]}
    checked=[]
    terminal_labels = 0
    for branch in verified["branches"]:
        room=next(r for r in native["architecture"]["rooms"] if r["number"]==branch["room"])
        bounds=room["loops_mm"][0]
        west,south=min(p[0] for p in bounds),min(p[1] for p in bounds)
        east=max(p[0] for p in bounds)
        north=max(p[1] for p in bounds)
        terms=[elements[k] for k in branch["terminals"]]
        for term in terms:
            labels = [e for e in actual[term["uid"]] if e.dxftype()=="TEXT" and
                      west < e.dxf.insert.x < east and south < e.dxf.insert.y < north]
            require(sorted(e.dxf.text for e in labels) == sorted([term["mark"], f'{term["flow_l_s"]:g} L/s']),
                    "Missing room-specific diffuser mark or airflow label")
            for label in labels:
                ext = bbox.extents([label])
                require(ext.has_data and west < ext.extmin.x and ext.extmax.x < east
                        and south < ext.extmin.y and ext.extmax.y < north,
                        "A reopened diffuser label crosses its room boundary")
                terminal_labels += 1
        xs=[west,*sorted(t["xyz_mm"][0] for t in terms),east]
        expected=sorted([b-a for a,b in zip(xs,xs[1:])]+[east-west])
        dims=sorted(e.get_measurement() for e in actual[room["uid"]] if e.dxftype()=="DIMENSION")
        require(len(dims)==len(expected) and all(abs(a-b)<0.02 for a,b in zip(dims,expected)),
                "Native DWG setting-out differs from reopened RVT coordinates")
        for e in [elements[k] for k in branch["element_ids"]]:
            tags=[a.dxf.text for a in actual[e["uid"]] if a.dxftype()=="TEXT"]
            if e["category"] in ("OST_DuctTerminal","OST_MechanicalEquipment"):
                x,y=e["xyz_mm"][:2]
                q=branch["discharge_l_s"] if e["id"]==branch["vav"] else e["flow_l_s"]
                require(all(value in tags for value in (e["mark"],f"{q:g}",f"{x-west:.0f}",f"{y-south:.0f}")),
                        "Device mark, setting-out or native duty missing in the DWG schedule")
            if e["category"]!="OST_DuctCurves":continue
            port=e["ports"][0]
            dims_mm=port["size_mm"]
            diameter=port["shape"]=="Round"
            width=Decimal(str(dims_mm[0]))/1000
            area=Decimal(str(math.pi))*width**2/4 if diameter else width*Decimal(str(dims_mm[1]))/1000
            v=Decimal(str(e["flow_l_s"]))/1000/area
            sizes="D"+f"{dims_mm[0]:.1f}" if diameter else f"{dims_mm[0]:.1f} x {dims_mm[1]:.1f}"
            require(any(name in tags for name in duct_marks(e,elements))
                    and all(value in tags for value in (sizes,f'{e["flow_l_s"]:g}',f'{v:.2f}')),
                    "Duct mark, size, flow or velocity is missing from the reopened DWG")
            lines=[a for a in actual[e["uid"]] if a.dxftype()=="LINE" and a.dxf.layer=="M-DUCT"]
            require(len(lines)==2,"Expected two rigid duct sides in the reopened DWG")
            a,b=lines
            start,end=a.dxf.start,a.dxf.end
            measured=(b.dxf.start-start).cross(end-start).magnitude/(end-start).magnitude
            require(abs(measured-dims_mm[0])<0.02,"DWG duct sides disagree with the native duct width")
            checked.append(dict(tag=e["mark"],native_id=e["id"],width_mm=round(measured,3),
                                flow_l_s=e["flow_l_s"],velocity_m_s=float(round(v,2))))
    return dict(checked_ducts=checked,checked_native_dimensions=4*len(verified["branches"]),
                checked_terminal_labels=terminal_labels,
                source_export_sha256=digest(Path(reopened_dxf)))
