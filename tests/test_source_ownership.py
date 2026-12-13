"""Source ownership and the distinction between local cache and project files."""

import importlib.util
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]


class SourceLayoutTests(unittest.TestCase):
    def test_nested_empty_directory_and_cache_never_hide_a_project_file(self):
        spec = importlib.util.spec_from_file_location(
            "layout", ROOT / "scripts/check_workspace.py"
        )
        layout = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(layout)
        policy = tomllib.loads((ROOT / "pyproject.toml").read_text("utf8"))["tool"][
            "bsa"
        ]["workspace"]
        with tempfile.TemporaryDirectory() as temp:
            root = layout.ROOT = Path(temp)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            shutil.copyfile(ROOT / ".gitignore", root / ".gitignore")
            subprocess.run(["git", "add", ".gitignore"], cwd=root, check=True)
            old = root / "third_party/retired"
            old.mkdir(parents=True)
            cache = root / ".ruff_cache"
            cache.mkdir()
            (cache / "data").write_text("cache", encoding="utf8")
            self.assertEqual(list(layout.violations("workspace", policy)), [])
            self.assertTrue(
                any(".ruff_cache" in v for v in layout.violations("minimal", policy))
            )
            file = old / "unreviewed.py"
            file.write_text("pass", encoding="utf8")
            self.assertTrue(
                any("third_party" in v for v in layout.violations("workspace", policy))
            )
            self.assertEqual(
                layout.classify("src/bsa/unknown/code.py", policy), "unknown"
            )
            for name in ("field", "roomair", "spatial_review", "plant", "split_system"):
                self.assertEqual(
                    layout.classify(f"src/bsa/{name}/__init__.py", policy), "source"
                )
