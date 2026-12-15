"""Design checks and bounded corrections for a rigid supply branch."""
import math

from shapely.geometry import LineString, Point

from .air_floor_duties import index

from .air_design_paths import finding, finite
from .air_design_placement import polygon
from .air_design_review import status


def positive(value):
    return finite(value) and value > 0


def validate(order):
    if (order.get("schema") != "bsa.air-floor-order/1" or not order.get("level")
            or order.get("design_scope") != "main_and_primary"):
        raise ValueError("Expected a source-bound mechanical floor order")
    for field in ("position_tolerance_mm", "flow_tolerance_l_s"):
        if not positive(order[field]):
            raise ValueError("Positive finite project tolerance required")
    for point in (order["terminal"]["initial_xyz_mm"], order["change"]["target_xyz_mm"]):
        if len(point) != 3 or not all(map(finite,point)):
            raise ValueError("Three finite host coordinates in millimetres required")
    if not all(positive(q) for q in (order["terminal"]["initial_l_s"],order["change"]["target_l_s"])):
        raise ValueError("Positive design airflow in L/s required")


def branch(inventory, order):
    """Trace both ends of every physical connection up to the specified fixed port."""
    by_id = index(inventory)
    by_uid = {e["uid"]:e for e in by_id.values()}
    terminal = by_uid[order["terminal"]["uid"]]
    if (terminal["category"] != "OST_DuctTerminal" or terminal["mark"] != order["terminal"]["mark"]
            or len(terminal["ports"]) != 1 or terminal["ports"][0]["system_type"] != "SupplyAir"):
        raise ValueError("Expected the specified single-port native supply terminal")
    current, port = terminal, terminal["ports"][0]
    route = [terminal]
    while True:
        if len(port["peers"]) != 1:
            raise ValueError("Missing or ambiguous physical connection at "+str([current["id"],port["id"]]))
        peer_id, peer_port = port["peers"][0]
        other = by_id.get(peer_id)
        if not other or other in route:
            raise ValueError("Unsupported branch member at "+str([peer_id,peer_port]))
        category = other["category"]
        ends = {p["id"]:p for p in other["ports"]}
        p = ends.get(peer_port)
        if (p is None or p["peers"] != [[current["id"],port["id"]]] or p["system_type"] != "SupplyAir"
                or p["shape"] != port["shape"] or p["size_mm"] != port["size_mm"]
                or math.dist(p["xyz_mm"],port["xyz_mm"]) > .5):
            raise ValueError("Physical peer, size or location mismatch at "+str([peer_id,peer_port]))
        route.append(other)
        if category == "OST_DuctAccessory":
            if other["uid"] != order["handoff"]["uid"] or peer_port != order["handoff"]["port"]:
                raise ValueError("The route ended at a different supply handoff")
            break
        if len(ends) != 2 or not (category=="OST_DuctCurves" or (
                category=="OST_DuctFitting" and other.get("part_type") in {"Elbow","Union","Transition"})):
            raise ValueError("Expected a single rigid supply run up to the fixed handoff at "+str(peer_id))
        current, port = other, next(v for k,v in ends.items() if k != peer_port)
    if not any(e["category"] == "OST_DuctCurves" for e in route):
        raise ValueError("No rigid duct between the terminal and handoff")
    return route


def leg(route, delta, tolerance):
    """Choose the closest rigid leg able to absorb the move without shifting a tee."""
    eps = min(0.5, tolerance)
    stationary = math.dist(delta, (0, 0, 0)) <= eps
    for i in range(1, len(route) - 1):
        duct = route[i]
        if duct["category"] != "OST_DuctCurves":
            continue
        ends = duct["path_mm"]
        if len(ends) != 2 or not all(len(p)==3 and all(map(finite,p)) for p in ends):
            raise ValueError("Expected a straight native duct at " + str(duct["id"]))
        a, b = sorted(duct["ports"], key=lambda p: p["peers"][0][0] != route[i-1]["id"])
        moving, fixed = a["xyz_mm"], b["xyz_mm"]
        if ([p["peers"][0][0] for p in (a,b)] != [route[i-1]["id"],route[i+1]["id"]]
                or not any(max(math.dist(moving,x), math.dist(fixed,y)) <= eps
                           for x,y in (ends, ends[::-1]))):
            raise ValueError("Native ports do not bound the straight leg at " + str(duct["id"]))
        length = math.dist(moving,fixed)
        if length <= eps:
            raise ValueError("Degenerate straight duct at " + str(duct["id"]))
        if abs(moving[2]-fixed[2]) > eps:
            continue
        axis = [(x-y)/length for x,y in zip(moving,fixed)]
        along = math.fsum(a*b for a,b in zip(delta,axis))
        if length+along > eps and math.dist(delta,[along*a for a in axis])<=eps:
            return i
    if stationary:
        return None
    raise ValueError("No straight leg can absorb the move without a kink or reversal")


