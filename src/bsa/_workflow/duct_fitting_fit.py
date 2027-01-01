"""Necessary planar extent checks for a saved tee/transition composition on native source routes."""
import argparse
import json
from pathlib import Path

from . import rectangular_tee_transitions as composition
from .source_refs import file_hash as digest
from .workspace import allowed

from . import duct_arm_fit
from .duct_arm_fit import assess as assess


def run(plan, workflow, native_task, project, model_directory, binding_path, out):
    from .duct_junctions import review as read_review
    from .workflow_sources import local_path
    import ezdxf
    from .workflow_checks import verify
    plan, workflow, project, model_directory, binding_path, out = [Path(p).resolve() for p in (plan, workflow, project, model_directory, binding_path, out)]
    project, data, source, spec, children = composition.prepare(project)
    paths = [plan, project, source, binding_path, model_directory/'assembly.json', model_directory/'assembly.ifc']
    if out.exists() or not all(allowed(p) for p in (plan,workflow,project,model_directory,binding_path,out)) or any(out == p or out in p.parents for p in paths) or any(out.is_relative_to(p) or p.is_relative_to(out) for p in (workflow, model_directory)):
        raise ValueError('New selected workspace review directory outside source/model/workflow required')
    bundle = json.loads((model_directory/'assembly.json').read_text(encoding='utf-8'))
    if bundle['inputs'].get(str(project)) != digest(project) or bundle['ifc_sha256'] != digest(model_directory/'assembly.ifc'):
        raise ValueError('Saved composition does not match project or IFC')
    artifacts = []
    for name, sha in bundle['source_artifacts'].items():
        artifact = (model_directory/name).resolve()
        if not artifact.is_relative_to(model_directory) or not artifact.is_file() or digest(artifact) != sha: raise ValueError('Component artifact changed')
        artifacts.append(artifact)
    if any(not Path(p).is_file() or digest(Path(p)) != sha for p, sha in bundle['inputs'].items()): raise ValueError('Composition source changed')
    pins = {str(p): digest(p) for p in paths+artifacts+[Path(p) for p in bundle['inputs']]+[Path(__file__), Path(duct_arm_fit.__file__)]}
    fresh = composition.inspect(model_directory/'assembly.ifc', spec, data, children)
    out.mkdir(parents=True)
    review = read_review(plan, workflow, native_task, out/'junction-review.json', verify=verify, local_path=local_path, read_dxf=ezdxf.readfile)
    result = assess(review, spec, children, json.loads(binding_path.read_text(encoding='utf-8')))
    if any(digest(Path(p)) != sha for p, sha in pins.items()) or not verify(workflow)['integrity_pass']: raise ValueError('Source/model/workflow changed during fit review')
    result.update(inputs=pins, junction_review_sha256=digest(out/'junction-review.json'),
        assembly_checks=fresh, source_workflow_integrity_pass=True, saved_model_reinspected=True)
    (out/'fit-review.json').write_text(json.dumps(result, indent=2), encoding='utf-8'); return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('plan', 'workflow', 'native_task', 'project', 'model_directory', 'binding'): parser.add_argument(arg)
    parser.add_argument('--out', required=True); args = parser.parse_args()
    result = run(args.plan, args.workflow, args.native_task, args.project, args.model_directory, args.binding, args.out)
    print(result['status'], result['plan_extent_check_pass']); raise SystemExit(2 if result['plan_extent_check_pass'] else 1)
