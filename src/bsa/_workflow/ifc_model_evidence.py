"""Independent IFC4 authoring evidence, shared by module and drawing consumers."""
from pathlib import Path

from . import module_source
from .module_contract import read_json
from .project_inputs import same_json
from .source_refs import file_hash as digest
from .workspace import ROOT

CAPABILITY = 'authoring.ifc.bim'
PAYLOAD = 'bsa.model-artifact/1'
DESCRIPTION = dict(id='ifcopenshell.bim-authoring', version='0.8.5', license='LGPL-3.0-or-later')
ACCEPTANCE_SCOPE = 'Scoped native IFC authoring/reopening checks only;visual,product,coordination,analysis,regulatory and full design acceptance remain separate'
EVIDENCE_METHODS = ('providers/ifc_authoring.py',)


def validate_request(request):
    if request['capability'] != CAPABILITY or set(request['sources']) != {'project'}:
        raise ValueError('BIM authoring requires exact project source and supported capability')


def authoring_methods():
    names = ('bim.py', 'source_refs.py', 'engine.py', 'circular_geometry.py', 'circular_elbow.py',
             'rectangular_geometry.py', 'rectangular_elbow.py', 'ifc_concept_spaces.py', 'box_geometry.py')
    return tuple(map(module_source, names))


def _method_pins():
    return {str(path): digest(path) for path in authoring_methods()}


def _payload(request, project_sha, native, *, report=None):
    if report is None:
        report = read_json(native / 'bim-verification.json')
    model_sha = digest(native / 'model.ifc')
    if (report['ifcopenshell_version'] != DESCRIPTION['version'] or report['input_sha256'] != project_sha
            or report['ifc_sha256'] != model_sha or report['model_checks_pass'] is not True
            or not report['checks'] or not all(v is True for v in report['checks'].values())):
        raise ValueError('Native authoring source/reopen checks differ')
    return dict(
        schema=PAYLOAD, coordinate_frame=request['coordinate_frame'], length_unit='m',
        model=dict(path='native/model.ifc', sha256=model_sha, format='IFC4'),
        verification=dict(path='native/bim-verification.json', sha256=digest(native / 'bim-verification.json')),
        geometry_scope=report['geometry_scope'], checks=report['checks'], design_accepted=False,
    )


def verify_evidence(result, result_path):
    if result['execution']['status'] != 'completed':
        return
    from .bim import inspect_saved

    try:
        for path, sha in _method_pins().items():
            if result['inputs'].get(path) != sha:
                raise ValueError('Native authoring method evidence differs: ' + path)
        folder = Path(result_path).parent
        native = folder / 'native'
        expected_files = {'process.json', 'provider.stdout.txt', 'provider.stderr.txt',
                          'native/model.ifc', 'native/bim-verification.json', 'native/schema-validation.json'}
        if set(result['artifacts']) != expected_files:
            raise ValueError('Native authoring artifact inventory differs')
        if not same_json(read_json(folder / 'process.json'), dict(returncode=0)):
            raise ValueError('Native authoring return code differs')
        request_path = Path(result['request']['path'])
        request = read_json(request_path)
        source = request['sources']['project']
        project = (request_path.parent / source['path']).resolve()
        fresh, issues = inspect_saved(project, native / 'model.ifc')
        if issues or not same_json(read_json(native / 'schema-validation.json'), issues):
            raise ValueError('Native authoring schema validation differs from IFC replay')
        if not same_json(read_json(native / 'bim-verification.json'), fresh):
            raise ValueError('Native authoring report differs from IFC replay')
        expected = _payload(request, source['sha256'], native, report=fresh)
        if not same_json(result['payload'], expected):
            raise ValueError('Native authoring payload differs from the saved report')
        if any(digest(folder / key) != sha for key, sha in result['artifacts'].items()):
            raise ValueError('Native authoring artifacts changed during IFC replay')
    except (OSError, ValueError, RuntimeError, AttributeError, LookupError, TypeError, ImportError) as exc:
        raise ValueError('Invalid native IFC authoring evidence: ' + str(exc)) from exc
