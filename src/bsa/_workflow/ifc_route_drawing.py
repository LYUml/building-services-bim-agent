"""Source-checked planar circular routes, including finite elbows, to editable DXF."""
import argparse
import csv
import json
from pathlib import Path

from .engine import ProjectError
from .ifc_drawing import open_drawing_model as open_drawing_model, validate_settings
from .ifc_route_source import extract
from .route_dxf import draw
from .source_refs import file_hash as digest


def run(ifc, source_model, settings_path, out):
    paths = [Path(p).resolve() for p in (ifc,source_model,settings_path)];out = Path(out).resolve()
    if any(out == p or out in p.parents for p in paths):
        raise ProjectError('route output must not contain sources')
    before = {str(p):digest(p) for p in paths}
    data = json.loads(paths[1].read_text(encoding='utf-8-sig'))
    settings = validate_settings(json.loads(paths[2].read_text(encoding='utf-8-sig')))
    rows = extract(paths[0], data, settings)
    out.mkdir(parents=True,exist_ok=False);annotation=draw(rows,settings,out)
    with (out/'segments.csv').open('w',newline='',encoding='utf-8') as f:
        fields = ['guid','name','ifc_class','inner_diameter_m','outside_diameter_m','length_m','centreline_radius_m','analytic_wall_volume_m3','source']
        writer = csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
    if any(digest(Path(p)) != h for p,h in before.items()):
        raise ProjectError('route drawing source changed')
    result = dict(inputs=before,inputs_unchanged=True,settings=settings,pieces=rows,piece_count=len(rows),annotation_layout=annotation,
                  calculated_checks_pass=True,design_accepted=False,
                  scope='source-checked coplanar circular route axes, true arcs and OD outlines; no manufacturer detail',
                  pending=['native DWG reopen and actual PDF visual review','product/joint/insulation/support detail','complete installation and engineering acceptance'])
    result['artifacts'] = {p.name:digest(p) for p in out.iterdir() if p.is_file()}
    (out/'drawing.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__);p.add_argument('ifc',type=Path)
    p.add_argument('--model',type=Path,required=True);p.add_argument('--settings',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a = p.parse_args();r = run(a.ifc,a.model,a.settings,a.out)
    print(json.dumps({'piece_count':r['piece_count'],'calculated_checks_pass':True,'design_accepted':False}))


if __name__ == '__main__':main()
