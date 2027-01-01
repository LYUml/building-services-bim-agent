"""Resolve fitting projects and pin the complete source chain before authoring."""
import json
from pathlib import Path

from . import shape_evidence
from .tee_geometry import project_namespace


def prepare(project):
    project = Path(project).resolve(); data = json.loads(project.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or set(data) != {'project_uuid', 'source', 'plan', 'workflow', 'native_task', 'section', 'endpoints'}: raise ValueError('Exact source-bound span project fields required')
    project_namespace(data)
    if any(not isinstance(data[k], str) or not data[k].strip() for k in ('source', 'native_task', 'section')): raise ValueError('Explicit source, native task and section required')
    def local(name):
        if not isinstance(name, str) or not name or Path(name).is_absolute(): raise ValueError('Relative source path required')
        path = (project.parent/name).resolve()
        if not path.is_relative_to(project.parent): raise ValueError('Span sources must remain within project source directory')
        return path
    if not isinstance(data['endpoints'], list) or len(data['endpoints']) != 2: raise ValueError('Two explicit fitting endpoints required')
    ends = []
    for row in data['endpoints']:
        if not isinstance(row, dict) or set(row) != {'project', 'model', 'binding'}: raise ValueError('Endpoint requires source project, model directory and binding')
        ends.append({k: local(v) for k, v in row.items()})
    if ends[0] == ends[1]: raise ValueError('Distinct fitting endpoints required')
    return project, data, local(data['plan']), local(data['workflow']), ends


def methods():
    return (Path(__file__), Path(__file__).parents[1]/"_workflow"/"duct_fitting_chain.py", Path(shape_evidence.__file__))


def collect_sources(project, *, verify):
    """Discover the actual immutable source chain for unified-workflow pinning."""
    from . import rectangular_tee_transitions as composition
    project, _, plan, workflow, ends = prepare(project)
    if not verify(workflow)['integrity_pass']: raise ValueError('Source native workflow changed')
    report = json.loads((workflow/'workflow.json').read_text(encoding='utf-8'))
    files = {project, plan, workflow/'workflow.json', *methods()}
    files.update(Path(p).resolve() for section in ('inputs', 'runtime_inputs') for p in report.get(section, {}))
    for name in report['artifact_hashes']:
        path = (workflow/name).resolve()
        if not path.is_relative_to(workflow): raise ValueError('Source artifact escaped native workflow')
        files.add(path)
    for end in ends:
        cp, _, tee_source, _, _ = composition.prepare(end['project'])
        files.update((cp, tee_source, end['binding'], end['model']/'assembly.json', end['model']/'assembly.ifc'))
        bundle = json.loads((end['model']/'assembly.json').read_text(encoding='utf-8'))
        for name in bundle['source_artifacts']:
            path = (end['model']/name).resolve()
            if not path.is_relative_to(end['model']): raise ValueError('Source component artifact escaped model')
            files.add(path)
        files.update(Path(p).resolve() for p in bundle['inputs'])
    if any(not p.is_file() for p in files): raise ValueError('Complete source chain files required')
    return files
