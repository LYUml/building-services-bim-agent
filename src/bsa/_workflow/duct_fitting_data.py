"""Bind externally sourced rectangular fitting tables to a fresh saved-chain case."""
import argparse
import json
from pathlib import Path

import ifcopenshell

from . import duct_chain_analysis as analysis, duct_loss_tables as tables
from .duct_loss_tables import (
    ANGLE_QUANTITIES, ANGLES, ELBOW_QUANTITIES, QUANTITIES, TRANSITION_QUANTITIES,
    calculate, flow_guard, lookup, number, prepare, render, request_status, shape_hash,
)
from .source_refs import file_hash as digest

ROOT = Path(__file__).resolve().parents[3]


def methods():
    return (*tables.methods(), Path(__file__))


def run(project, chain_directory, basis, out):
    basis, out = Path(basis).resolve(), Path(out).resolve()
    data, pins = prepare(basis)
    chain_directory = Path(chain_directory).resolve()
    if out.exists() or not out.is_relative_to(ROOT) or out.is_relative_to(chain_directory) or chain_directory.is_relative_to(out) or any(Path(p).is_relative_to(out) for p in pins):
        raise ValueError('New repository-local output outside immutable sources required')
    for p in methods():
        name, sha = str(p.resolve()), digest(p)
        if name in pins and pins[name] != sha:
            raise ValueError('Fitting source changed before native interpolation')
        pins[name] = sha
    case = analysis.run(project, chain_directory, out/'analysis')
    for name, sha in case['inputs'].items():
        if name in pins and pins[name] != sha: raise ValueError('Fitting source context conflicts with native analysis')
        pins[name] = sha
    result = calculate(ifcopenshell.open(str(chain_directory/'chain.ifc')), case, data)
    context = case['source_context']; source_plan = Path(context['plan']); source_run = Path(context['workflow'])/'workflow.json'
    if digest(source_plan) != context['plan_sha256'] or digest(source_run) != context['workflow_sha256']:
        raise ValueError('Upstream assignment context changed')
    pins[str(source_plan)] = context['plan_sha256']; pins[str(source_run)] = context['workflow_sha256']
    original = json.loads(source_plan.read_text(encoding='utf-8')); original_run = json.loads(source_run.read_text(encoding='utf-8'))
    recorded = {r['id']: r for r in original_run['requirements']}
    if len(recorded) != len(original['requirements']) or set(recorded) != {r['id'] for r in original['requirements']}:
        raise ValueError('Complete upstream requirement identity coverage required')
    for row in original['requirements']:
        if any(recorded[row['id']].get(k) != v for k, v in row.items()): raise ValueError('Upstream requirement contents differ')
    result['upstream_assignment_context'] = dict(**context, requirements=[recorded[r['id']] for r in original['requirements']],
        interpretation='Complete original-plan context,not a claim that every requirement depends on these local fittings. Original execution and acceptance states are preserved; local interpolation does not accept the assignment.')
    if any(digest(Path(p)) != sha for p, sha in pins.items()): raise ValueError('Table basis,source or engine changed during interpolation')
    result.update(inputs=pins, analysis_sha256=digest(out/'analysis/analysis.json'), scipy_version='1.18.1',
        same_saved_ifc_verified=case['same_saved_ifc_verified'])
    (out/'fitting-data.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    (out/'data-requests.json').write_text(json.dumps(dict(inputs=pins, analysis_sha256=result['analysis_sha256'],
        data_requests=result['data_requests'], upstream_assignment_context=result['upstream_assignment_context'],
        design_accepted=False), indent=2), encoding='utf-8')
    (out/'index.html').write_text(render(result, case), encoding='utf-8')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('project'); p.add_argument('chain_directory'); p.add_argument('--basis', required=True); p.add_argument('--out', required=True)
    args = p.parse_args(); r = run(args.project, args.chain_directory, args.basis, args.out)
    print(r['status'], r['calculated_table_paths'], 'calculated table paths;', r['unique_fitting_paths'], 'unique fitting paths'); raise SystemExit(2)
