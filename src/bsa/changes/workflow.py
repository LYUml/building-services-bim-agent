"""Host-selected selective replay composed with the original workflow runner."""
from pathlib import Path

from ..module_contract import read_json
from ..source_refs import reference, resolve_reference
from . import core
from ..workflow_verification import change_review as review
from ..workflow_verification.change_review import pins as pins


def prepare(checkpoint,plan):
    assessed=core.impact(checkpoint,plan=plan)
    if not assessed['plan_valid']:raise ValueError('Valid current plan required for selective replay')
    return dict(schema='bsa.workflow-reuse/1',checkpoint=reference(Path(checkpoint)/'receipt.json'),
                assessment=assessed,reused_tasks=[],design_accepted=False)


def eligible(record,task,provider,disabled,module_runtime):
    return (not any(value is not None for value in module_runtime.values()) and provider not in disabled and provider==task.get('provider') and
        task['kind']=='module_analysis' and not task.get('depends_on') and
        record['assessment']['tasks'].get(task['id'],{}).get('reuse_eligible',False))


def copy(record,task,plan,out):
    checkpoint=resolve_reference(record['checkpoint']).parent
    core.reuse(checkpoint,task['id'],Path(out)/'_reuse'/task['id'],plan=plan,module_out=Path(out)/task['id'])
    record['reused_tasks'].append(task['id'])
    return read_json(Path(out)/task['id']/'result.json')


def verify(record, plan, out, states, input_hashes=None):
    from ..workflow_checks import validate_plan
    return review.verify(record, plan, out, states, input_hashes, validate_plan=validate_plan)
