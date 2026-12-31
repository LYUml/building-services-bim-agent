"""Independently replay rectangular network reports, tables and pressure checks."""
from pathlib import Path

from .module_contract import read_json
from .project_inputs import same_json
from .source_refs import file_hash as digest

METHODS = ('air_budget_evidence.py', 'rectangular_network.py', 'network.py', 'engine.py', 'source_refs.py')


def payload(request, report, folder, *, bound):
    def artifact(name):
        return dict(path=name, sha256=digest(folder / name))

    row = dict(
        schema='bsa.bound-air-budget/1' if bound else 'bsa.air-budget/1',
        coordinate_frame=request['coordinate_frame'], units=dict(flow='m3/s', pressure='Pa', velocity='m/s'),
        status='pass' if report['calculated_checks_pass'] else 'fail', checks=report['calculated_checks'],
        supply_flow_m3_s=report['supply_flow_m3_s'],
        required_source_total_pressure_pa=report['required_source_total_pressure_pa'],
        report=artifact('bound/analysis/network.json' if bound else 'analysis/network.json'),
        geometry_bound=bound, design_accepted=False,
    )
    if bound:
        row.update(network_input=artifact('bound/network-input.json'), binding=artifact('bound/network-binding.json'),
                   model=dict(artifact('bound/verified-model.ifc'), format='IFC4'))
    return row


def original_sources(result):
    path = Path(result['request']['path'])
    request = read_json(path)
    return request, {name: (path.parent / row['path']).resolve() for name, row in request['sources'].items()}


def verify_analysis(folder, project, project_sha256):
    """Use calculated values from the original or independently rederived project."""
    from . import network, rectangular_network

    expected = network.analysis_report(project, project_sha256, rectangular_network.calculate)
    if expected['fluids_version'] != '1.3.1':
        raise ValueError('Pinned fluids1.3.1 required for air budget replay')
    files = network.analysis_files(project, expected)
    if set(folder.iterdir()) != {folder / name for name in (*files, 'manifest.json')}:
        raise ValueError('Air analysis artifact inventory differs')
    for name, text in files.items():
        saved = (folder / name).read_bytes()
        # JSON and HTML use platform line endings. CSV is written with newline='' on both hosts.
        if saved != text.encode('utf-8') and (name == 'segments.csv' or saved != text.replace('\n', '\r\n').encode('utf-8')):
            raise ValueError('Air analysis differs from source replay: ' + name)
    manifest = dict(input_sha256=project_sha256, input_unchanged=True,
                    artifacts={name: digest(folder / name) for name in files})
    if not same_json(read_json(folder / 'manifest.json'), manifest):
        raise ValueError('Air analysis manifest differs from source replay')
    return expected


def verify_budget(result, folder, request, project, project_sha256, *, bound):
    analysis = folder / ('bound/analysis' if bound else 'analysis')
    fresh = verify_analysis(analysis, project, project_sha256)
    if not same_json(result['payload'], payload(request, fresh, folder, bound=bound)):
        raise ValueError('Common air budget differs from retained engine result')
    code = 0 if fresh['calculated_checks_pass'] else 2
    if not same_json(read_json(folder / 'process.json'), dict(returncode=code)):
        raise ValueError('Budget return code differs from source replay')
    return fresh


def verify_evidence(result, result_path):
    if result['execution']['status'] != 'completed':
        return
    try:
        request, paths = original_sources(result)
        verify_budget(result, Path(result_path).parent, request, read_json(paths['project']),
                      request['sources']['project']['sha256'], bound=False)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError('Invalid retained air-budget evidence: ' + str(exc)) from exc
