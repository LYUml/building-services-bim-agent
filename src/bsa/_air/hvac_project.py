"""Pin a reviewed project's HVAC package settings for repeatable invocation."""
import argparse
import json
import os
from pathlib import Path, PureWindowsPath
import re

from .module_contract import read_json
from .source_refs import file_hash as digest, workspace_path
from . import hvac_package, workspace
from .workflow import validate_plan

ROOT = Path(__file__).resolve().parents[3]
FILES = ('plan', 'terminal_review', 'adpi_settings', 'plan_clearance', 'terminal_performance', 'requirements_result')
SELECTORS = ('junction_review_native_task', 'system_paths_native_task')
KEYS = {'schema', 'files', 'selectors', 'input_hashes'}
EXTERNAL_SCHEMA = 'bsa.hvac_project/2'
METHODS = (('src/bsa', '.py'), ('scripts', '.py'), ('contracts', '.json'))


def method_path(path):
    return any(path.is_relative_to(ROOT / folder) and path.suffix == suffix for folder, suffix in METHODS)


def method_inputs():
    """Pin all method sources, including those unused by this specific project."""
    paths = set()
    with workspace.input_batch() as selected:
        for folder, suffix in METHODS:
            for path in (ROOT / folder).rglob('*' + suffix):
                if path.is_file():
                    if local(path, selected=selected) != path:
                        raise ValueError('Linked HVAC method path')
                    paths.add(path)
    return paths


def local(path, *, selected=None):
    path = (selected or workspace.selection()).resolve(path)
    if path is None:
        raise ValueError('Repository-local or explicitly host-selected project configuration and inputs required')
    return path


def inventory(files, selectors):
    """Reuse plan intake and dependency discovery; do not interpret a raw brief."""
    plan, inputs = validate_plan(files['plan'])
    inputs = {local(p) for p in inputs} | set(files.values()) | method_inputs()
    for key in SELECTORS:
        value = selectors[key]
        if value is not None and (not isinstance(value, str) or not any(
                t['id'] == value and t['kind'] == 'duct_sheet_native' for t in plan['tasks'])):
            raise ValueError('Project review selector must name a declared native sheet task')
    if 'requirements_result' in files:
        from .requirements_binding import bind
        _, requirement_pins = bind(files['plan'], files['requirements_result'])
        inputs.update(local(p) for p in requirement_pins)
    if 'adpi_settings' in files:
        from .adpi_review import settings_inputs
        _,adpi_pins = settings_inputs(files['adpi_settings'])
        inputs.update(local(p) for p in adpi_pins)
    if 'terminal_performance' in files:
        from .terminal_performance import settings_inputs
        _,performance_pins=settings_inputs(files['terminal_performance'])
        inputs.update(local(p) for p in performance_pins)
        if len([t for t in plan['tasks'] if t['kind']=='terminal_throw'])!=1:
            raise ValueError('One declared terminal lookup required for performance stage')
    return {p: digest(p) for p in sorted(inputs)}


def relative(path, parent):
    if not parent.is_relative_to(ROOT) and path.is_relative_to(ROOT):
        raise ValueError('External project files must stay in the selected project')
    return Path(os.path.relpath(path, parent)).as_posix()


