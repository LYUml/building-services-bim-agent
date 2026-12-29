"""Task dispatch, host isolation and evidence behavior without an installed host."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from bsa.workflow_execution import HANDLERS
from bsa.workflow_execution.context import Execution, Host, Outcome
from bsa.workflow_execution.registry import _registry
from bsa.workflow_execution.runner import _run_task

ROOT = Path(__file__).resolve().parents[1]


def context(*tasks, host=None):
    return Execution(
        source=ROOT / "examples" / "shared-lighting-plan.json",
        plan={"tasks": list(tasks)},
        out=ROOT / "runs" / "unused",
        host=host or Host(),
        inputs={},
        runtime_inputs={},
        module_selection={"providers": {}, "disabled_providers": []},
    )


class ExecutionModuleTests(unittest.TestCase):
    def test_duplicate_task_kind_is_rejected_before_any_handler_can_run(self):
        group = {"example": HANDLERS["manual"]}
        with self.assertRaisesRegex(ValueError, "Duplicate workflow task handlers"):
            _registry(group, group)

    def test_missing_hosts_need_no_adapter_import_and_task_cannot_supply_a_runtime(self):
        for kind, module, option in (
            ("energy", "bsa.energy", "energyplus"),
            ("lighting", "bsa.lighting", "radiance_bin"),
            ("three_phase", "bsa.three_phase_bridge", "three_phase_python"),
            ("drawing_document", "bsa.drawing_access", "autocad"),
        ):
            task = {"id": "check", "kind": kind, option: "from-plan.exe"}
            with self.subTest(kind=kind), patch.dict(sys.modules, {module: None}):
                outcome = HANDLERS[kind](context(task), task)
                self.assertEqual(outcome.status, "pending")
                self.assertIn("not supplied", outcome.scope)

    def test_adapter_error_and_producer_evidence_are_local_to_one_run(self):
        task = {"id": "analysis", "kind": "electrical", "project": "office-electrical/project.json"}
        review = {"id": "review", "kind": "manual", "description": "Review the drawing."}
        first = context(task, review)
        with patch("bsa.electrical_project.run", side_effect=ValueError("missing data")) as run:
            self.assertEqual(_run_task(first, task), Outcome("fail", "ValueError: missing data"))
            run.assert_called_once_with(first.local(task["project"]), first.out / "analysis")
            self.assertEqual(_run_task(first, review), Outcome("pending", review["description"]))

        first.pins.allocation["analysis"] = "test digest"
        first.outputs.module.append(first.out / "result.json")
        second = context(task)
        self.assertEqual(second.pins.allocation, {})
        self.assertEqual(second.outputs.module, [])
