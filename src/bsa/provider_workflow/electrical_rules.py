"""Trusted dispatch adapter around the existing whole-path electrical jurisdiction consumer."""
from pathlib import Path
from ..source_refs import file_hash as digest
from ..module_contract import read_json
from ..module_runtime import SavedResult

EVIDENCE_METHODS = ('provider_workflow/rule_run.py', 'providers/electrical_rules.py',)
CAPABILITY='regulation.electrical.radial-paths'
PAYLOAD='bsa.rule-assessment/1'
DESCRIPTION=dict(id='bsa.electrical-path-rules',version='1',license='NOASSERTION')
ACCEPTANCE_SCOPE='Selected radial whole-path voltage-drop rules only;scope,edition,products and whole engineering/regulatory acceptance remain separate'


def verify_producer(path):
    """Verify precisely the supported upstream calculation, including its native evidence."""
    from . import electrical_circuits

    return SavedResult(path).verify(electrical_circuits)


def validate_request(request):
    if request['capability']!=CAPABILITY or set(request['sources'])!={'producer','topology','basis','pack'}:
        raise ValueError('Electrical rule provider requires exact producer/topology/basis/pack sources')


def verify_evidence(result,result_path):
    if result['execution']['status']!='completed':return
    from .. import electrical_rule_evidence as rules
    request_path=Path(result['request']['path']);request=read_json(request_path)
    paths={k:(request_path.parent/v['path']).resolve() for k,v in request['sources'].items()}
    report=rules.verify(Path(result_path).parent/'rules',verify_producer=verify_producer)
    producer=verify_producer(paths['producer'])
    if any(request[k]!=producer[k] for k in ('project_id','scenario_id')):raise ValueError('Rule provider project/scenario differs')
    if any(Path(report[k]).resolve()!=paths[k if k!='producer_result' else 'producer'] for k in ('producer_result','topology','basis','pack')):
        raise ValueError('Rule provider source correspondence differs')
    if any(result['inputs'].get(p)!=sha for p,sha in report['inputs'].items()) or report['assessment']!=result['payload']:
        raise ValueError('Rule provider evidence differs')