def create(plan, configuration, *, terminal_review=None, adpi_settings=None,
           plan_clearance=None, junction_review_native_task=None, system_paths_native_task=None,terminal_performance=None,requirements_result=None):
    configuration = local(configuration)
    if configuration.exists():
        raise ValueError('New project configuration required; existing files are preserved')
    files = {'plan': local(plan)}
    for key, value in (('terminal_review', terminal_review), ('adpi_settings', adpi_settings),
                       ('plan_clearance', plan_clearance),('terminal_performance',terminal_performance),('requirements_result',requirements_result)):
        if value is not None:
            files[key] = local(value)
    selectors = dict(junction_review_native_task=junction_review_native_task,
                     system_paths_native_task=system_paths_native_task)
    pins = inventory(files, selectors)
    if configuration in pins:
        raise ValueError('Configuration cannot replace an input')
    # A selected project and the installed tool can be on different volumes.
    # Only method names use the tool root. The document never supplies a root.
    data = dict(schema='bsa.hvac_project', files={k: relative(v, configuration.parent) for k, v in files.items()},
                selectors=selectors, input_hashes={})
    if not configuration.is_relative_to(ROOT):
        data.update(schema=EXTERNAL_SCHEMA, method_hashes={})
    for path, sha in pins.items():
        if 'method_hashes' in data and method_path(path):
            data['method_hashes'][path.relative_to(ROOT).as_posix()] = sha
        else:
            data['input_hashes'][relative(path, configuration.parent)] = sha
    configuration.parent.mkdir(parents=True, exist_ok=True)
    with configuration.open('x', encoding='utf-8') as stream:
        json.dump(data, stream, indent=2)
    return data


def snapshot(configuration):
    """Read the original pins for both verification and read-only drift inspection."""
    with workspace.input_batch() as selected:
        return _snapshot(local(configuration, selected=selected), selected)


def _snapshot(configuration, selected):
    data = read_json(configuration)
    external = isinstance(data, dict) and data.get('schema') == EXTERNAL_SCHEMA
    if external:
        if set(data) != KEYS | {'method_hashes'} or configuration.is_relative_to(ROOT):
            raise ValueError('Exact HVAC configuration in a host-selected external project required')
    elif not isinstance(data, dict) or set(data) != KEYS or data['schema'] != 'bsa.hvac_project':
        raise ValueError('Exact HVAC project configuration required; no engine or command fields permitted')
    if not isinstance(data['files'], dict) or 'plan' not in data['files'] or set(data['files']) - set(FILES):
        raise ValueError('Explicit supported project files required')
    if not isinstance(data['selectors'], dict) or set(data['selectors']) != set(SELECTORS):
        raise ValueError('Exact review selectors required; omitted reviews must remain null')
    def resolve(value):
        if not isinstance(value, str) or not value.strip() or PureWindowsPath(value).anchor or ':' in value:
            raise ValueError('Nonempty relative workspace reference required')
        path = local(configuration.parent / value, selected=selected)
        if path != Path(os.path.abspath(configuration.parent / value)):
            raise ValueError('Linked HVAC project path')
        if external and relative(path, configuration.parent) != value:
            raise ValueError('Normalized relative project path required')
        return path

    files = {key: resolve(value) for key, value in data['files'].items()}
    pins = {}
    for key in ('input_hashes', 'method_hashes') if external else ('input_hashes',):
        table = data[key]
        if not isinstance(table, dict) or not table:
            raise ValueError('Explicit source input hashes required')
        for name, sha in table.items():
            if not isinstance(sha, str) or not re.fullmatch('[0-9a-f]{64}', sha):
                raise ValueError('Explicit source input hashes required')
            if key == 'method_hashes':
                path = workspace_path('tool', name, selected=selected)
                if not method_path(path) or path.relative_to(ROOT).as_posix() != name:
                    raise ValueError('Canonical HVAC method path required')
            else:
                path = resolve(name)
            if path in pins or path == configuration:
                raise ValueError('Distinct source paths separate from configuration required')
            pins[path] = sha
    if not set(files.values()) <= pins.keys():
        raise ValueError('Complete current plan/settings input inventory required')
    return files, data['selectors'], pins


def differences(pins, *, include_additions=False):
    """Compare one set of original pins without reopening the configuration."""
    changed, removed, project = [], [], []
    for path, expected in pins.items():
        actual = digest(path) if path.is_file() else None
        if actual == expected:
            continue
        row = dict(path=str(path), before=expected, after=actual)
        if not method_path(path):
            project.append(row)
        elif actual is None:
            removed.append(row)
        else:
            changed.append(row)
    # Clean loads check additions in the full inventory below.
    added = []
    if include_additions or project or changed or removed:
        added = sorted(str(p) for p in method_inputs() if p not in pins)
    return project, dict(changed=changed, removed=removed, added=added)


