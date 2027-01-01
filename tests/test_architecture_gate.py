"""Isolated architectural fixtures. The tested code must never be imported."""

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import check_architecture as cli
from scripts.bsa_architecture import budget, graph, reports, sources
from scripts.bsa_architecture.analysis import Analysis

ROOT = Path(__file__).resolve().parents[1]
INIT = """DOMAINS = ("air","cad","bim","platform","optimization","workflow")
def module_source(name): pass
raise AssertionError("The scanner must not execute this package")
"""


def files(rows):
    return [(k, v.encode()) for k, v in {"__init__.py": INIT, **rows}.items()]


def scan(rows):
    return Analysis.read(files(rows))


class Imports(unittest.TestCase):
    def test_flat_packages_re_exports_and_relative_aliases(self):
        a = scan(
            {
                "_air/pipe.py": "from bsa import module_source, fluid\nfrom .fluid import name\nfrom .fluid import flow as f",
                "_air/fluid/__init__.py": "from .flow import name",
                "_air/fluid/flow.py": "from .. import pressure\nname='flow'",
                "_air/pressure.py": "import bsa.workspace as root",
                "_platform/workspace.py": "from pathlib import Path",
            }
        )
        self.assertEqual(
            set(a.graphs["load"]),
            {
                ("bsa.pipe", "bsa"),
                ("bsa.pipe", "bsa.fluid"),
                ("bsa.pipe", "bsa.fluid.flow"),
                ("bsa.fluid", "bsa.fluid.flow"),
                ("bsa.fluid.flow", "bsa.pressure"),
                ("bsa.pressure", "bsa.workspace"),
            },
        )
        self.assertFalse(a.debt)
        self.assertEqual([r.symbol for r in a.graphs["load"]["bsa.pipe", "bsa.fluid"]], ["fluid", "name"])
        self.assertEqual(a.modules["bsa.fluid"].path, "src/bsa/_air/fluid/__init__.py")

    def test_type_guards_decorators_class_scope_and_fallbacks(self):
        a = scan(
            {
                "_air/a.py": """import typing as t
from typing import TYPE_CHECKING as check
if t.TYPE_CHECKING:
    from bsa import b
if not check:
    import sys
else:
    import bsa.c
class C:
    import bsa.d
    async def f(self):
        from bsa import e
        if check:
            import bsa.f
@__import__('bsa.g').wrap
def operation(arg=__import__('bsa.h')):
    try:
        import some_vendor
    except ImportError:
        import bsa.i
later=lambda:__import__("bsa.j")
""",
                **{f"_air/{k}.py": "" for k in "bcdefghij"},
            }
        )
        by_kind = {
            kind: sorted(i.target for i in a.imports if i.origin == "internal" and i.kind == kind)
            for kind in ("type", "top", "local")
        }
        self.assertEqual(
            by_kind,
            dict(
                type=["bsa.b", "bsa.c", "bsa.f"],
                top=["bsa.d", "bsa.g", "bsa.h"],
                local=["bsa.e", "bsa.i", "bsa.j"],
            ),
        )
        self.assertIn(("some_vendor", "third-party"), [(i.target, i.origin) for i in a.imports])
        self.assertNotIn(("bsa.a", "bsa.b"), a.graphs["runtime"])

    def test_importlib_alias_and_computed_dispatch(self):
        a = scan(
            {
                "_air/a.py": """from importlib import import_module as load
import importlib as lib
load('.b',__package__)
lib.import_module('bsa.b')
load(plugin_name)
""",
                "_air/b.py": "import bsa.a",
            }
        )
        self.assertEqual(len(a.graphs["runtime"]["bsa.a", "bsa.b"]), 2)
        self.assertEqual(a.groups["load"], [("bsa.a", "bsa.b")])
        self.assertIn(("computed", "bsa.a", "importlib.import_module#1"), a.debt)

    def test_reject_shadowing_and_invalid_references(self):
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            scan({"_air/shared.py": "", "_bim/shared/__init__.py": ""})
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            scan({"_air/Zone.py": "", "_bim/zone.py": ""})
        with self.assertRaisesRegex(ValueError, "invalid relative"):
            scan({"_air/x.py": "from .. import no"})
        with self.assertRaises(SyntaxError):
            scan({"_air/x.py": "from .a import"})
        a = scan({"_air/a.py": "import bsa.missing\nfrom bsa import typo"})
        self.assertEqual(len(list(budget.check(a, set()))), 2)

    def test_private_domain_paths_cannot_hide_edges(self):
        a = scan({"_air/a.py": "from ._cad import x", "_cad/x.py": "from bsa._air.a import value"})
        self.assertEqual(a.groups["load"], [("bsa.a", "bsa.x")])
        self.assertEqual(sum(k == "physical" for k, _, _ in a.debt), 2)
        self.assertIn(("direction/engineering/drawing", "bsa.a", "bsa.x"), a.debt)


