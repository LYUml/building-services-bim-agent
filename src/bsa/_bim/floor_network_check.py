"""Independently reconcile the issued Revit floor with its original native inventory."""
from collections import Counter
from math import dist
from pathlib import Path

from .air_checks import duty_findings
from .source_refs import file_hash as digest
from .floor_branches import read


def require(value, message):
    if not value:
        raise ValueError(message)


def connected(nodes, first, barrier):
    seen=set()
    todo=[first]
    while todo:
        key=todo.pop()
        if key!=barrier and key not in seen:
            seen.add(key)
            todo.extend(nodes[key]-seen)
    return seen


def compare(before, after, work):
    from shapely.geometry import Point, Polygon, box
    require(before["link_sha256"] == after["link_sha256"], "Architectural link changed")
    require(after["action"]=="inspect" and after.get("model_modified") is False,
            "Read the saved, unmodified working model through the native inspect operation")
    old = {e["id"]:e for e in before["elements"]}
    all_rows = {e["id"]:e for e in after["elements"]}
    for key, original in old.items():
        fresh = all_rows.get(key)
        require(fresh and fresh["uid"]==original["uid"], "Original element disappeared")
        for name in ("type_id","category","mark","xyz_mm","path_mm","host_face","flow_l_s"):
            require(original.get(name)==fresh.get(name), f"Original element {key} changed its {name}")
        old_ports = {p["id"]:p for p in original["ports"]}
        new_ports = {p["id"]:p for p in fresh["ports"]}
        require(old_ports.keys()==new_ports.keys() and all(
                all(new_ports[k].get(field)==value for field,value in p.items()) for k,p in old_ports.items()),
                f"Original physical connections or port measurements changed on {key}")
    for name in ("rooms","ceilings"):
        require(before["architecture"][name]==after["architecture"][name],f"Original architectural {name} changed")
    new = {k:e for k,e in all_rows.items() if k not in old}
    require(new, "No native MEP additions")
    nodes = {k:set() for k in new}
    for key,e in new.items():
        require(e["ports"],f"No physical HVAC ports on {key}")
        for p in e["ports"]:
            for target,port_id in p["peers"]:
                require(target in new,f"Unexpected external neighbour on {key}")
                other = next((v for v in new[target]["ports"] if v["id"]==port_id),None)
                require(other and [key,p["id"]] in other["peers"],f"One-way physical link on {key}")
                separation = dist(p["xyz_mm"],other["xyz_mm"])
                is_tap = (e["category"]=="OST_DuctCurves" and p["id"]>1 or
                          new[target]["category"]=="OST_DuctCurves" and port_id>1)
                if is_tap:
                    trunk_port=p if e["category"]=="OST_DuctCurves" else other
                    residual=min(abs(separation-v/2) for v in trunk_port["size_mm"])
                    require(separation<=0.5 or residual<=0.5,"Takeoff is displaced from the trunk face")
                else:
                    require(separation<=0.5,"Connected end frames are displaced")
                    require(p["shape"]==other["shape"] and len(p["size_mm"])==len(other["size_mm"])
                            and all(abs(a-b)<=0.5 for a,b in zip(sorted(p["size_mm"]),sorted(other["size_mm"]))),
                            "Connected duct ends have unequal sizes")
                nodes[key].add(target)
    issued=[]
    assigned=set()
    for number,duties in work["room_duties_l_s"].items():
        room=next(r for r in after["architecture"]["rooms"] if r["number"]==number)
        poly=Polygon([p[:2] for p in room["loops_mm"][0]],[[p[:2] for p in ring] for ring in room["loops_mm"][1:]])
        require(abs(poly.area/1e6-room["area_m2"])<=0.02,"Room area disagrees with the native polygon")
        devices=[e for e in new.values() if e.get("xyz_mm") and poly.contains(Point(e["xyz_mm"][:2]))]
        vavs=[e for e in devices if e["category"]=="OST_MechanicalEquipment" and "vav" in e.get("family","").lower()]
        terms=[e for e in devices if e["category"]=="OST_DuctTerminal"]
        require(len(vavs)==1 and len(terms)==len(duties),f"Wrong device count in room {number}")
        vav=vavs[0]
        require(all(e.get("mark") for e in [vav,*terms]),"Missing editable equipment or terminal mark")
        for e in [vav,*terms]:
            lo,hi=e["bounds_mm"]
            require(poly.buffer(0.5).covers(box(*lo[:2],*hi[:2])),f"Device footprint extends beyond room {number}")
        q=[e["flow_l_s"] for e in terms]
        outlets=[p for p in vav["ports"] if p["direction"]=="Out"]
        require(len(outlets)==1 and len(outlets[0]["peers"])==1,"Expected one connected VAV discharge")
        measured = {e["mark"]:e["flow_l_s"] for e in terms}
        marks = work.get("terminal_marks",{}).get(number)
        issued_marks = [f"SA-{number}-{i+1}" for i in range(len(duties))]
        if marks is None and set(issued_marks)==set(measured):
            marks = issued_marks
        if marks is None:
            # Historical briefs with anonymous duties only support a distribution check.
            marks = sorted(measured,key=measured.get)
            expected = dict(zip(marks,sorted(duties)))
        else:
            require(len(marks)==len(duties) and set(marks)==set(measured),"Incorrect terminal marks for room "+number)
            expected = dict(zip(marks,duties))
        for check in duty_findings(expected,measured,outlets[0]["flow_l_s"],0.5):
            require(check["status"]=="pass", f"Room {number} {check['check']} differs for {check['components']}")
        for param in vav.get("flow_parameters",[]):
            if param["name"]=="SupplyAirFlow":
                require(abs(param["value"]*28.316846592-sum(q))<=0.5,"Native supply airflow differs from discharge")
        discharge=connected(nodes,outlets[0]["peers"][0][0],vav["id"])
        require({k for k in discharge if new[k]["category"]=="OST_DuctTerminal"}=={e["id"] for e in terms},
                "Wrong terminal identities on the VAV discharge")
        interfaces=[p for p in vav["ports"] if p["id"]!=outlets[0]["id"]]
        require(sorted(p["shape"] for p in interfaces)==["Rectangular","Round"],"Unexpected VAV air interfaces")
        primary=next(p for p in interfaces if p["shape"]=="Round")
        secondary=next(p for p in interfaces if p["shape"]=="Rectangular")
        require(not secondary["peers"] and secondary["direction"]=="In","Expected the secondary plenum opening")
        require(primary["direction"] in ("In","Bidirectional") and len(primary["peers"])<=1,"Unexpected primary supply interface")
        inlet=set()
        handoff=dict(element=vav["id"],port=primary["id"],xyz_mm=primary["xyz_mm"])
        if primary["peers"]:
            inlet=connected(nodes,primary["peers"][0][0],vav["id"])
            require(inlet.isdisjoint(discharge) and all(new[k]["category"] in ("OST_DuctCurves","OST_DuctFitting") for k in inlet),
                    "Primary tie-in crosses a discharge branch or contains unrelated equipment")
            ends=[(k,p) for k in inlet for p in new[k]["ports"] if not p["peers"]]
            require(len(ends)==1,"Primary supply stub requires one open upstream handoff")
            key,port=ends[0]
            handoff=dict(element=key,port=port["id"],xyz_mm=port["xyz_mm"])
        reached=discharge | inlet | {vav["id"]}
        require(reached.isdisjoint(assigned),"The two branches are cross-connected")
        caps=[]
        for key in reached:
            e=new[key]
            if "endcap" in e.get("family","").lower():
                caps.append(e["mark"])
            if key in discharge:
                require(all(p["peers"] for p in e["ports"]),f"Open downstream connector on {key}")
            if e.get("path_mm"):
                require(all(poly.buffer(0.5).covers(Point(p[:2])) for p in e["path_mm"]),"Duct exits its assigned room")
            if e["category"] in ("OST_FlexDuctCurves","OST_DuctCurves"):
                require(all(all(n>0 for n in p["size_mm"]) for p in e["ports"]),"Missing native duct dimensions")
        for e in terms:
            linked=e.get("host_face")
            require(linked and linked[0]==after["architecture"]["link_id"],"Diffuser lacks its actual linked ceiling host")
            ceiling=next((c for c in after["architecture"]["ceilings"] if c["id"]==linked[1] and
                         Polygon([p[:2] for p in c["loops_mm"][0]],
                                 [[p[:2] for p in ring] for ring in c["loops_mm"][1:]]).covers(Point(e["xyz_mm"][:2]))),None)
            require(ceiling and abs(ceiling["loops_mm"][0][0][2]-e["xyz_mm"][2])<=0.5,"Incorrect ceiling support or height")
        assigned.update(reached)
        issued.append(dict(room=number,area_m2=room["area_m2"],vav=vav["id"],discharge_l_s=outlets[0]["flow_l_s"],
                           terminals=[e["id"] for e in sorted(terms,key=lambda r:r["mark"])],
                           element_ids=sorted(reached),end_caps=caps,interfaces=interfaces,primary_handoff=handoff))
    require(assigned==set(new),"Unassigned new MEP elements")
    tags=[e["mark"] for e in new.values() if e["mark"]]
    require(max(Counter(tags).values())==1,"Duplicate new element mark")
    return dict(original_elements_preserved=len(old),new_elements=len(new),physical_links=sum(map(len,nodes.values()))//2,
                branches=issued,model_sha256=after["model_sha256"],link_sha256=after["link_sha256"])


def check(inventory, reopened, brief, model):
    saved=read(reopened)
    model=Path(model).resolve()
    if saved.get("schema")=="bsa.air-design-observation/1":
        from .air_design_review import read_case
        folder=Path(reopened).resolve().parent
        observation,receipt=read_case(folder)
        require(saved==observation,"Expected the native design observation in its case directory")
        saved_path=folder/receipt["model"]
    else:
        saved_path=Path(saved["document"])
    require(saved_path.resolve()==model and digest(model)==saved["model_sha256"],
            "Readback does not match the selected saved RVT")
    return compare(read(inventory),saved,read(brief))
