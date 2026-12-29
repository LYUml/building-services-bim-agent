"""The command line consumes BSA modules. The modules must also run without it."""

import ast
from importlib.util import resolve_name
from pathlib import Path
import subprocess
import sys
import unittest

import bsa


PACKAGE = Path(bsa.__file__).resolve().parent
DOMAINS = {"_" + domain for domain in bsa.DOMAINS}


def cli_imports(path):
    source = path.read_bytes()
    if b"cli" not in source:
        return
    # bsa.__path__ exposes the grouped implementation folders under bsa.<module>.
    parts = path.relative_to(PACKAGE).parts[:-1]
    if parts and parts[0] in DOMAINS:
        parts = parts[1:]
    package = ".".join(("bsa", *parts))
    for node in ast.walk(ast.parse(source, filename=str(path))):
        if isinstance(node, ast.Import):
            if any(alias.name == "bsa.cli" for alias in node.names):
                yield node.lineno
        elif isinstance(node, ast.ImportFrom):
            module = resolve_name("." * node.level + (node.module or ""), package)
            if module == "bsa.cli" or (module == "bsa" and any(name.name == "cli" for name in node.names)):
                yield node.lineno


class CliDependencyTests(unittest.TestCase):
    def test_modules_do_not_import_the_command_line_even_lazily(self):
        violations = [
            f"{path.relative_to(PACKAGE)}:{line}"
            for path in PACKAGE.rglob("*.py")
            for line in cli_imports(path)
        ]
        self.assertEqual(violations, [])

    def test_importing_engineering_modules_requires_no_host_or_cli(self):
        code = """
import sys
sys.path.insert(0, sys.argv[1])
from bsa import coordination, modules, network, pump_electrical, workflow
from bsa.providers import electrical_circuits
assert not ({"bsa.cli", "ezdxf", "ifcopenshell"} & sys.modules.keys())
"""
        process = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", code, str(PACKAGE.parent)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(process.returncode, 0, process.stderr)

    def test_existing_cli_imports_still_resolve_to_the_same_functions(self):
        from bsa import cli, electrical_project, source_refs

        self.assertIs(cli.digest, source_refs.file_hash)
        self.assertIs(cli.run, electrical_project.run)
        self.assertIs(cli.dxf, electrical_project.dxf)
