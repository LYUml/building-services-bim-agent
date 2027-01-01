"""Cross-package guarantees for the public plan, runtime and evidence APIs."""

import ast
import inspect
import unittest
from pathlib import Path
from unittest.mock import patch

from bsa import workflow
from bsa.workflow_execution import HANDLERS, execute
from bsa.workflow_methods import method_paths
from bsa.workflow_sources import plan_documents
from bsa.workflow_validation import VALIDATORS
from bsa.workflow_checks import validate_plan, verify
from bsa.workflow_verification import REVIEWERS

ROOT = Path(__file__).resolve().parents[1]


class WorkflowBoundaryTests(unittest.TestCase):
    def test_existing_api_is_a_single_implementation(self):
        self.assertIs(workflow.plan_documents, plan_documents)
        self.assertIs(workflow.validate_plan, validate_plan)
        self.assertIs(workflow.execute, execute)
        self.assertIs(workflow.verify, verify)

    def test_every_allowed_task_has_one_handler_and_all_reviewers_are_reachable(self):
        self.assertEqual(set(VALIDATORS), set(HANDLERS))
        self.assertLessEqual(set(REVIEWERS), set(VALIDATORS))
        for kind, rules in VALIDATORS.items():
            with self.subTest(kind=kind):
                self.assertEqual(len(rules), len(set(rules)))
                self.assertTrue(all(callable(rule) for rule in rules))
                self.assertTrue(callable(HANDLERS[kind]))
        for registry in (HANDLERS, VALIDATORS, REVIEWERS):
            with self.assertRaises(TypeError):
                registry["external.command"] = None

    def test_discipline_tables_are_connected_to_their_registry(self):
        base = Path(workflow.__file__).resolve().parent
        for package, table, functions in (
            ("workflow_validation", "RULES", [rule for rules in VALIDATORS.values() for rule in rules]),
            ("workflow_execution", "HANDLERS", HANDLERS.values()),
        ):
            active = {Path(inspect.getfile(fn)).resolve() for fn in functions}
            for path in (base / package).glob("*.py"):
                declarations = ast.parse(path.read_bytes()).body
                if any(
                    isinstance(node, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == table for target in node.targets)
                    for node in declarations
                ):
                    self.assertIn(path, active)

    def test_shared_and_discipline_checks_both_run_in_order(self):
        from bsa.workflow_validation import contextual, networks, project, regulations
        from bsa.workflow_validation.registry import check_gates

        for kind, expected in (
            ("manual", (check_gates,)),
            ("knowledge_query", (contextual.check_knowledge, check_gates)),
            ("engineering_data", (contextual.check_engineering_data, check_gates)),
            ("network_design", (check_gates, project.check_project_file, networks.check_network_design)),
            (
                "regulated_water_model",
                (
                    check_gates,
                    regulations.check_rule_sources,
                    networks.check_regulated_water_model,
                    networks.check_network_model,
                ),
            ),
        ):
            with self.subTest(kind=kind):
                self.assertEqual(VALIDATORS[kind], expected)

    def test_invalid_kind_cannot_load_a_host_or_fall_back_to_manual(self):
        path = ROOT / "examples/drawing-workflow-plan.json"
        for invalid in ("some_plugin.run", ["manual"], None):
            plan = workflow.read_json(path)
            plan["tasks"][0]["kind"] = invalid
            with self.subTest(kind=invalid), patch("bsa.workflow_validation.read_json", return_value=plan):
                with self.assertRaisesRegex(workflow.ProjectError, "unknown task adapter"):
                    validate_plan(path)

    def test_method_pins_follow_the_implementation_across_package_boundaries(self):
        files = method_paths()
        self.assertTrue(all(path.is_file() for path in files))
        self.assertIn(Path(workflow.__file__).resolve(), files)
        functions = [rule for rules in VALIDATORS.values() for rule in rules]
        functions.extend(
            [*HANDLERS.values(), *REVIEWERS.values(), validate_plan, execute, verify, plan_documents]
        )
        self.assertFalse({Path(inspect.getfile(fn)).resolve() for fn in functions} - files)
        self.assertFalse(any(path.name.endswith("cli.py") for path in files))
