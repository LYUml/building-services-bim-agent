"""Issue editable duct and terminal schedules from a path-bound native Revit census."""
import json
import math
from pathlib import Path

from . import drawing_document, workspace
from . import section_duty
from .duct_label import rectangular_mm
from .source_refs import file_hash


CODES = {"Ducts":"D", "Flex Ducts":"F", "Air Terminals":"T"}
COLUMNS = (0, 29, 72, 97, 119, 144)
ROWS_PER_COLUMN = 31


def raw_number(row, field):
    p = row["parameters"][field]
    value = p.get("raw")
    if not p["exists"] or value is None:
        return None
    if p.get("storage_type") != "Double" or type(value) not in (int,float) or not math.isfinite(value):
        raise ValueError(f"Invalid native {field} on {row['unique_id']}")
    return value


def member(row, category):
    ports = [p for p in (row.get("mep") or {}).get("connectors",[]) if p["domain"] == "hvac"]
    shape, sizes = None, []
    if category == "Air Terminals":
        if len(ports) == 1:
            p = ports[0]
            shape = p["shape"]
            sizes = [p["diameter"]] if shape == "round" else [p["width"],p["height"]] if shape in ("rectangular","oval") else []
    else:
        d,w,h = [raw_number(row, "RBS_CURVE_"+f+"_PARAM") for f in ("DIAMETER","WIDTH","HEIGHT")]
        if d and not w and not h:
            shape, sizes = "round", [d*304.8]
        elif w and h and not d:
            identified = {p["shape"] for p in ports if p.get("shape") in ("rectangular","oval")}
            if len(identified)==1:
                shape, sizes = identified.pop(), [w*304.8,h*304.8]
    if any(type(v) not in (int,float) or not math.isfinite(v) or v <= 0 for v in sizes):
        raise ValueError("Invalid native section on " + row["unique_id"])
    area, diameter = None, None
    if shape == "round":
        area, diameter = section_duty.round_area(sizes[0]/1000), sizes[0]
    elif shape == "rectangular":
        area = section_duty.rectangular_area(sizes[0]/1000, sizes[1]/1000)
        diameter = section_duty.rectangular_hydraulic_diameter(*sizes)
    q = raw_number(row, "RBS_DUCT_FLOW_PARAM")
    flow = None if q is None else q*28.316846592
    velocity = None if area is None or flow is None else section_duty.velocity(flow/1000,area)
    return dict(id=row["element_id"],uid=row["unique_id"],code=CODES[category],shape=shape,sizes_mm=sizes,
                flow_l_s=flow,area_m2=area,hydraulic_diameter_mm=diameter,velocity_m_s=velocity)


def printed(row):
    sizes = row["sizes_mm"]
    section = "UNRESOLVED"
    if row["shape"] == "round":
        section = f"D {sizes[0]:.1f}"
    elif row["shape"] in ("rectangular","oval"):
        section = f"{sizes[0]:.1f} x {sizes[1]:.1f}" + (" OV" if row["shape"]=="oval" else "")
    def fixed(key, decimals):
        value=row[key]
        return "N/A" if value is None else f"{value:.{decimals}f}"
    return [row["code"]+" "+str(row["id"]),section,fixed("flow_l_s",2),fixed("velocity_m_s",2),
            fixed("hydraulic_diameter_mm",1),fixed("area_m2",4)]


