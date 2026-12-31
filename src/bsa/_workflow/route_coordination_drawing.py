"""Draw complete supported route/obstacle IFC coverage with source-bound outlines."""
import argparse
import csv
import json
from pathlib import Path

from .engine import ProjectError
from .ifc_drawing import validate_settings
from .ifc_route_source import extract, obstacle_rows
from .route_dxf import draw
from .route_obstacles import contract as contract
from .source_refs import file_hash as digest


def run(ifc,model,routing,heights,settings,out):
    paths=[Path(p).resolve() for p in (ifc,model,routing,heights,settings)];out=Path(out).resolve()
    if any(out==p or out in p.parents for p in paths):raise ProjectError('output must not contain sources')
    before={str(p):digest(p) for p in paths}
    source,routing_data,height_data,config=[json.loads(p.read_text(encoding='utf-8-sig')) for p in paths[1:]]
    config=validate_settings(config)
    obstacles=obstacle_rows(paths[0],routing_data,height_data,config,before[str(paths[2])],before[str(paths[3])])
    pieces=extract(paths[0],source,config,[r['guid'] for r in obstacles])
    out.mkdir(parents=True,exist_ok=False);annotation=draw(pieces,config,out,obstacles)
    for name,rows,fields in [('segments',pieces,['guid','name','ifc_class','length_m','inner_diameter_m','outside_diameter_m','centreline_radius_m','source']),('obstacles',obstacles,['guid','id','source','volume_m3'])]:
        with (out/(name+'.csv')).open('w',newline='',encoding='utf-8') as stream:
            writer=csv.DictWriter(stream,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
    if any(digest(Path(p))!=h for p,h in before.items()):raise ProjectError('coordination drawing source changed')
    result=dict(inputs=before,inputs_unchanged=True,settings=config,pieces=pieces,obstacles=obstacles,annotation_layout=annotation,
                calculated_checks_pass=True,design_accepted=False,
                scope='complete source-checked supported route and obstacle XY projection; linked geometry and obstacle-avoiding leaders',
                pending=['native DWG reopen and PDF scale/visual review','obstacle label glyph extents','product and complete engineering acceptance'])
    (out/'drawing.json').write_text(json.dumps(result,indent=2),encoding='utf-8');return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('ifc',type=Path)
    for key in ('model','routing','heights','settings','out'):parser.add_argument('--'+key,type=Path,required=True)
    a=parser.parse_args();run(a.ifc,a.model,a.routing,a.heights,a.settings,a.out)


if __name__=='__main__':main()
