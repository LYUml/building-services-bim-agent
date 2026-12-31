"""Audit actual saved leader/label geometry without invoking the annotation planner."""
import argparse
import json
from pathlib import Path

from .cad_path_checks import (
    TOL as TOL,
    distance as distance,
    enters as enters,
    precise as precise,
    raw_space_markers as raw_space_markers,
)
from .engine import ProjectError
from .ifc_drawing import validate_settings
from .ifc_route_source import extract
from .route_annotation_audit import audit_saved, label_text as label_text
from .route_annotations import expand as expand, geometry as geometry
from .source_refs import file_hash as digest


def run(ifc,model,settings,dxf,layout,out):
    paths=[Path(p).resolve() for p in (ifc,model,settings,dxf,layout)];out=Path(out).resolve()
    if any(out==p or out in p.parents for p in paths):raise ProjectError('annotation audit output must not contain sources')
    before={str(p):digest(p) for p in paths}
    config=validate_settings(json.loads(paths[2].read_text(encoding='utf-8-sig')))
    rows=extract(paths[0],json.loads(paths[1].read_text(encoding='utf-8-sig')),config)
    result=audit_saved(paths[3],rows,[{'X':0,'Y':1,'Z':2}[a] for a in config['projection_axes']],config['annotation_height_m'],json.loads(paths[4].read_text(encoding='utf-8-sig')))
    if any(digest(Path(p))!=h for p,h in before.items()):raise ProjectError('annotation audit source changed')
    result.update(inputs=before,inputs_unchanged=True)
    out.mkdir(parents=True,exist_ok=False);(out/'annotation-audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('ifc',type=Path)
    for name in ('model','settings','dxf','layout','out'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();result=run(a.ifc,a.model,a.settings,a.dxf,a.layout,a.out)
    print(json.dumps({'calculated_checks_pass':result['calculated_checks_pass'],'design_accepted':False}))


if __name__=='__main__':main()
