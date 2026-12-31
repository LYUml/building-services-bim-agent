"""Read floor records and translate a linked Revit room into source-bound metric surfaces."""
import json
import math
from hashlib import sha256
from pathlib import Path

from . import workspace
from .source_refs import file_hash as digest


def _input(path):
    path = Path(path)
    if not workspace.allowed(path):
        raise ValueError("Expected a selected project input")
    return path.read_bytes()


def read(path):
    return json.loads(_input(path).decode("utf-8"))


def read_bound(path):
    source = _input(path)
    return json.loads(source.decode("utf-8")), sha256(source).hexdigest()


def check_inputs(inputs):
    """Keep each issued result bound to the bytes actually used for planning or drawing."""
    for path, expected in inputs.items():
        if not workspace.allowed(path) or not path.is_file() or digest(path) != expected:
            raise ValueError("Floor input changed during preparation: " + path.name)


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")


def room_request(room, directory):
    from shapely.geometry import Polygon
    from shapely.geometry.polygon import orient

    loops = room["loops_mm"]
    if len(loops) != 1:
        raise ValueError("This branch planner requires one room boundary with no interior holes")
    floor = loops[0][0][2]/1000
    height = room["height_mm"]/1000
    if height <= 0 or any(abs(p[2]/1000-floor) > 0.0001 for p in loops[0]):
        raise ValueError("Expected a planar bounded room with positive native height")
    polygon = orient(Polygon([(p[0]/1000,p[1]/1000) for p in loops[0]]),sign=1)
    if not polygon.is_valid or abs(polygon.area-room["area_m2"]) > 0.02:
        raise ValueError("Native area and measured room boundary differ")
    ring = list(polygon.exterior.coords)[:-1]
    bottom = [(x,y,floor) for x,y in ring]
    top = [(x,y,floor+height) for x,y in ring]
    faces = [(bottom[::-1],(0,0,-1)),(top,(0,0,1))]
    for i, a in enumerate(bottom):
        j = (i+1)%len(bottom)
        b = bottom[j]
        dx, dy = b[0]-a[0], b[1]-a[1]
        length = math.hypot(dx,dy)
        faces.append(([a,b,top[j],top[i]],(dy/length,-dx/length,0)))
    lines = []
    for index,(points,normal) in enumerate(faces):
        lines.extend(["f,0,"+str(index),"fn,"+",".join(map(str,normal))])
        lines.extend("fv,"+",".join(map(str,p)) for p in points)
        lines.append(";")
    directory.mkdir()
    geo = directory/"surfaces.geo"
    geo.write_bytes(("\n".join(lines)+"\n").encode())
    expected = directory/"expected.json"
    write(expected, dict(source_sha256=digest(geo), classification="Reopened linked room boundary and native height",
          length_unit="m", length_tolerance_m=0.001, area_tolerance_m2=0.02, expected=[
          dict(id=room["uid"], boundary_vertices=ring, height_m=height, floor_elevation_m=floor)]))
    request = directory/"request.json"
    write(request, dict(schema="bsa.module-request/1", project_id="native-floor",scenario_id=room["number"],
          capability="spatial.surface-room-recognition",coordinate_frame=dict(id="revit-host",kind="source-world-si",
          length_unit="m", georeferenced=False),sources={k:dict(path=p.name,sha256=digest(p))
          for k,p in (("geometry",geo),("expectations",expected))}))
    return request
