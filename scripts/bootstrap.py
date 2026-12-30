"""Project-local source installation. No global config, trust or native installs."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import venv

if __name__ == "__main__" and not __package__:
    import setup_energy
else:
    from scripts import setup_energy

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = 'https://github.com/LYUml/building-services-bim-agent.git'
CAD_EXTRAS = ['drawing', 'mcp', 'codex-setup', 'documents', 'modules', 'reports', 'vector-charts']
EXCHANGE_EXTRAS = [*CAD_EXTRAS, 'spatial', 'rooms', 'clash', 'rhino', 'network']
PROFILES = {
    'cad': CAD_EXTRAS,
    'exchange': EXCHANGE_EXTRAS,
    'hvac': [*EXCHANGE_EXTRAS, 'ids', 'bcf', 'section', 'energy', 'water'],
}


def run(args, **kwargs):
    return subprocess.run([str(x) for x in args], cwd=ROOT, check=True, **kwargs)


def validate_root(root):
    root = root.resolve()
    historical = [Path.home() / 'Desktop' / 'polyu_bse3124', root.parent / 'polyu_bse3124']
    if any(root == p.resolve() or root.is_relative_to(p.resolve()) for p in historical):
        raise ValueError('Completed historical project is read-only')
    owned = root / '.bsa'
    if not owned.resolve().is_relative_to(root):
        raise ValueError('Setup directory escapes source root')
    if owned.exists() and not (owned / 'setup-owner.json').is_file():
        raise ValueError('Existing .bsa is not owned by this installer; preserve it')
    return owned


def restore_source_git():
    """Verify the shipped snapshot, or restore immutable references for legacy releases."""
    from bsa import release_source
    snapshot = release_source.metadata(ROOT)
    if snapshot:
        release_source.verify(ROOT, snapshot)
        return
    manifest = ROOT / '.bsa-release.json'
    if (ROOT / '.git').exists() and not manifest.exists():
        return
    if not manifest.is_file():
        raise ValueError('Use a Git clone or an official source release ZIP')
    import re
    commit = json.loads(manifest.read_text(encoding='utf-8'))['commit']
    if not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError('Invalid release commit')
    if not (ROOT / '.git').exists():
        run(['git', 'init', '-b', 'main'])
        run(['git', 'remote', 'add', 'origin', ORIGIN])
    run(['git', 'fetch', 'origin', commit])
    run(['git', 'update-ref', 'HEAD', commit])
    run(['git', 'read-tree', commit])
    # A modified extracted source is preserved, but must be reconciled explicitly.
    changed = run(['git', 'diff', '--name-status', '--no-renames', '-z', 'HEAD'], capture_output=True).stdout
    if not changed:
        return
    fields = changed.rstrip(b'\0').split(b'\0')
    if len(fields) % 2 == 0 and all(status == b'D' for status in fields[::2]):
        paths = fields[1::2]
        attributes = run(['git', 'check-attr', '--source=' + commit, '-z', '--stdin', 'export-ignore'],
                         capture_output=True, input=b'\0'.join(paths) + b'\0').stdout
        expected = b''.join(path + b'\0export-ignore\0set\0' for path in paths)
        if attributes == expected:
            return
    raise ValueError('Extracted tracked sources differ from the release; no files overwritten')


def annual_option(profile, value):
    if value is None:
        return 'auto' if profile == 'hvac' and os.name == 'nt' else None
    if profile not in ('exchange', 'hvac') or os.name != 'nt':
        raise ValueError('--energyplus requires the exchange or hvac profile on Windows')
    if value == 'auto':
        return 'auto'
    return setup_energy.checked_host(value)


def annual_runtime(selected):
    if selected is None:
        return None
    if selected == 'auto':
        print('Preparing the verified EnergyPlus runtime for annual analysis', flush=True)
        selected, checksum = setup_energy.restore(room_air=True)
    else:
        checksum = None
    energyplus = setup_energy.checked_host(selected)
    return dict(energyplus=str(energyplus), archive_sha256=checksum,
                source='download' if checksum else 'existing', files_sha256=setup_energy.HOST_FILES)


def setup_extras(profile, *, openstudio=False):
    extras = list(PROFILES[profile])
    if openstudio:
        if profile not in ('exchange', 'hvac'):
            raise ValueError('--openstudio requires the exchange or hvac profile')
        if 'energy' not in extras:
            extras.append('energy')
    return extras


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=PROFILES, default='hvac')
    parser.add_argument('--openstudio', action='store_true', help='Include the pinned OpenStudio SDK and verify an editable OSM envelope')
    parser.add_argument('--energyplus', metavar='auto|EXE', help='Use a verified Windows EnergyPlus download or an existing absolute 25.2.0 executable')
    parser.add_argument('--revit', type=Path, help='Existing Revit 2027 executable for the public floor')
    parser.add_argument('--skip-floor', action='store_true', help='Skip the native Revit and AutoCAD floor example')
    parser.add_argument('--project-root', type=Path, help='Existing user project; defaults to this source checkout')
    parser.add_argument('--autocad', type=Path, help='Existing accoreconsole.exe; no native software is installed')
    parser.add_argument('--dwg-dotnet', type=Path, help='Absolute .NET host path for an existing DWG worker')
    parser.add_argument('--dwg-worker', type=Path, help='Absolute path to an existing ACadSharp worker DLL')
    args = parser.parse_args(argv)
    if sys.version_info[:2] != (3, 12):
        raise ValueError('This prerelease installer requires tested CPython 3.12')
    owned = validate_root(ROOT)
    # Validate the selected project before creating anything or installing dependencies.
    sys.path.insert(0, str(ROOT / 'src'))
    from bsa import workspace
    from bsa import project_skills
    if args.project_root:
        os.environ['BSA_PROJECT_ROOT'] = str(args.project_root.resolve())
    selected = workspace.project_root()  # includes protected-path checks
    if selected is not None and workspace.protected(selected):
        raise ValueError('Completed historical project is read-only')
    if args.autocad and not args.autocad.resolve().is_file():
        raise ValueError('Existing AutoCAD Core Console executable required')
    if args.revit and not args.revit.resolve().is_file():
        raise ValueError('Existing Revit executable required')
    extras = setup_extras(args.profile, openstudio=args.openstudio)
    annual = annual_option(args.profile, args.energyplus)
    dwg_options = []
    if args.dwg_dotnet is not None or args.dwg_worker is not None:
        if args.dwg_dotnet is None or args.dwg_worker is None:
            raise ValueError('Supply both --dwg-dotnet and --dwg-worker')
        from bsa.dwg_readback import host_runtime_files

        dotnet, worker, _, _ = host_runtime_files(args.dwg_dotnet, args.dwg_worker)
        dwg_options = ['--dwg-dotnet', dotnet, '--dwg-worker', worker]
    expected_python = owned / 'venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    project_skills.install(selected or ROOT, expected_python, check_only=True)
    restore_source_git()
    owned.mkdir(exist_ok=True)
    marker = owned / 'setup-owner.json'
    if not marker.exists():
        marker.write_text(json.dumps({'schema': 'bsa.setup-owner/1'}), encoding='utf-8')
    environment = owned / 'venv'
    if not environment.resolve().is_relative_to(owned.resolve()):
        raise ValueError('Environment escapes setup directory')
    python = environment / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not python.exists():
        if environment.exists():
            raise ValueError('Incomplete environment preserved; choose a fresh source folder')
        venv.EnvBuilder(with_pip=True).create(environment)
    command = [python, '-m', 'pip', 'install', '-e', str(ROOT) + '[' + ','.join(extras) + ']']
    if os.name == 'nt':
        command += ['-c', ROOT / 'locks/hvac-mcp-windows-py312.txt']
    run(command)
    run([python, '-m', 'pip', 'check'])
    drawing_engines = {}
    if os.name == 'nt' and args.profile == 'hvac':
        from setup_drawing_engines import install
        drawing_engines = install(ROOT, owned, python)
    autocad = args.autocad
    revit = args.revit
    if revit is None and os.name == 'nt':
        installed = Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'Autodesk/Revit 2027/Revit.exe'
        if installed.is_file():
            revit = installed
    if autocad is None and os.name == 'nt':
        candidates = sorted((Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'Autodesk').glob('AutoCAD */accoreconsole.exe'))
        if len(candidates) == 1:
            autocad = candidates[0]
    command = [python, '-m', 'bsa.codex_setup', '--python', python, '--refresh']
    engine = annual_runtime(annual)
    if os.name == 'nt' and args.profile == 'hvac':
        run([python, '-I', '-c', 'import openstudio; print(openstudio.openStudioVersion())'])
    if engine:
        command += ['--energyplus', engine['energyplus']]
    revit_mcp = None
    runner = None
    if os.name == 'nt' and args.profile == 'hvac' and revit and revit.parent.name == 'Revit 2027':
        from setup_revit_mcp import install as install_revit_mcp
        from setup_pyrevit_runner import install as install_runner
        revit_mcp = install_revit_mcp(owned)
        runner = install_runner(ROOT, owned)
        command += ['--horizun', revit_mcp['server'],'--revit',revit,'--pyrevit-runner',runner]
    if autocad:
        command += ['--autocad', autocad.resolve()]
    from bsa import work_area
    config_env = dict(os.environ, BSA_WORK_ROOT=str(work_area.root()),
                      BSA_SETUP_CENTRAL_RUNS="1" if selected is None else "0")
    run(command + dwg_options, env=config_env)
    audit = owned / 'mcp-check.json'
    skills_result = json.loads(run([python, '-m', 'bsa.project_skills', '--project', selected or ROOT,
                                   '--python', python], capture_output=True, text=True).stdout)
    print(json.dumps(skills_result, indent=2))
    # Existing SDK contract audit creates a fresh receipt under source runs.
    import uuid
    target = ROOT / 'runs' / ('setup-' + uuid.uuid4().hex + '.json')
    run([python, ROOT / 'scripts/check_mcp_contract.py', '--out', target])
    audit.write_bytes(target.read_bytes())
    config = (selected or ROOT) / '.codex/config.toml'
    run([python, ROOT / 'scripts/probe_setup_transport.py', '--config', config,
         '--out', owned / 'transport-check.json'])
    sample = owned / 'example'
    if sample.exists():
        sample = owned / 'examples' / uuid.uuid4().hex
    run([python, '-m', 'bsa.drawing_document', ROOT/'examples/drawing-document.json', '--out', sample],
        env={**os.environ, 'BSA_PROJECT_ROOT': str(owned)})
    print(f'Editable example drawing: {sample / "Drawing.dxf"}')
    receipt = dict(schema='bsa.setup/1', profile=args.profile, python=str(python), drawing_engines=drawing_engines,
                   skills_installed=True, example_dxf=str(sample/'Drawing.dxf'),
                   skill_count=skills_result['skill_count'],
                   project=str(selected or ROOT), mcp_contract_verified=True, stdio_transport_verified=True,
                   autocad_path_present=bool(autocad), dwg_readback_paths_supplied=bool(dwg_options),
                   native_execution_verified=False,
                   host_connection_verified=False, design_accepted=False)
    receipt['annual_engine'] = engine
    if args.profile in ('exchange', 'hvac'):
        print('Reopening file conversions and checking the A3 plan from IFC', flush=True)
        check = [python, '-I', ROOT / 'scripts/check_model_exchange.py', '--out', sample / 'exchange']
        if args.openstudio:
            check.append('--openstudio')
        checked = run(check, env={**os.environ, 'BSA_PROJECT_ROOT': str(owned)}, stdout=subprocess.PIPE)
        receipt['model_exchange'] = json.loads(checked.stdout.splitlines()[-1])
        print('Coordination example: ' + receipt['model_exchange']['example_pdf'])
        print('Two-room layout example: ' + receipt['model_exchange']['room_layout']['example_set'])
    receipt['revit_mcp'] = revit_mcp
    receipt['revit_batch_runner'] = str(runner) if runner else None
    receipt['revit_path_present'] = bool(revit)
    receipt['floor_hosts'] = {key:str(path) for key,path in (('revit',revit),('autocad',autocad),('runner',runner)) if path}
    if args.profile == 'hvac':
        print('Preparing checked IFC geometry references for air layouts', flush=True)
        starter = run([python, '-m', 'bsa.knowledge.starter'], stdout=subprocess.PIPE)
        receipt['reference_library'] = json.loads(starter.stdout.splitlines()[-1])
    receipt_path = owned / 'setup-result.json'
    receipt_path.write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    draw_floor = args.profile == 'hvac' and not args.skip_floor and revit and autocad
    if draw_floor:
        floor_output = selected / 'runs' if selected else work_area.runs()
        floor_project = selected or floor_output
    order_file = ROOT/'benchmarks/issued-revision/golden-nugget.json'
    if draw_floor:
        from bsa.source_refs import file_hash
        order = json.loads(order_file.read_text(encoding='utf-8'))
        samples = revit.parent/'Samples'
    if draw_floor and runner and all((samples/name).is_file() and file_hash(samples/name)==digest
                                     for name,digest in order['files'].items()):
        output = floor_output/('Golden Nugget HG EG '+uuid.uuid4().hex[:8])
        run([python,'-m','bsa.cli','coordination','issue-air-floor',order_file,'--models',samples,'--out',output],
            env={**os.environ,'BSA_PROJECT_ROOT':str(floor_project)})
        complete = json.loads((output/'air-issue.json').read_text(encoding='utf-8'))
        plan = next(p for p in complete['cad'] if p['plan_notes'])
        duties = complete['duty_review']
        receipt.update(floor_duty_review=duties, floor_duty_evidence=str(output/'reopened-duties.json'))
        print(f"Branch check covered {duties['checked_ducts']} ducts. "
              f"{duties['existing_unverified']} existing duties still need review. "
              "Whole-system performance remains unverified.", flush=True)
        receipt.update(floor_model=complete['issued'],floor_dwg=plan['dwg'],floor_plot=plan['plot'],
                       floor_evidence=str(output/'air-issue.json'),native_execution_verified=True,
                       floor_rooms=complete['rooms'],floor_schedule_members=complete['schedule_members'],
                       floor_sheets=complete['native_sheets'],floor_saved_closed_reopened=complete['saved_closed_reopened'],
                       floor_order=str(order_file),floor_original_models=str(samples),floor_issue=str(output))
        receipt_path.write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    elif draw_floor:
        output = floor_output / ('Sales Level 1 ' + uuid.uuid4().hex[:8])
        print(f'Revit and AutoCAD floor output: {output}', flush=True)
        run([python, '-m', 'bsa.public_floor', '--out', output, '--revit', revit, '--autocad', autocad]
            + (['--runner',runner] if runner else []),
            env={**os.environ, 'BSA_PROJECT_ROOT': str(floor_project)})
        receipt.update(floor_model=str(output/'model/M04_01_2024_001.rvt'),
                       floor_dwg=str(output/'issue/sheet/Drawing.dwg'), floor_plot=str(output/'issue/sheet/Drawing.pdf'),
                       floor_evidence=str(output/'issue/floor-sheet.json'), native_execution_verified=True)
        if runner:
            delivery=json.loads((output/'delivery.json').read_text(encoding='utf-8'))
            complete=delivery['whole_storey']
            plan=next(page for page in complete['cad'] if page['plan_notes'])
            receipt.update(floor_model=complete['issued'],floor_dwg=plan['dwg'],floor_plot=plan['plot'],
                           floor_evidence=str(output/'delivery.json'),floor_detail_dwg=delivery['drawing'],
                           floor_rooms=complete['rooms'],floor_schedule_members=complete['schedule_members'],
                           floor_sheets=complete['native_sheets'],floor_saved_closed_reopened=complete['saved_closed_reopened'])
        receipt_path.write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    print(json.dumps(receipt, indent=2))
    print('Open the selected project in your MCP host. Review project trust normally. Native drawing acceptance still requires reopening and visual plot review.')
    return receipt


if __name__ == '__main__':
    try:
        sys.path.insert(0, str(ROOT / 'src'))
        from bsa import work_area
        with work_area.command():
            main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print('SETUP FAILED: ' + str(exc), file=sys.stderr)
        sys.exit(1)