def recipe(rows, *, level, index, pages, model, digest):
    entities = []
    def label(id_,x,y,value,h=2.35,*,source=digest,bold=False):
        item = dict(id=id_,kind="text",layer="M-DUTY",source=source,classification="given",
                    insert=[x,y],text=value,height=h,rotation=0)
        if bold:item["emphasis"]="bold"
        entities.append(item)
    def rule(key,x1,x2,y):
        entities.append(dict(id=key,kind="line",layer="M-GRID",source=digest,classification="given",
                             start=[x1,y],end=[x2,y]))
    label("source",10,263,model+"   |   "+level+"   |   RVT "+digest[:16])
    label("legend",10,255,"D  Rigid duct      F  Flexible duct      T  Air terminal neck",bold=True)
    label("method",10,247,"Dimensions in mm. Velocity uses the model flow and nominal section area. Recorded zero flow is printed as 0.00.")
    split = len(rows) if len(rows)<=ROWS_PER_COLUMN else math.ceil(len(rows)/2)
    for col,subset in enumerate((rows[:split],rows[split:])):
        base=10+col*194
        if not subset:continue
        for j, field in enumerate(("Revit ID","Section (mm)","L/s","m/s","Dh (mm)","A (m2)")):
            label(f"head-{col}-{j}",base+COLUMNS[j],235,field,bold=True)
        rule(f"head-rule-{col}",base,base+185,233.4)
        for offset,row in enumerate(subset):
            y=226-offset*6.4
            for j,value in enumerate(printed(row)):
                label(f"{row['uid']}:{j}",base+COLUMNS[j],y,value,source=row["uid"])
            if (offset+1)%5 == 0:
                rule(f"rule-{col}-{offset}",base,base+185,y-2)
    label("footer",107,12,f"MECHANICAL   |   AIR DISTRIBUTION   |   SHEET {index} OF {pages}",bold=True)
    return dict(schema="bsa.drawing-document/1",source=digest,units="mm",
                layers={"M-DUTY":{"color":7,"lineweight":18},"M-GRID":{"color":8,"lineweight":13}},blocks={},
                entities=entities,sheet=dict(paper="A3",window=[0,0,400,280],scale=1,typeface="sans",
                title=level+"   /   Duct and air terminal schedule",number=f"M-S{index:02}",reference_length=20))


def verify_page(path, rows):
    import ezdxf
    seen={}
    for e in ezdxf.readfile(path).modelspace().query("TEXT"):
        if e.has_xdata("BSA_DRAWING"):
            key=e.get_xdata("BSA_DRAWING")[0].value
            if key in seen:raise ValueError("Duplicate drawing cell " + key)
            seen[key]=e.dxf.text
    for row in rows:
        cells=[seen.get(f"{row['uid']}:{i}") for i in range(6)]
        if cells != printed(row):
            raise ValueError("Saved schedule differs from native member "+row["uid"])
        if row["shape"] == "rectangular":
            values=rectangular_mm(cells[1], unit="mm")
            if values is None or any(abs(v-w)>.051 for v,w in zip(values,row["sizes_mm"])):
                raise ValueError("Editable rectangular label differs from native section")
    return len(rows)


def run(inventory, model, out, *, autocad=None):
    inventory,model,out=(Path(p).resolve() for p in (inventory,model,out))
    if not workspace.allowed(inventory) or not workspace.allowed(model) or not workspace.intake_output(out):
        raise ValueError("Select the project inventory, RVT and a fresh issue directory")
    data=json.loads(inventory.read_text(encoding="utf-8"))
    if data["schema"]!="bsa.revit-storey-mcp/1" or data["model_sha256"]!=file_hash(model) or data["coordinate_units"]!="mm":
        raise ValueError("Inventory does not match the saved RVT or its native unit contract")
    rows=[]
    for category in CODES:
        items=data["groups"][category]
        if len(items)!=data["counts"][category]:
            raise ValueError("Incomplete native category " + category)
        rows.extend(member(row,category) for row in sorted(items,key=lambda r:r["element_id"]))
    if not rows or len({r["uid"] for r in rows})!=len(rows):
        raise ValueError("Unique duct and terminal instances are required")
    out.mkdir(parents=True,exist_ok=False)
    count=math.ceil(len(rows)/(2*ROWS_PER_COLUMN))
    pages=[]
    for i in range(count):
        selected=rows[i*len(rows)//count:(i+1)*len(rows)//count]
        spec=recipe(selected,level=data["level"],index=i+1,pages=count,model=model.stem,digest=data["model_sha256"])
        stem=f"M-S{i+1:02}"
        request=out/(stem+".json")
        request.write_text(json.dumps(spec,ensure_ascii=False,allow_nan=False),encoding="utf-8")
        folder=out/stem
        result=drawing_document.run(request,folder,autocad=autocad)
        path=folder/"reopened/source-export.dxf" if autocad else folder/"Drawing.dxf"
        pages.append(dict(sheet=stem,members=verify_page(path,selected),native_reopen=result["native_reopen_pass"],
                          cells=len(selected)*6,report=str(folder/"drawing-result.json")))
    report=dict(schema="bsa.storey-duty-schedule/1",level=data["level"],model_sha256=data["model_sha256"],
                source_sha256=file_hash(inventory),members=rows,pages=pages)
    (out/"schedule.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    return dict(directory=str(out),members=len(rows),pages=pages)