def reconcile(order, inventory, revised):
    validate(order)
    route = branch(inventory,order)
    term = route[0]
    point = order["change"]["target_xyz_mm"] if revised else order["terminal"]["initial_xyz_mm"]
    duty = order["change"]["target_l_s"] if revised else order["terminal"]["initial_l_s"]
    measured = term["path_mm"][0]
    delta = [a-b for a,b in zip(point,measured)]
    room = next((r for r in inventory["rooms"] if r["uid"] == order["terminal"]["room_uid"]),None)
    boundary = polygon(room) if room else None
    if boundary is None or not boundary.covers(Point(point[:2])):
        raise ValueError("Requested setting-out point falls outside the specified native room")
    p = order["position_tolerance_mm"]
    if abs(point[2]-room["loops_mm"][0][0][2]) > p or abs(delta[2]) > p:
        raise ValueError("This correction requires a floor-mounted outlet at the surveyed room datum")
    room_status = "pass" if boundary.covers(Point(measured[:2])) else "fail"
    rows = [finding("room_placement",room_status,[term["id"]],room_uid=room["uid"],insertion_mm=measured),
            finding("terminal_position","pass" if math.dist(measured,point)<=p else "fail",[term["id"]],
                    target_mm=point,observed_mm=measured),
            finding("physical_supply_path","pass",[e["id"] for e in route],handoff=order["handoff"])]
    for e in route:
        if e is not term and e["category"]!="OST_DuctCurves":continue
        q = e["flow_l_s"]
        verdict = "pending" if not finite(q) else "pass" if abs(q-duty)<=order["flow_tolerance_l_s"] else "fail"
        rows.append(finding("terminal_duty" if e==term else "branch_duty",verdict,[e["id"]],design_l_s=duty,observed_l_s=q))
    tx = None
    if status(rows) != "pass":
        if math.dist(point,measured)<=p:
            delta=[0.0,0.0,0.0]
        else:
            delta[2]=0.0
            if not boundary.covers(LineString([measured[:2],point[:2]])):
                raise ValueError("Translation crosses the native room boundary")
        end=leg(route,delta,p)
        shifted=route[:end] if any(delta) else [term]
        tx = dict(members=[dict(id=e["id"],uid=e["uid"]) for e in shifted],
                  target_l_s=duty,delta_mm=delta)
    return dict(status=status(rows),findings=rows,route=[e["id"] for e in route],correction=tx)


def verify_change(before, after, route, tolerance):
    old = {e["uid"]:e for e in before["elements"]}
    new = {e["uid"]:e for e in after["elements"]}
    if old.keys()!=new.keys() or before["rooms"]!=after["rooms"] or before["spaces"]!=after["spaces"]:
        raise ValueError("The floor membership or spatial boundaries changed")
    terminal = next(e for e in old.values() if e["id"]==route[0])
    initial = terminal["path_mm"][0]
    final = new[terminal["uid"]]["path_mm"][0]
    delta = [b-a for a,b in zip(initial,final)]
    owners=index(before)
    i=leg([owners[k] for k in route],delta,tolerance)
    translating=math.dist(initial,final)>min(tolerance,0.5)
    mobile=set(route[:i]) if translating else set()
    approach=route[i] if i is not None else None
    edges = set()
    for uid,a in old.items():
        b = new[uid]
        if any(a[k]!=b[k] for k in ("id","type_id","mark","category","section_mm","source_level")):
            raise ValueError("Member identity, level or section changed: "+uid)
        ends = lambda e:{p["id"]:(p["peers"],p["shape"],p["size_mm"]) for p in e["ports"]}
        if ends(a)!=ends(b):
            raise ValueError("An original physical connection or port section changed: "+uid)
        for p in a["ports"]:
            edges.update(tuple(sorted(((a["id"],p["id"]),tuple(peer)))) for peer in p["peers"])
            moved = a["id"] in mobile or (a["id"]==approach and any(peer[0] in mobile for peer in p["peers"]))
            predicted = [v+d for v,d in zip(p["xyz_mm"],delta)] if moved else p["xyz_mm"]
            current = next(q for q in b["ports"] if q["id"]==p["id"])["xyz_mm"]
            if math.dist(current,predicted)>tolerance:
                raise ValueError("A port departed from the coordinated branch translation: "+str([a["id"],p["id"]]))
        if a["id"] not in mobile and not (translating and a["id"]==approach):
            if a["path_mm"]!=b["path_mm"] or a["bounds_mm"]!=b["bounds_mm"]:
                raise ValueError("Geometry outside the revised branch changed: "+uid)
            if a["category"]=="OST_DuctTerminal" and uid!=terminal["uid"] and a["flow_l_s"]!=b["flow_l_s"]:
                raise ValueError("Another terminal duty changed: "+uid)
    def length(frame):
        if approach is None:return None
        e = next(e for e in frame["elements"] if e["id"]==approach)
        return math.dist(*(p["xyz_mm"] for p in e["ports"]))
    return dict(physical_edges=len(edges),preserved_native_ids=len(old),terminal_displacement_mm=delta,
                approach_before_mm=length(before),approach_after_mm=length(after))