class Rules(unittest.TestCase):
    def test_upward_imports_fail_in_all_scopes(self):
        for text in (
            "import bsa.editor_cli",
            "def f():\n    import bsa.editor_cli",
            "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import bsa.editor_cli",
        ):
            a = scan({"plant/load.py": text, "_platform/editor_cli.py": ""})
            self.assertIn(("direction/engineering/interface", "bsa.plant.load", "bsa.editor_cli"), a.debt)
        a = scan(
            {
                "_platform/editor_cli.py": "import bsa.study",
                "_workflow/study.py": "import bsa.engineering, bsa.model_adapters, bsa.view, bsa.search",
                "_air/engineering.py": "import math",
                "_bim/model_adapters/__init__.py": "import ifcopenshell",
                "_cad/view.py": "import ezdxf",
                "_optimization/search.py": "import bsa.engineering",
            }
        )
        self.assertFalse(a.debt)

    def test_external_boundaries_and_real_adapter_imports(self):
        a = scan(
            {
                "plant/duty.py": "def load():\n    import ifcopenshell.util, ezdxf, mcp",
                "_bim/ifc_parts.py": "import ifcopenshell",
            }
        )
        self.assertEqual(
            {k for k, _, _ in a.debt},
            {"sdk/engineering/adapter", "sdk/engineering/drawing", "sdk/engineering/interface"},
        )

    def test_delayed_cycle_has_complete_witness_and_does_not_count_as_loading(self):
        a = scan({"_air/a.py": "from . import b", "_air/b.py": "def run():\n    import bsa.a"})
        self.assertFalse(a.groups["load"])
        self.assertEqual(a.groups["runtime"], [("bsa.a", "bsa.b")])
        after = scan({"_air/a.py": "import bsa.b", "_air/b.py": "import bsa.a"})
        self.assertTrue(any("load cycle" in p for p in budget.check(after, set(a.debt))))
        self.assertTrue(
            any("local imports" in p for p in budget.check(a, set(a.debt), parent=set(after.debt)))
        )
        problem = a.describe("runtime", "bsa.b", "bsa.a")
        self.assertIn("bsa.b -> bsa.a -> bsa.b", problem)
        self.assertIn("src/bsa/_air/b.py:2 [local]", problem)
        self.assertIn("src/bsa/_air/a.py:1 [top]", problem)

    def test_file_cycles_cannot_be_reintroduced_by_editing_the_lock(self):
        for closing, rule in (("import bsa.a", "load"), ("def run():\n    import bsa.a", "runtime")):
            graph = scan({"_air/a.py": "import bsa.b", "_air/b.py": closing})
            forged = budget.parse(budget.serialize(graph.debt))
            for exact in (True, False):
                with self.subTest(rule=rule, exact=exact):
                    errors = list(budget.check(graph, forged, exact=exact))
                    self.assertTrue(any(rule + " cycle" in error for error in errors))

    def test_package_only_cycle_and_initializer(self):
        a = scan(
            {
                "plant/a.py": "import bsa.roomair.b",
                "plant/c.py": "",
                "roomair/b.py": "",
                "roomair/d.py": "import bsa.plant.c",
            }
        )
        self.assertFalse(a.groups["runtime"])
        self.assertEqual(a.groups["package"], [("bsa.plant", "bsa.roomair")])
        self.assertIn("src/bsa/roomair/d.py:1", a.describe("package", "bsa.plant", "bsa.roomair"))
        pkg = scan(
            {
                "_workflow/run/__init__.py": "from .runner import start",
                "_workflow/run/runner.py": "def start():\n    import bsa.dispatch",
                "_workflow/dispatch.py": "from bsa.run import start",
            }
        )
        self.assertEqual(pkg.groups["runtime"], [("bsa.dispatch", "bsa.run", "bsa.run.runner")])

    def test_expansion_chords_and_replacement_edges_are_not_fungible(self):
        original = {"_air/a.py": "import bsa.b", "_air/b.py": "import bsa.c", "_air/c.py": "import bsa.a"}
        base = scan(original)
        known = set(base.debt)
        for extra in (
            {"_air/a.py": "import bsa.b,bsa.c"},
            {"_air/a.py": "import bsa.b,bsa.d", "_air/d.py": "import bsa.a"},
            {"_air/a.py": "import bsa.c", "_air/c.py": "import bsa.a"},
        ):
            changed = scan({**original, **extra})
            self.assertTrue(list(budget.check(changed, known, exact=False)))
            self.assertTrue(list(budget.check(changed, set(changed.debt), parent=known)))
        fixed = scan({**original, "_air/a.py": ""})
        self.assertIn("--tighten", next(budget.check(fixed, known)))
        self.assertFalse(list(budget.check(fixed, set(), parent=known)))

    def test_gate_returns_nonzero_for_the_same_counterexample_as_ci(self):
        bad = {"_air/a.py": "def solve():\n    import bsa.b", "_air/b.py": "import bsa.a"}
        loader = {
            "_air/a.py": "import importlib as lib\nload = lib.import_module\ndef solve():\n    load('bsa.b')",
            "_air/b.py": "import bsa.a",
        }
        for problem, code, line in (
            (bad, 1, 2),
            (loader, 1, 4),
            ({"_air/a.py": "import math"}, 0, None),
        ):
            log = io.StringIO()
            with (
                patch.object(sources, "files", return_value=files(problem)),
                patch.object(Path, "read_text", return_value=budget.serialize(set())),
                redirect_stderr(log),
                redirect_stdout(log),
            ):
                self.assertEqual(cli.main([]), code)
            if code:
                self.assertIn(f"src/bsa/_air/a.py:{line} [local]", log.getvalue())

    def test_budget_cannot_grow_by_tightening(self):
        a = scan({"_air/f.py": "import bsa.f"})
        with (
            patch.object(Path, "read_text", return_value=budget.serialize(set())),
            patch.object(Path, "write_text") as write,
        ):
            with self.assertRaisesRegex(ValueError, "Cannot widen"):
                budget.tighten(a, ROOT)
            write.assert_not_called()
        self.assertEqual(budget.parse(budget.serialize(a.debt)), set(a.debt))
        with self.assertRaises(ValueError):
            budget.parse(budget.serialize(a.debt).replace('["bsa.f"]', '["bsa.f", "bsa.f"]'))

    def test_iterative_graph_and_host_free_reports(self):
        edges = {(str(i), str(i + 1)): () for i in range(3000)}
        self.assertFalse(graph.components(edges))
        edges["3000", "2999"] = ()
        self.assertEqual(graph.components(edges), [("2999", "3000")])
        a = scan({"_air/a.py": "import bsa.b", "_air/b.py": "import bsa.a"})
        self.assertIn("runtime cycle", reports.markdown(a, []))
        self.assertTrue(reports.inventory(a)["imports"])
        self.assertNotIn(str(ROOT), str(reports.inventory(a)))

