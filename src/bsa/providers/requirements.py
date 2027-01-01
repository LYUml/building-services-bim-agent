"""Common inventory of source-linked host requirements;never infer source meaning."""
from bsa import module_source
from pathlib import Path
from ..workflow_methods import method_paths as workflow_methods
from ..source_refs import file_hash as digest
from ..module_contract import read_json

CAPABILITY='requirements.source-inventory'
PAYLOAD='bsa.requirements-inventory/1'
DESCRIPTION=dict(id='bsa.source-requirements',version='1',license='NOASSERTION')
ACCEPTANCE_SCOPE='Exact source passages,declared obligations and unresolved inputs only;semantic completeness,design and engineering acceptance remain unassessed'


def validate_request(request):
    if request['capability']!=CAPABILITY or set(request['sources'])!={'plan'}:
        raise ValueError('Requirements provider requires exact source-linked plan')


def inventory(request,plan_path,*,validate_plan):
    from ..workflow_sources import plan_documents
    plan_path=Path(plan_path).resolve();plan,inputs=validate_plan(plan_path)
    methods=workflow_methods() | {module_source(n) for n in ('documents.py','engine.py')}
    pins={str(p.resolve()):digest(p) for p in {*inputs,plan_path,*methods}}
    documents=plan_documents(plan_path.parent,plan)
    payload=dict(schema=PAYLOAD,coordinate_frame=request['coordinate_frame'],source_plan_sha256=digest(plan_path),
        documents=[dict(id=f'D{i:03}',path=row['brief'],sha256=row['brief_sha256'],role='primary' if i==1 else 'supplement_or_reference')
                   for i,row in enumerate([plan,*plan.get('supplemental_briefs',[])],1)],
        passages=[dict(id=row['id'],text=row['text'],locator={k:v for k,v in row.items() if k not in ('id','text')},
                       disposition=plan['passage_dispositions'][row['id']]) for row in documents['passages']],
        requirements=plan['requirements'],tasks=plan['tasks'],unresolved_inputs=plan.get('unresolved_inputs',[]),
        interpretation_status='not_assessed',engineering_execution='not_executed',geometry_bound=False,design_accepted=False)
    if any(not Path(p).is_file() or digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Requirements source changed during inventory')
    return payload,pins


def execute(request,paths,runtime,out,*,validate_plan):
    try:payload,pins=inventory(request,paths['plan'],validate_plan=validate_plan)
    except (ValueError,OSError,KeyError) as exc:
        return dict(status='failed',diagnostics=[dict(code='requirements_source_invalid',message=str(exc))],payload=None,pins={})
    return dict(status='completed',diagnostics=[],payload=payload,pins=pins)


def verify_evidence(result,result_path,*,validate_plan):
    if result['execution']['status']!='completed':return
    request_path=Path(result['request']['path']);request=read_json(request_path)
    payload,pins=inventory(request,(request_path.parent/request['sources']['plan']['path']).resolve(),validate_plan=validate_plan)
    if result['payload']!=payload or any(result['inputs'].get(p)!=sha for p,sha in pins.items()):
        raise ValueError('Requirements inventory differs from complete source replay')


class BoundInventory:
    """Only the composition root can supply executable plan validation."""
    DESCRIPTION = DESCRIPTION
    PAYLOAD = PAYLOAD
    CAPABILITY = CAPABILITY
    ACCEPTANCE_SCOPE = ACCEPTANCE_SCOPE
    __file__ = __file__
    validate_request = staticmethod(validate_request)

    def __init__(self, validate_plan):
        self.validate_plan = validate_plan

    def execute(self, request, paths, runtime, out):
        return execute(request, paths, runtime, out, validate_plan=self.validate_plan)

    def verify_evidence(self, result, result_path):
        return verify_evidence(result, result_path, validate_plan=self.validate_plan)
