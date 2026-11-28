"""The physical domain layout must preserve public imports and pinned source identity."""
from importlib.util import find_spec
from pathlib import Path
import tomllib
import unittest

import bsa
from bsa.reference_library import category


class DomainLayoutTests(unittest.TestCase):
    def test_layout_matches_public_module_namespace(self):
        root = Path(__file__).resolve().parents[1]
        with (root / "pyproject.toml").open("rb") as stream:
            modules = tomllib.load(stream)["tool"]["bsa"]["workspace"]["modules"]
        paired = {name for name, folders in modules.items() if f"docs/{name}" in folders}
        self.assertEqual(set(bsa.DOMAINS), paired)
        names = set()
        for name in sorted(paired):
            folder = f"src/bsa/_{name}"
            self.assertIn(folder, modules[name])
            for method in (root / folder).glob("*.py"):
                with self.subTest(method=method.name):
                    self.assertNotIn(method.stem, names)
                    names.add(method.stem)
                    self.assertEqual(Path(find_spec(f"bsa.{method.stem}").origin), method)
                    self.assertEqual(bsa.module_source(method.name), method)

    def test_reference_catalogue_preserves_old_paths_and_excludes_evidence(self):
        self.assertEqual(category("docs/INSTALL.md"), "docs")
        self.assertEqual(category("docs/workflow/INSTALL.md"), "docs")
        self.assertIsNone(category("docs/evidence/example.md"))
        self.assertIsNone(category("docs/workflow/private/example.md"))