class SolverBoundary(unittest.TestCase):
    def test_required_surface_exists_and_is_closed(self):
        from scripts.bsa_architecture.solver import SURFACE

        expected = {"bsa", "bsa.optimization", "bsa.design_inputs"} | {
            "bsa.optimization." + key for key in ("search", "policy", "regret", "tradeoffs")
        }
        self.assertEqual(SURFACE, expected)
        self.assertFalse(expected - sources.catalog(sources.files(ROOT, None)).keys())

    def test_evaluator_can_use_domain_calculation_and_solver(self):
        a = scan({
            "_optimization/optimization/__init__.py": "from .search import solve",
            "_optimization/optimization/search.py": "from .policy import validate",
            "_optimization/optimization/policy.py": "from ..design_inputs import keys",
            "_platform/design_inputs.py": "from math import isfinite",
            "_optimization/optimization/evaluator.py": "from . import search\nfrom bsa import flow",
            "_air/flow.py": "import math",
        })
        self.assertEqual(list(budget.check(a, set())), [])

    def test_no_solver_escape_even_with_matching_budget(self):
        package = "_optimization/optimization/"
        for filename, code, expected in (
            ("_platform/design_inputs.py", "def f():\n    import bsa.flow", "design_inputs -> bsa.flow"),
            (package + "__init__.py", "import bsa.flow", "optimization -> bsa.flow"),
            ("__init__.py", INIT + "\nimport ifcopenshell", "bsa -> ifcopenshell"),
            (package + "policy.py", "from bsa import runner", "policy -> bsa.runner"),
            (package + "regret.py", "import importlib\nimportlib.import_module('bsa.flow')", "regret -> bsa.flow"),
            (package + "tradeoffs.py", "from typing import TYPE_CHECKING\nif TYPE_CHECKING: import bpy", "tradeoffs -> bpy"),
            (package + "search.py", "import importlib\nimportlib.import_module(name)", "computed"),
            (package + "search.py", "from . import helper", "search -> bsa.optimization.helper"),
        ):
            with self.subTest(filename=filename, code=code):
                a = scan({
                    package + "__init__.py": "",
                    package + "search.py": "from .policy import validate",
                    package + "policy.py": "from ..design_inputs import keys",
                    package + "helper.py": "import bsa.flow",
                    "_platform/design_inputs.py": "",
                    "_air/flow.py": "",
                    "_workflow/runner.py": "",
                    filename: code,
                })
                problems = list(budget.check(a, set(a.debt), parent=set(a.debt)))
                self.assertTrue(any("solver boundary" in p and expected in p and filename + ":" in p
                                    for p in problems), problems)

