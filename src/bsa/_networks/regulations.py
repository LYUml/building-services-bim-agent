"""Versioned jurisdiction rule packs; scoped checks never imply full compliance."""
import argparse
import json
from pathlib import Path

from . import regulation_limits
from .source_refs import file_hash as digest
from .project_inputs import ProjectError


def _specialist(method):
    """Select a fixed handler and its source file together."""
    if method == 'flexible_duct_restrictions':
        from . import flexible_duct_rules as rules
    elif method == 'base_air_distribution_fan_power':
        from . import fan_power_rules as rules
    elif method == 'pvc_stranded_copper_bend':
        from . import cable_bend_rules as rules
    elif method == 'emergency_accommodation':
        from . import emergency_lighting_rules as rules
    elif method == 'wsd_sump_pump':
        from . import plumbing_pump_rules as rules
    elif method == 'hvac_water_piping':
        from . import water_pipe_rules as rules
    elif method == 'hvac_load_design_conditions':
        from . import hvac_rules as rules
        return rules, rules.design_conditions_check
    elif method == 'office_lighting_power_density':
        from . import lighting_rules as rules
        return rules, rules.office_check
    else:
        return None
    return rules, rules.check


def evaluate(pack, project, source_directory):
    sources, facts, decisions = regulation_limits.context(pack, project)
    checks, seen = [], set()
    root = Path(source_directory).resolve()
    for rule in pack['rules']:
        if rule['id'] in seen:
            raise ProjectError('unique rule ids required')
        seen.add(rule['id'])
        specialist = _specialist(rule['method'])
        if specialist is None:
            checks.append(regulation_limits.check(rule, root, sources, facts, decisions))
        else:
            _, check = specialist
            checks.append(check(pack, rule, project, root))
    applicable=[r for r in checks if r['status']!='not_applicable']
    pack_id, jurisdiction, coverage = regulation_limits.identity(pack)
    return dict(rule_pack=pack_id, jurisdiction=jurisdiction, checks=checks,
                supported_checks_pass=bool(applicable) and all(r['status']=='pass' for r in applicable),
                coverage=coverage,regulatory_compliance='not_established',design_accepted=False,
                scope='Selected sourced checks only; applicability assertions remain project evidence, not an independent legal determination')


def source_paths(pack, directory):
    """Only sources used by executable rules; catalog entries need no cached PDF."""
    root=Path(directory).resolve();paths=set()
    for rule in pack['rules']:
        for source_id in [rule['source_id']]+([rule['guidance_source_id']] if 'guidance_source_id' in rule else []):
            path=(root/pack['sources'][source_id]['cache_filename']).resolve()
            if not path.is_relative_to(root):raise ProjectError('source cache path escapes root')
            paths.add(path)
    return paths


def method_paths(pack):
    """Pin the dispatcher, shared limit checks and each selected rule implementation."""
    paths = {Path(__file__).resolve(), Path(regulation_limits.__file__).resolve()}
    for rule in pack['rules']:
        specialist = _specialist(rule['method'])
        if specialist is not None:
            module, _ = specialist
            paths.add(Path(module.__file__).resolve())
    return paths


def run(pack,project,sources,out):
    pack,project,out=Path(pack).resolve(),Path(project).resolve(),Path(out).resolve()
    if any(out==p or out in p.parents for p in (pack,project)):raise ProjectError('output must not contain inputs')
    before={str(p):digest(p) for p in (pack,project)}
    data=json.loads(pack.read_text(encoding='utf-8-sig'))
    before.update({str(p):digest(p) for p in method_paths(data)})
    official=source_paths(data,sources)
    if any(out==p or out in p.parents for p in official):raise ProjectError('output must not contain official sources')
    source_before={str(p):digest(p) if p.is_file() else None for p in official}
    result=evaluate(data,json.loads(project.read_text(encoding='utf-8-sig')),sources)
    if any((digest(Path(p)) if Path(p).is_file() else None)!=h for p,h in source_before.items()):raise ProjectError('official source changed during evaluation')
    before.update({p:h for p,h in source_before.items() if h is not None})
    if any(digest(Path(p))!=h for p,h in before.items()):raise ProjectError('regulation evaluation input changed')
    result.update(inputs=before,inputs_unchanged=True,missing_sources=[p for p,h in source_before.items() if h is None])
    out.mkdir(parents=True,exist_ok=False);(out/'regulation-checks.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('project',type=Path)
    for key in ('pack','sources','out'):parser.add_argument('--'+key,type=Path,required=True)
    a=parser.parse_args();result=run(a.pack,a.project,a.sources,a.out);print(json.dumps(result,indent=2))
    return 0 if result['supported_checks_pass'] else 2


if __name__=='__main__':raise SystemExit(main())
