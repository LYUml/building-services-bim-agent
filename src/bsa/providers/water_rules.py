"""Trusted dispatch adapter around the existing saved-water jurisdiction consumer."""
from pathlib import Path
from ..source_refs import file_hash as digest
from ..module_contract import read_json
from ..module_runtime import SavedResult

CAPABILITY='regulation.water.saved-native'
PAYLOAD='bsa.rule-assessment/1'
DESCRIPTION=dict(id='bsa.hvac-water-rules',version='1',license='NOASSERTION')
ACCEPTANCE_SCOPE='Selected HVAC water-piping rules only;scope,edition,products and whole engineering/regulatory acceptance remain separate'


def external_inputs():
    # Only the selected upstream water engine binary may be inherited as an
    # external method pin; producer/source validity is independently replayed.
    from .epanet_water import external_inputs as upstream
    return upstream()


def verify_producer(path):
    """Verify precisely the supported upstream calculation, including its native evidence."""
    from . import epanet_ifc_water

    return SavedResult(path).verify(epanet_ifc_water)


def validate_request(request):
    if request['capability']!=CAPABILITY or set(request['sources'])!={'producer','basis','pack'}:
        raise ValueError('Water rule provider requires exact producer/basis/pack sources')


def execute(request,paths,runtime,out):
    from .. import water_rule_evidence as rules
    from ..workspace import ROOT
    pins={str(Path(rules.__file__).resolve()):digest(Path(rules.__file__))}
    def outcome(status,code,message):return dict(status=status,diagnostics=[dict(code=code,message=message)],payload=None,pins=pins)
    if not runtime.get('sources'):return outcome('unavailable','source_cache_not_configured','Explicit host official-source cache path required')
    sources=Path(runtime['sources']).resolve()
    if not sources.is_relative_to(ROOT):raise ValueError('Repository-local official-source cache required')
    try:
        producer=verify_producer(paths['producer'])
        if any(request[k]!=producer[k] for k in ('project_id','scenario_id')):
            raise ValueError('Rule request project/scenario differs from producer')
        if producer['payload'] is None or producer['payload']['coordinate_frame']!=request['coordinate_frame']:
            raise ValueError('Rule request frame differs from producer')
        report=rules.run(paths['producer'],paths['basis'],paths['pack'],sources,out/'rules',verify_producer=verify_producer)
        rules.verify(out/'rules',verify_producer=verify_producer);pins.update(report['inputs'])
    except (ValueError,OSError,KeyError) as exc:return outcome('failed','rule_evaluation_failed',str(exc))
    return dict(status='completed',diagnostics=[],payload=report['assessment'],pins=pins)


def verify_evidence(result,result_path):
    if result['execution']['status']!='completed':return
    from .. import water_rule_evidence as rules
    request_path=Path(result['request']['path']);request=read_json(request_path)
    paths={k:(request_path.parent/v['path']).resolve() for k,v in request['sources'].items()}
    report=rules.verify(Path(result_path).parent/'rules',verify_producer=verify_producer)
    producer=verify_producer(paths['producer'])
    if any(request[k]!=producer[k] for k in ('project_id','scenario_id')):raise ValueError('Rule provider project/scenario differs')
    if any(Path(report[k]).resolve()!=paths[k if k!='producer_result' else 'producer'] for k in ('producer_result','basis','pack')):
        raise ValueError('Rule provider source correspondence differs')
    if any(result['inputs'].get(p)!=sha for p,sha in report['inputs'].items()) or report['assessment']!=result['payload']:
        raise ValueError('Rule provider evidence differs')