class DynamicLoaderTests(unittest.TestCase):
    def test_assignment_chains_and_fromlists_close_real_cycles(self):
        for code in (
            "import importlib as lib\nread = load = lib.import_module\nread('bsa.editor_cli')",
            "from importlib import import_module\nload: object = import_module\nload('.editor_cli', __package__)",
            "import importlib\nload = getattr(importlib, 'import_module')\nload(name='bsa.editor_cli')",
            "import builtins as b\ngetattr(b, '__import__')('bsa.editor_cli')",
            "__builtins__['__import__']('bsa.editor_cli')",
            "load = __import__\nload('bsa', fromlist=['editor_cli'])",
            "__import__('', globals(), locals(), ('editor_cli',), 1)",
            "from importlib import import_module as load\nif fallback: load = other\nload('bsa.editor_cli')",
            "if fallback:\n    load = other\nelse:\n    load = __import__\nload('bsa.editor_cli')",
        ):
            with self.subTest(code=code):
                a = scan({"_air/flow.py": code, "_platform/editor_cli.py": "import bsa.flow"})
                self.assertEqual(a.groups["load"], [("bsa.editor_cli", "bsa.flow")])
                edge, = a.graphs["load"]["bsa.flow", "bsa.editor_cli"]
                self.assertTrue(edge.dynamic)
                self.assertEqual(edge.line, len(code.splitlines()))
                problems = list(budget.check(a, set()))
                self.assertTrue(any("direction/" in issue and "bsa.editor_cli" in issue
                                    for issue in problems), problems)

    def test_lexical_scope_distinguishes_methods_defaults_and_rebindings(self):
        code = """import importlib
load = importlib.import_module
class Example:
    load = log
    load('bsa.ignored')
    def f(self, key=load('bsa.ignored')):
        load('bsa.internal')
def f(load=load('bsa.default')):
    load('bsa.ignored')
callback = lambda load: load('bsa.ignored')
callbacks = [load('bsa.ignored') for load in readers]
for load in readers:
    load('bsa.ignored')
with stream() as load:
    load('bsa.ignored')
load = log
load('bsa.ignored')
"""
        a = scan({"_air/flow.py": code, "_air/internal.py": "", "_air/default.py": ""})
        self.assertEqual(
            {(row.target, row.kind) for row in a.imports if row.dynamic},
            {("bsa.default", "top"), ("bsa.internal", "local")},
        )
        self.assertFalse(list(budget.check(a, set())))

    def test_conditional_type_aliases_require_an_unambiguous_guard(self):
        src = """from typing import TYPE_CHECKING as guard
alias = guard
if alias: import bsa.b
if condition: alias = True
if alias: import bsa.c
def check(guard):
    if guard: import bsa.d
"""
        a = scan({"_air/a.py": src, **{f"_air/{k}.py": "" for k in "bcd"}})
        self.assertEqual(
            [(row.target, row.kind) for row in a.imports if row.origin == "internal"],
            [("bsa.b", "type"), ("bsa.c", "top"), ("bsa.d", "local")],
        )

    def test_dynamic_child_or_package_cannot_silently_pass(self):
        for code in (
            "loader = __import__\nloader('bsa', fromlist=names)",
            "__import__('', env, None, ('editor_cli',), 1)",
            "import importlib as lib\nloader = lib.import_module\nloader('.mod', package=selected)",
        ):
            with self.subTest(code=code):
                a = scan({"_air/flow.py": code})
                self.assertTrue(any(key[0] == "computed" for key in a.debt), a.debt)

    def test_alias_restriction_is_local_to_the_kernel(self):
        for code in (
            "import importlib\nload = importlib.import_module\nload('bsa.flow')",
            "from importlib import import_module as load",
            "load = __import__",
            "import builtins\nload = getattr(builtins, '__import__')",
            "load = __builtins__['__import__']",
            "from builtins import __import__ as load",
            "import builtins as b\nload = b.__import__",
        ):
            with self.subTest(code=code):
                policy = "_optimization/optimization/policy.py"
                a = scan({policy: code})
                self.assertTrue(any("solver boundary" in v for v in budget.check(a, set(a.debt))))
                outside = scan({"_air/provider.py": code, "_air/flow.py": ""})
                self.assertFalse(list(budget.check(outside, set(outside.debt))))


