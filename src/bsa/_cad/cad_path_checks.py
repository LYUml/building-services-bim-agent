"""Check raw DXF layout ownership and measured planar segments without a routing engine."""

import math
from pathlib import Path

from .project_inputs import ProjectError

TOL = 1e-8


def equivalent(a, b):
    """Compare saved CAD values in order, allowing only the established numeric roundoff."""
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(
            equivalent(value, b[key]) for key, value in a.items()
        )
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(
            equivalent(x, y) for x, y in zip(a, b)
        )
    if type(a) in (int, float) and type(b) in (int, float):
        return math.isclose(a, b, rel_tol=1e-12, abs_tol=TOL)
    return a == b


def raw_space_markers(path):
    """Keep entity group 67 before ezdxf repairs it from layout ownership."""
    from io import StringIO
    from ezdxf.lldxf.tagger import ascii_tags_loader, binary_tags_loader
    from ezdxf.lldxf.tags import group_tags
    data=Path(path).read_bytes()
    # Only ASCII handles, section names and numeric flags are inspected. Latin-1
    # preserves all bytes without guessing legacy text encodings.
    tags=binary_tags_loader(data) if data.startswith(b'AutoCAD Binary DXF') else ascii_tags_loader(StringIO(data.decode('latin1').replace('\r\n','\n')))
    result={};section=None
    for group in group_tags(tags):
        kind=group[0].value
        if kind=='SECTION':section=next((t.value for t in group if t.code==2),None)
        elif kind=='ENDSEC':section=None
        elif section in ('ENTITIES','BLOCKS'):
            handles=[str(t.value).upper() for t in group if t.code==5]
            if len(handles)==1:
                result.setdefault(handles[0],[]).append([str(t.value).strip() for t in group if t.code==67])
    return result


def precise(points):
    if any(not math.isfinite(v) or math.ulp(v)>TOL for p in points for v in p):
        raise ProjectError('annotation coordinates cannot support the saved audit precision')


def enters(a,b,box):
    """Clip in parameter space, then measure physical overlap instead of a fixed t cutoff."""
    precise((a,b));low,high=0.,1.
    for i in (0,1):
        lo,hi=box[i]+TOL,box[i+2]-TOL;delta=b[i]-a[i]
        if not delta:
            if not lo<a[i]<hi:return False
        else:
            start,end=sorted(((lo-a[i])/delta,(hi-a[i])/delta))
            low,high=max(low,start),min(high,end)
    return high>low and math.dist(a,b)*(high-low)>TOL


def distance(a, b, c, d):
    """Planar segment distance for crossings, collinear overlaps and clear gaps."""
    precise((a,b,c,d))
    def cross(u,v):return u[0]*v[1]-u[1]*v[0]
    r=[b[i]-a[i] for i in (0,1)];s=[d[i]-c[i] for i in (0,1)]
    den=cross(r,s);delta=[c[i]-a[i] for i in (0,1)]
    if abs(den)>1e-20:
        t,u=cross(delta,s)/den,cross(delta,r)/den
        if 0<=t<=1 and 0<=u<=1:return 0.
    def point(p,x,y):
        v=[y[i]-x[i] for i in (0,1)];length=sum(k*k for k in v)
        t=max(0.,min(1.,sum((p[i]-x[i])*v[i] for i in (0,1))/length)) if length else 0.
        return math.dist(p,[x[i]+t*v[i] for i in (0,1)])
    return min(point(a,c,d),point(b,c,d),point(c,a,b),point(d,a,b))
