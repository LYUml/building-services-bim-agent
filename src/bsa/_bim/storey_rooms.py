"""Reconstruct linked room envelopes, including shafts, from native storey boundaries."""
import math
from collections import Counter, defaultdict
from pathlib import Path

from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

from . import room_recognition
from ._cad.room_label import polylabel
from .source_refs import file_hash


def envelope(room):
    loops = room["loops_mm"]
    floor = loops[0][0][2]/1000
    height = room["height_mm"]/1000
    if height <= 0 or any(abs(p[2]/1000-floor) > .0001 for loop in loops for p in loop):
        raise ValueError("Native room boundaries must be horizontal and have a measured positive height")
    rings = [[(p[0]/1000,p[1]/1000) for p in loop] for loop in loops]
    rings.sort(key=lambda ring:Polygon(ring).area, reverse=True)
    shape = orient(Polygon(rings[0],rings[1:]),sign=1)
    if not shape.is_valid or abs(shape.area-room["area_m2"]) > .02:
        raise ValueError("Invalid source ring, disconnected region or a native area discrepancy in "+room["number"])
    # Revit can split one straight wall at several inserts. Coalesce collinear
    # segments to one micron for MOOSAS face adjacency. Keep the unsimplified
    # polygon as the independent boundary used to grade the recognized room.
    shell = shape.simplify(.000001,preserve_topology=True)
    rings = [list(r.coords)[:-1] for r in (shell.exterior,*shell.interiors)]
    faces = []
    for offset, nz in ((0,-1),(height,1)):
        elevation = floor+offset
        sides = [[(x,y,elevation) for x,y in (reversed(ring) if nz<0 else ring)] for ring in rings]
        faces.append(((0,0,nz),sides))
    for ring in rings:
        for a,b in zip(ring,ring[1:]+ring[:1]):
            dx,dy = b[0]-a[0],b[1]-a[1]
            length = math.hypot(dx,dy)
            if length <= 0:
                raise ValueError("Zero-length room wall in "+room["number"])
            faces.append(((dy/length,-dx/length,0),[[(*a,floor),(*b,floor),(*b,floor+height),(*a,floor+height)]]))
    lines = []
    for i,(normal,sides) in enumerate(faces):
        lines.extend(["f,0,"+str(i),"fn,"+",".join(map(str,normal))])
        for idx,side in enumerate(sides):
            prefix = "fv," if idx==0 else "fh,"+str(idx-1)+","
            lines.extend(prefix+",".join(map(str,p)) for p in side)
        lines.append(";")
    return shape, ("\n".join(lines)+"\n").encode(), floor, height


def recognise(rooms, out, *, portable=False):
    out = Path(out)
    out.mkdir(parents=True,exist_ok=False)
    results = []
    for room in rooms:
        shape,data,floor,height = envelope(room)
        directory = out/str(int(room["id"]))
        directory.mkdir()
        surface = directory/"surfaces.geo"
        surface.write_bytes(data)
        # MOOSAS finds occupied enclosures. Small shafts are voids in that enclosure.
        # Preserve their measured walls and cap edges independently in the GEO exchange.
        gross_surface = surface
        holes = []
        if shape.interiors:
            holes = closed_voids(data)
            exterior = [(1000*x,1000*y,1000*floor) for x,y in list(shape.exterior.coords)[:-1]]
            gross = dict(room,loops_mm=[exterior],area_m2=Polygon(shape.exterior).area)
            gross_surface = directory/"outer-shell.geo"
            gross_surface.write_bytes(envelope(gross)[1])
        report = room_recognition.run(gross_surface,directory/"recognition",interior_rings=True,
                                      single_enclosure=True,portable=portable)
        if report["execution"] != "completed" or not report["saved_reload_matches"] or len(report["spaces"]) != 1:
            raise ValueError("MOOSAS could not reconstruct room "+room["number"]+" from "+str(surface))
        space = report["spaces"][0]
        actual = Polygon(space["boundary_vertices"],holes)
        if (space["is_open"] or len(actual.interiors)!=len(shape.interiors) or not actual.is_valid
                or shape.symmetric_difference(actual).area>.02 or shape.boundary.hausdorff_distance(actual.boundary)>.001
                or abs(space["height_m"]-height)>.001 or abs(space["floor_elevation_m"]-floor)>.001):
            raise ValueError("Recognized envelope differs from native boundary for "+room["number"])
        anchor = polylabel(actual,tolerance=.02)
        results.append(dict(id=room["id"],uid=room["uid"],number=room["number"],name=room["name"],
                            source_area_m2=room["area_m2"],recognized_area_m2=actual.area,
                            interior_rings=len(actual.interiors),label_xy_mm=[1000*anchor.x,1000*anchor.y],
                            surface_sha256=file_hash(surface),moosas_input_sha256=file_hash(gross_surface),
                            recognition="MOOSAS closed outer space with measured closed void walls" if holes else "MOOSAS closed space"))
    return results


def closed_voids(data):
    edges = Counter()
    floor_holes = []
    for face in data.decode().strip().split(";"):
        rings = defaultdict(list)
        normal = None
        for line in face.strip().splitlines():
            fields = line.split(",")
            if fields[0]=="fn":normal=tuple(map(float,fields[1:]))
            if fields[0]=="fv":rings[-1].append(tuple(map(float,fields[1:])))
            if fields[0]=="fh":rings[int(fields[1])].append(tuple(map(float,fields[2:])))
        for index,vertices in rings.items():
            edges.update(zip(vertices,vertices[1:]+vertices[:1]))
            if index>=0 and normal==(0,0,-1):
                floor_holes.append([(p[0],p[1]) for p in vertices])
    if not floor_holes or any(n!=1 or edges[(b,a)]!=1 for (a,b),n in edges.items()):
        raise ValueError("A wall, roof or floor edge fails to close around a measured room void")
    return floor_holes
