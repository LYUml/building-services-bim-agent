"""Rebuild a rectangular air network from the original declarations and saved IFC."""
from pathlib import Path

from . import air_budget_evidence
from .module_contract import read_json
from .project_inputs import same_json
from .source_refs import file_hash as digest
from .workspace import ROOT

EVIDENCE_METHODS = (*air_budget_evidence.METHODS,
                    'providers/rectangular_ifc_air.py', 'providers/rectangular_air.py',
                    'rectangular_binding.py', 'network_binding.py', 'bim.py', 'rectangular_geometry.py',
                    'rectangular_elbow.py', 'circular_geometry.py', 'circular_elbow.py')
SCRIPT = ROOT / 'scripts/rectangular_saved_budget.py'
CAPABILITY='analysis.air.rectangular-ifc-tree'
PAYLOAD='bsa.bound-air-budget/1'
DESCRIPTION=dict(id='fluids.rectangular-ifc-budget',version='1',license='MIT AND LGPL-3.0-or-later')
ACCEPTANCE_SCOPE='Saved IFC/source rectangular route agreement and prescribed air budget only;K,method applicability,junction physics,products,fan selection and full engineering acceptance remain separate'


def validate_request(request):
    if request['capability']!=CAPABILITY or set(request['sources'])!={'project','model','binding','ifc'}:raise ValueError('Saved rectangular budget requires exact project/model/binding/ifc sources')


def verify_evidence(result, result_path):
    if result['execution']['status'] != 'completed':
        return
    from .network_binding import _prepare
    from .rectangular_binding import inspect_saved

    try:
        if result['inputs'].get(str(SCRIPT)) != digest(SCRIPT):
            raise ValueError('Saved IFC budget method changed')
        folder = Path(result_path).parent
        bound = folder / 'bound'
        request, paths = air_budget_evidence.original_sources(result)
        model, mapping = read_json(paths['model']), read_json(paths['binding'])
        derived, segments = _prepare(read_json(paths['project']), model, mapping, rectangular=True)
        generated = bound / 'network-input.json'
        if not same_json(read_json(generated), derived):
            raise ValueError('Derived geometry changed')
        saved = bound / 'verified-model.ifc'
        if digest(saved) != request['sources']['ifc']['sha256']:
            raise ValueError('Bound source/model correspondence differs')
        inspect_saved(saved, model, generated, mapping)
        report = air_budget_evidence.verify_budget(result, folder, request, derived, digest(generated), bound=True)
        expected = dict(inputs={str(path): request['sources'][name]['sha256'] for name, path in paths.items()},
                        segments=segments, saved_ifc_geometry_match=True, complete_source_duct_coverage=True,
                        calculated_checks_pass=report['calculated_checks_pass'], design_accepted=False)
        if not same_json(read_json(bound / 'network-binding.json'), expected):
            raise ValueError('Derived input/result binding differs')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError('Invalid saved-IFC budget evidence: ' + str(exc)) from exc
