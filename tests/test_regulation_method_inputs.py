"""Keep direct adapters and the rule dispatcher bound to the same method files."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from bsa import (
    epanet_pipe_regulations, hvac_idf_rules, lighting_regulations, plumbing_pump_binding,
    regulation_limits, regulations, water_pipe_regulations,
)
from bsa.energy import build, validate
from bsa.project_inputs import ProjectError
from bsa.source_refs import file_hash

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples'
PACKS = ROOT / 'regulations/hk'


class RuleMethodInputTests(unittest.TestCase):
    def test_pack_methods_do_not_import_the_electrical_calculator(self):
        code = """
import json, sys
from pathlib import Path
from bsa import regulations
packs = list(Path('regulations/hk').glob('*/pack.json'))
assert packs
for pack in packs:
    regulations.method_paths(json.loads(pack.read_bytes()))
assert 'bsa.engine' not in sys.modules
"""
        subprocess.run([sys.executable, '-B', '-c', code], cwd=ROOT, check=True, timeout=15)

    def test_direct_adapters_record_rule_methods_and_detect_changes(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'runs') as folder:
            root = Path(folder)
            project = json.loads((EXAMPLES / 'sizing-humidity/project.json').read_bytes())
            build(validate(project), 12, root)
            cases = (
                (lighting_regulations, 'lighting-2026.11.08', 'office-electrical/project.json',
                 'office-electrical/geometry.json', 'regulations-hk-lighting/shared-space-basis.json'),
                (hvac_idf_rules, 'hvac-design-2026.11.08', root / 'model.idf',
                 'regulations-hk-hvac/zone-bases.json'),
                (water_pipe_regulations, 'hvac-water-2026.11.08', 'regulations-hk-water/network.json',
                 'regulations-hk-water/bases.json'),
                (epanet_pipe_regulations, 'hvac-water-2026.11.08', 'hvac-circulation/project.json',
                 'hvac-circulation/regulatory-bases.json'),
                (plumbing_pump_binding, 'plumbing-pumps-2026.11.09', 'hk-plumbing-pumps/network.json',
                 'hk-plumbing-pumps/curve.json', 'hk-plumbing-pumps/binding.json'),
            )
            for module, name, *inputs in cases:
                with self.subTest(adapter=module.__name__):
                    pack = PACKS / name / 'pack.json'
                    args = [*(EXAMPLES / p for p in inputs), pack, root]
                    report = module.run(*args, root / module.__name__)
                    for path in regulations.method_paths(json.loads(pack.read_bytes())):
                        self.assertEqual(report['inputs'][str(path)], file_hash(path))
                    self.assertFalse(report['design_accepted'])

                    # Change a private stand-in during evaluation without touching installed code.
                    shared = root / 'method.py'
                    shared.write_bytes(Path(regulation_limits.__file__).read_bytes())

                    def changed(*args):
                        result = regulations.evaluate(*args)
                        shared.write_bytes(b'# changed')
                        return result

                    with patch.object(regulation_limits, '__file__', str(shared)), patch.object(
                        module, 'evaluate', changed
                    ), self.assertRaisesRegex(ProjectError, 'changed'):
                        module.run(*args, root / (module.__name__ + '-changed'))
