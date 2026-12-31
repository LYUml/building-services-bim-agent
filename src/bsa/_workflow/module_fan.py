"""Solve and replay a fan against a declared, independently verified IFC budget."""
import json
from pathlib import Path

from . import air_budget_evidence, bound_air_budget, module_source
from .module_contract import read_json
from .module_runtime import SavedResult
from .project_inputs import same_json
from .source_refs import file_hash as digest


def bound_air_context(path):
    """Expose hash-linked domain files without running any provider."""
    path = Path(path).resolve()
    result = SavedResult(path).verify(bound_air_budget)
    if result['execution']['status'] != 'completed' or result['payload']['status'] != 'pass':
        raise ValueError('Passing saved-native air budget required')
    _, sources = air_budget_evidence.original_sources(result)
    payload = result['payload']
    files = dict(model=sources['model'], binding=sources['binding'],
                 project=path.parent / payload['network_input']['path'],
                 ifc=path.parent / payload['model']['path'], analysis=path.parent / payload['report']['path'])
    return files, result


def method_paths():
    names = ('rectangular_fan_binding.py', 'rectangular_fan.py', 'pump.py', 'rectangular_binding.py',
             'rectangular_network.py', 'network.py', 'air_budget_evidence.py', 'bound_air_budget.py')
    return (Path(__file__).resolve(), *(module_source(name) for name in names))


def _inputs(producer, curve, files, result):
    paths = (producer, curve, *files.values(), *method_paths())
    return result['inputs'] | {str(path): digest(path) for path in paths}


def _report(payload, producer, curve, inputs):
    return dict(payload, inputs=inputs,
                module_parent=dict(path=str(producer), sha256=inputs[str(producer)], payload_schema=bound_air_budget.PAYLOAD),
                module_curve=dict(path=str(curve), sha256=inputs[str(curve)]))


def run(producer, curve, out):
    from .rectangular_fan_binding import run as solve

    producer, curve, out = [Path(p).resolve() for p in (producer, curve, out)]
    files, result = bound_air_context(producer)
    pins = _inputs(producer, curve, files, result)
    if out.exists() or any(out == Path(p) or out in Path(p).parents for p in pins):
        raise ValueError('New fan output separate from source inputs required')
    payload = solve(*(files[k] for k in ('project', 'model', 'binding', 'ifc', 'analysis')), curve, out)
    after, verified = bound_air_context(producer)
    if after != files or not same_json(verified, result) or any(digest(Path(p)) != sha for p, sha in pins.items()):
        raise ValueError('Common budget/fan sources changed during solve')
    report = _report(payload, producer, curve, pins)
    (out / 'fan.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    verify(out)
    return report


def _operating_case(folder, selected):
    names = {'fan.json'} if selected is None else {'fan.json', 'operating-network.json', 'analysis'}
    if {p.name for p in folder.iterdir()} != names:
        raise ValueError('Fan operating case inventory differs')
    if selected is None:
        return False, {}
    operating = folder / 'operating-network.json'
    if not same_json(read_json(operating), selected):
        raise ValueError('Fan operating network differs from inherited-source replay')
    fresh = air_budget_evidence.verify_analysis(folder / 'analysis', selected, digest(operating))
    artifacts = {p.relative_to(folder).as_posix(): digest(p)
                 for p in (operating, *(folder / 'analysis').iterdir())}
    return fresh['calculated_checks_pass'], artifacts


def verify(folder):
    from . import rectangular_fan, rectangular_fan_binding

    folder = Path(folder).resolve()
    data = read_json(folder / 'fan.json')
    try:
        producer = Path(data['module_parent']['path']).resolve()
        curve = Path(data['module_curve']['path']).resolve()
        files, result = bound_air_context(producer)
        pins = _inputs(producer, curve, files, result)
        if data['inputs'] != pins:
            raise ValueError('Fan source/method evidence changed')
        project, curve_data = read_json(files['project']), read_json(curve)
        solved, selected = rectangular_fan.solve(project, curve_data)
        passed, artifacts = _operating_case(folder, selected)
        predicted = rectangular_fan.report(solved, project, curve_data, pins, passed, artifacts)
        bound = rectangular_fan_binding.report(predicted, pins, pins[str(files['ifc'])])
        if not same_json(data, _report(bound, producer, curve, pins)):
            raise ValueError('Fan result differs from inherited-source replay')
        if any(digest(Path(p)) != sha for p, sha in pins.items()):
            raise ValueError('Fan sources changed during replay')
        return data
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise ValueError('Invalid module fan evidence: ' + str(exc)) from exc