class ComponentBoundaries(unittest.TestCase):
    def test_project_paths_and_references_stop_at_the_standard_library(self):
        path = "_platform/project_inputs.py"
        files = {
            path: "from pathlib import Path\nimport re",
            "_platform/workspace.py": "from pathlib import Path",
            "_air/domain.py": "from bsa.project_inputs import ProjectError",
        }
        self.assertEqual([], list(budget.check(scan(files), set())))
        for code, edge in (
            ("import bsa.domain", "direction/foundation/engineering"),
            ("def probe():\n    import ifcopenshell", "sdk/foundation/adapter"),
            ("import shapely", None),
            ("from bsa import workspace", None),
            ("from typing import TYPE_CHECKING\nif TYPE_CHECKING: import bsa.domain", None),
        ):
            with self.subTest(code=code):
                a = scan({**files, path: code})
                if edge:
                    self.assertIn(edge, {key[0] for key in a.debt})
                failures = list(budget.check(a, set(a.debt)))
                self.assertTrue(any(
                    path in f and "project inputs boundary bsa.project_inputs -> " in f
                    for f in failures
                ), failures)

    def test_current_members_exist_and_no_budget_covers_an_escape(self):
        from scripts.bsa_architecture import air, foundation

        modules = sources.catalog(sources.files(ROOT, None))
        for component in (*foundation.COMPONENTS, *air.COMPONENTS):
            with self.subTest(component=component.label):
                self.assertFalse(component.surface - modules.keys())
                root = component.members[0]
                paths = {modules[m].path.removeprefix("src/bsa/"): "" for m in component.surface if m != "bsa"}
                path = modules[root].path.removeprefix("src/bsa/")
                paths[path] = "def replay():\n    from bsa import domain"
                paths["_air/domain.py"] = "import ifcopenshell"
                a = scan(paths)
                failures = list(budget.check(a, set(a.debt)))
                self.assertTrue(
                    any(component.label + " boundary" in f and f"{path}:2 [local]" in f for f in failures),
                    failures,
                )

    def test_mounting_cannot_reenter_the_ifc_adapter_via_product_data(self):
        for path in ("split_system/product_data.py", "split_system/__init__.py"):
            with self.subTest(path=path):
                a = scan({
                    "split_system/__init__.py": "",
                    "split_system/mounting.py": "from .product_data import DATA",
                    "split_system/product_data.py": "DATA={}",
                    path: "from typing import TYPE_CHECKING\nif TYPE_CHECKING: import ifcopenshell",
                })
                failures = list(budget.check(a, set(a.debt)))
                self.assertTrue(any(
                    "indoor mounting boundary bsa.split_system.mounting -> " in f
                    and " -> ifcopenshell" in f and path + ":2 [type]" in f
                    for f in failures
                ), failures)

    def test_hydronic_trial_tables_accept_facts_but_cannot_launch_a_run(self):
        files = {
            "roomair/__init__.py": "",
            "roomair/radiant_report.py": "from . import emitter_report",
            "roomair/emitter_report.py": "from .radiant_trials import comparisons",
            "roomair/radiant_trials.py": "def comparisons(): return []",
            "roomair/annual.py": "",
        }
        self.assertFalse(list(budget.check(scan(files), set())))
        for target in ("reportlab", "bsa.roomair.annual"):
            with self.subTest(target=target):
                files["roomair/emitter_report.py"] = f"def table():\n    import {target}"
                graph = scan(files)
                errors = list(budget.check(graph, set(graph.debt)))
                self.assertTrue(any(
                    "water comparison reports boundary" in error
                    and "emitter_report.py:2 [local]" in error and " -> " + target in error
                    for error in errors
                ), errors)

    def test_control_comparison_cannot_pull_in_a_solver_via_meter_checks(self):
        files = {
            "roomair/__init__.py": "",
            "roomair/control_result.py": "from .control_checks import step_check",
            "roomair/control_checks.py": "def step_check(): pass",
            "roomair/coil_steps.py": "from .control_checks import step_check\nimport numpy",
            "roomair/annual.py": "import sqlite3",
        }
        self.assertFalse(list(budget.check(scan(files), set())))
        for target in ("numpy", "bsa.roomair.annual", "ifcopenshell"):
            with self.subTest(target=target):
                files["roomair/control_checks.py"] = f"def step_check():\n    import {target}"
                a = scan(files)
                failures = list(budget.check(a, set(a.debt)))
                self.assertTrue(any(
                    "control result boundary" in entry and "control_checks.py:2 [local]" in entry
                    and " -> " + target in entry for entry in failures
                ), failures)

    def test_libraries_are_specific_to_the_calculation(self):
        files = {
            "_air/air_coverage.py": "import numpy\nfrom shapely import prepare",
            "roomair/__init__.py": "",
            "roomair/hourly_meters.py": "from . import simulation_time\nimport numpy",
            "roomair/coil_steps.py": "from . import simulation_time\nimport numpy",
            "roomair/simulation_time.py": "from datetime import date",
            "roomair/control_checks.py": "from math import isfinite",
        }
        self.assertFalse(list(budget.check(scan(files), set())))
        for code in ("from shapely import prepare", "import ezdxf", "import importlib as loader"):
            with self.subTest(code=code):
                a = scan({**files, "roomair/simulation_time.py": code})
                self.assertTrue(any("hourly meters boundary" in f for f in budget.check(a, set(a.debt))))
