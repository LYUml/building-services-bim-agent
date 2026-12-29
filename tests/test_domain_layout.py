"""The physical domain layout must preserve public imports and pinned source identity."""
from importlib.util import find_spec, module_from_spec, spec_from_file_location
from pathlib import Path
import tomllib
import unittest

import bsa
from bsa.reference_library import MAX_BYTES, category


class DomainLayoutTests(unittest.TestCase):
    def test_alternate_install_path_has_one_canonical_source_root(self):
        # Emulate two names for one directory without requiring junction privileges.
        root = Path(bsa.__file__).resolve().parent
        alias = root / "changes" / ".." / "__init__.py"
        spec = spec_from_file_location("bsa_layout_test", alias)
        package = module_from_spec(spec)
        spec.loader.exec_module(package)
        self.assertEqual(Path(package.__path__[0]), root)
        for module in ("changes/core.py", "knowledge/index.py", "engineering_data/module_bridge.py"):
            self.assertEqual(package.module_source(module), root / module)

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

    def test_reuse_records_fit_the_installable_reference_library(self):
        root = Path(__file__).resolve().parents[1]
        index = root / "docs/REUSE_SURVEY.md"
        research = index.parent / "research"
        records = [index, *research.glob("*.md")]
        for record in records:
            with self.subTest(record=record.name):
                self.assertEqual(category(record.relative_to(root).as_posix()), "docs")
                self.assertLessEqual(record.stat().st_size, MAX_BYTES)
        self.assertIsNone(category("docs/research/private/example.md"))
