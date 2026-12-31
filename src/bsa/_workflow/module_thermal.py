"""Inherit verified neutral box geometry into the existing annual thermal input."""
import json
from pathlib import Path

from . import module_source
from .module_contract import read_json
from .source_refs import file_hash as digest
from .spatial_results import verify_result
from .spatial_thermal_input import prepare


def _pins(result_path, template_path, binding_path, result):
    methods = ('spatial_thermal_input.py', 'thermal_binding.py', 'thermal_geometry.py', 'annual_energy.py')
    paths = [result_path, template_path, binding_path, Path(__file__), *(module_source(name) for name in methods)]
    return {str(p): digest(p) for p in paths} | result['inputs']


def run(result_path,template_path,binding_path,out):
    result_path,template_path,binding_path,out=[Path(p).resolve() for p in (result_path,template_path,binding_path,out)]
    result=verify_result(result_path)
    pins = _pins(result_path, template_path, binding_path, result)
    if out.exists() or any(out==Path(p) or out in Path(p).parents for p in pins):raise ValueError('New thermal output separate from sources required')
    project=prepare(result,read_json(template_path),read_json(binding_path))
    if any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Thermal inheritance source changed')
    out.mkdir(parents=True)
    (out/'bound-project.json').write_text(json.dumps(project,indent=2),encoding='utf-8')
    report=dict(inputs=pins,producer_result=str(result_path),template=str(template_path),binding=str(binding_path),producer_result_sha256=digest(result_path),coordinate_frame=result['payload']['coordinate_frame'],
        mapping=read_json(binding_path)['spaces'],space_count=len(project['building']['spaces']),geometry_inherited=True,
        preparation_pass=True,simulation_executed=False,design_accepted=False,
        scope='Annual input preparation only;actual thermal boundaries,construction,weather,systems and simulation acceptance remain separate')
    verify_result(result_path)
    if any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Thermal inheritance source changed during write')
    report['artifacts']={'bound-project.json':digest(out/'bound-project.json')}
    (out/'inheritance.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


def verify(folder):
    folder=Path(folder);report=read_json(folder/'inheritance.json')
    for name,sha in report['inputs'].items():
        if digest(Path(name))!=sha:raise ValueError('Inherited thermal source changed')
    if report['artifacts']!={'bound-project.json':digest(folder/'bound-project.json')}:raise ValueError('Inherited thermal project changed')
    source = verify_result(report['producer_result'])
    if report['inputs'] != _pins(report['producer_result'], report['template'], report['binding'], source):
        raise ValueError('Inherited thermal source or method inventory differs')
    expected = prepare(source, read_json(report['template']), read_json(report['binding']))
    if read_json(folder/'bound-project.json')!=expected:raise ValueError('Inherited thermal project correspondence differs')
    return report
