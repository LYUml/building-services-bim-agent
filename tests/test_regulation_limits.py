"""Public specialist calls and their method evidence remain independent of dispatch."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bsa import (
    cable_bend_rules, emergency_lighting_rules, fan_power_rules, flexible_duct_rules,
    hvac_rules, lighting_rules, plumbing_pump_rules, regulation_limits, regulations, water_pipe_rules,
)
from bsa.engine import ProjectError
from bsa.source_refs import file_hash

PACKS = Path(__file__).resolve().parents[1] / 'regulations/hk'


class RuleBoundaryTests(unittest.TestCase):
    def test_specialists_do_not_reenter_the_dispatcher_or_mutate_the_pack(self):
        cases = (
            ('cable-bends-2026.11.10', cable_bend_rules.check),
            ('emergency-accommodation-2026.11.09', emergency_lighting_rules.check),
            ('fan-power-2026.11.10', fan_power_rules.check),
            ('flex-routing-2026.11.11', flexible_duct_rules.check),
            ('hvac-design-2026.11.08', hvac_rules.design_conditions_check),
            ('lighting-2026.11.08', lighting_rules.office_check),
            ('plumbing-pumps-2026.11.09', plumbing_pump_rules.check),
            ('hvac-water-2026.11.08', water_pipe_rules.check),
        )
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            for name, check in cases:
                with self.subTest(pack=name):
                    pack = json.loads((PACKS / name / 'pack.json').read_bytes())
                    project = dict(jurisdiction=pack['jurisdiction'], rule_pack=pack['id'], facts={})
                    before = json.dumps([pack, project])
                    result = regulations.evaluate(pack, project, root)
                    self.assertFalse(result['supported_checks_pass'])
                    # Direct callers can supply a single rule separately from the pack metadata.
                    header = {key: value for key, value in pack.items() if key != 'rules'}
                    with patch.object(regulations, 'evaluate', side_effect=AssertionError('recursive dispatch')):
                        rows = [check(header, rule, project, root) for rule in pack['rules']]
                        with self.assertRaises(TypeError):
                            check(header, dict(pack['rules'][0], id=[]), project, root)
                        del header['coverage']
                        with self.assertRaisesRegex(KeyError, 'coverage'):
                            check(header, pack['rules'][0], project, root)
                    self.assertEqual(json.dumps(rows), json.dumps(result['checks']))
                    self.assertEqual(json.dumps([pack, project]), before)
                    self.assertEqual(regulations.method_paths(pack), {
                        Path(module).resolve() for module in (
                            regulations.__file__, regulation_limits.__file__, check.__code__.co_filename,
                        )
                    })

    def test_shared_method_change_blocks_writing_the_receipt(self):
        pack = PACKS / '2026.11.08/pack.json'
        project = PACKS.parents[1] / 'examples/regulations-hk/project.json'
        shared = Path(regulation_limits.__file__).resolve()
        reads = 0

        def changed(path):
            nonlocal reads
            if path == shared:
                reads += 1
                if reads > 1:
                    return '0' * 64
            return file_hash(path)

        with tempfile.TemporaryDirectory() as folder, patch.object(regulations, 'digest', changed):
            output = Path(folder) / 'report'
            with self.assertRaisesRegex(ProjectError, 'evaluation input changed'):
                regulations.run(pack, project, folder, output)
            self.assertFalse(output.exists())