def load(configuration):
    configuration = local(configuration)
    configuration_hash = digest(configuration)
    files, selectors, pins = snapshot(configuration)
    changes, methods = differences(pins)
    if changes or any(methods.values()):
        if digest(configuration) != configuration_hash:
            raise ValueError('Project configuration changed during input validation')
        summary = ('project inputs changed or missing; source review required' if changes else
                   'project inputs unchanged; tool-only drift requires fresh configuration and execution')
        details = [row['path'] for row in changes]
        details += [row['path'] for row in methods['changed'] + methods['removed']]
        details += methods['added']
        raise ValueError('Project source changed: '+summary+'; '+str(len(details))+
                         ' affected files. First paths: '+', '.join(details[:5])+
                         '. Full read-only diagnosis: python -m bsa.hvac_refresh inspect "'+str(configuration)+'"')
    actual = inventory(files, selectors)
    if pins != actual:
        raise ValueError('Complete current plan/settings input inventory required')
    if digest(configuration) != configuration_hash:
        raise ValueError('Project configuration changed during input validation')
    pins[configuration] = configuration_hash
    return files, selectors, pins


def run(configuration, output, *, font, autocad=None, module_providers=None, disabled_module_providers=()):
    configuration = local(configuration)
    files, selectors, pins = load(configuration)
    output = local(output)
    if output.exists() or any(p == output or p.is_relative_to(output) for p in pins):
        raise ValueError('New output directory separate from all configured sources required')
    # Engines/fonts stay explicit host arguments. Document/configuration content
    # cannot select a program or issue a shell command.
    result = hvac_package.run(files['plan'], output, font=font, autocad=autocad,
        **{k: v for k, v in files.items() if k != 'plan'}, **selectors,
        **(dict(module_providers=module_providers,disabled_module_providers=disabled_module_providers) if module_providers or disabled_module_providers else {}))
    if any(not p.is_file() or digest(p) != sha for p, sha in pins.items()):
        raise ValueError('Project configuration or source changed during package execution')
    if inventory(files, selectors) != {p: h for p, h in pins.items() if p != configuration}:
        raise ValueError('Project method/input inventory changed during package execution')
    if digest(configuration) != pins[configuration]:
        raise ValueError('Project configuration changed during final inventory')
    receipt = dict(configuration=str(configuration), configuration_sha256=pins[configuration],
        input_hashes={str(p): sha for p, sha in pins.items()},
        package_sha256=digest(output/'package.json'), generator_sha256=digest(Path(__file__)),
        status=result['status'], module_selection=result.get('module_selection'), design_accepted=False,
        scope='Pinned interpreted-project settings replay only; raw brief interpretation, actual visual review and full engineering acceptance remain separate')
    (output/'project-run.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prepare = commands.add_parser('create')
    prepare.add_argument('plan'); prepare.add_argument('--out', required=True)
    for key in FILES[1:] + SELECTORS:
        prepare.add_argument('--' + key.replace('_', '-'))
    execute = commands.add_parser('run')
    execute.add_argument('configuration'); execute.add_argument('--out', required=True)
    execute.add_argument('--font', required=True); execute.add_argument('--autocad')
    execute.add_argument('--module-provider',action='append',default=[])
    execute.add_argument('--disable-module-provider',action='append',default=[])
    from .workflow_modules import parse_provider_options
    args = parser.parse_args()
    if args.command == 'create':
        create(args.plan, args.out, **{k: getattr(args, k) for k in FILES[1:] + SELECTORS})
        print('Project configuration saved; engineering interpretation and acceptance remain separate')
        return 0
    result = run(args.configuration, args.out, font=args.font, autocad=args.autocad,module_providers=parse_provider_options(args.module_provider),disabled_module_providers=args.disable_module_provider)
    print(result['status'] + '; full engineering acceptance pending')
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
