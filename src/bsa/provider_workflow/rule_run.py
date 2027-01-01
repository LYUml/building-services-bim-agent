"""Shared, source-bound invocation of the water and electrical rule engines."""
from pathlib import Path

from ..source_refs import file_hash as digest
from ..workspace import ROOT


def assess(contract, rules, request, paths, runtime, out):
    verify_producer = contract.verify_producer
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
        args = [paths['producer']]
        if 'topology' in paths:
            args.append(paths['topology'])
        report=rules.run(*args,paths['basis'],paths['pack'],sources,out/'rules',verify_producer=verify_producer)
        rules.verify(out/'rules',verify_producer=verify_producer);pins.update(report['inputs'])
    except (ValueError,OSError,KeyError) as exc:return outcome('failed','rule_evaluation_failed',str(exc))
    return dict(status='completed',diagnostics=[],payload=report['assessment'],pins=pins)


def bind(contract):
    """Bind the two standalone rule tasks without loading the public plan dispatcher."""
    from functools import partial
    from types import SimpleNamespace
    from . import water_rules, electrical_rules
    if contract is water_rules:
        from .. import water_rule_evidence as rules
    elif contract is electrical_rules:
        from .. import electrical_rule_evidence as rules
    else:
        raise ValueError('Expected water or electrical rules')
    return SimpleNamespace(EVIDENCE=contract, DESCRIPTION=contract.DESCRIPTION, PAYLOAD=contract.PAYLOAD,
                           ACCEPTANCE_SCOPE=contract.ACCEPTANCE_SCOPE, validate_request=contract.validate_request,
                           execute=partial(assess, contract, rules))
