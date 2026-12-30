import importlib.util
from functools import partial
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('bootstrap', Path(__file__).resolve().parents[1] / 'scripts/bootstrap.py')
setup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(setup)


class BootstrapTests(unittest.TestCase):
    def test_openstudio_adds_only_the_pinned_sdk_without_changing_default_profiles(self):
        original = list(setup.PROFILES["exchange"])
        self.assertEqual(setup.setup_extras("exchange", openstudio=True), [*original, "energy"])
        self.assertEqual(setup.setup_extras("exchange"), original)
        self.assertEqual(setup.setup_extras("hvac", openstudio=True), setup.PROFILES["hvac"])
        with self.assertRaisesRegex(ValueError, "openstudio"):
            setup.setup_extras("cad", openstudio=True)

    def test_exchange_profile_installs_only_pinned_file_adapter_dependencies(self):
        import tomllib
        requirements = tomllib.loads((setup.ROOT / 'pyproject.toml').read_text(encoding='utf8'))
        groups = requirements['project']['optional-dependencies']
        lock = set((setup.ROOT / 'locks/hvac-mcp-windows-py312.txt').read_text().lower().splitlines())
        profile = setup.PROFILES['exchange']
        self.assertEqual(len(profile), len(set(profile)))
        self.assertLess(set(setup.PROFILES['cad']), set(profile))
        self.assertLess(set(profile), set(setup.PROFILES['hvac']))
        self.assertTrue({'clash', 'rooms', 'spatial', 'rhino', 'network'} <= set(profile))
        self.assertFalse({'energy', 'ids', 'bcf'} & set(profile))
        for extra in profile:
            self.assertTrue({r.lower() for r in groups[extra]} <= lock, extra)

    def test_hvac_installs_pinned_water_engine_for_building_search(self):
        import tomllib
        cfg = tomllib.loads((setup.ROOT / "pyproject.toml").read_text(encoding="utf8"))
        pins = (setup.ROOT / "locks/hvac-mcp-windows-py312.txt").read_text().splitlines()
        self.assertIn("water", setup.setup_extras("hvac"))
        self.assertNotIn("water", setup.setup_extras("exchange"))
        self.assertTrue(set(cfg["project"]["optional-dependencies"]["water"]) <= set(pins))
        self.assertIn("wntr==1.5.0", pins)

    def test_annual_dependency_is_pinned_for_default_hvac_only(self):
        import tomllib
        pyproject = tomllib.loads((setup.ROOT / "pyproject.toml").read_text(encoding="utf8"))
        self.assertIn("energy", setup.PROFILES["hvac"])
        self.assertNotIn("energy", setup.PROFILES["cad"])
        requirements = pyproject["project"]["optional-dependencies"]["energy"]
        lock = (setup.ROOT / "locks/hvac-mcp-windows-py312.txt").read_text().splitlines()
        self.assertTrue(any(r.startswith("openstudio==") for r in requirements))
        self.assertTrue(set(requirements).issubset(lock))

    def test_annual_option_is_explicit_for_exchange_and_automatic_for_windows_hvac(self):
        with patch.object(setup, "os") as host:
            host.name = "nt"
            self.assertEqual(setup.annual_option("hvac", None), "auto")
            self.assertIsNone(setup.annual_option("exchange", None))
            self.assertIsNone(setup.annual_option("cad", None))
            self.assertEqual(setup.annual_option("exchange", "auto"), "auto")
            with self.assertRaisesRegex(ValueError, "exchange or hvac"):
                setup.annual_option("cad", "auto")
            host.name = "posix"
            self.assertIsNone(setup.annual_option("hvac", None))
            with self.assertRaisesRegex(ValueError, "Windows"):
                setup.annual_option("exchange", "auto")

    def test_annual_runtime_receipt_and_existing_host_are_bound_before_setup(self):
        engine = setup.ROOT / "host" / "energyplus.exe"
        with patch.object(setup.setup_energy, "restore", return_value=(engine, "sha")) as restore, \
             patch.object(setup.setup_energy, "checked_host", return_value=engine) as check:
            self.assertIsNone(setup.annual_runtime(None))
            check.assert_not_called()
            with patch.object(setup, "os") as host:
                host.name = "nt"
                existing = setup.annual_option("exchange", str(engine))
            check.assert_called_once_with(str(engine))
            row = setup.annual_runtime(existing)
            self.assertEqual(row["source"], "existing")
            self.assertIsNone(row["archive_sha256"])
            self.assertEqual(row["files_sha256"], setup.setup_energy.HOST_FILES)
            self.assertEqual(row["energyplus"], str(engine))
            restore.assert_not_called()
            receipt = setup.annual_runtime("auto")
            self.assertEqual(receipt["source"], "download")
            self.assertEqual(receipt["archive_sha256"], "sha")
            restore.assert_called_once_with(room_air=True)
            self.assertEqual(check.call_count, 3)

    def test_reference_pack_works_without_git_and_detects_changed_sources(self):
        from bsa import reference_library, release_source
        spec = importlib.util.spec_from_file_location('candidate', setup.ROOT / 'scripts/build_candidate.py')
        candidate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(candidate)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive = root / 'source.zip'
            with zipfile.ZipFile(archive, 'w') as bundle:
                bundle.writestr('README.md', b'Initial reference')
            commit = '1' * 40
            candidate.add_release_references(archive, commit, 'test')
            with zipfile.ZipFile(archive) as bundle:
                bundle.extractall(root)
            with patch.object(setup, 'ROOT', root), patch.object(reference_library, 'ROOT', root), \
                    patch.object(reference_library, 'git', side_effect=AssertionError('Unexpected Git call')):
                setup.restore_source_git()
                row = reference_library.catalogue()['references'][0]
                (root / 'README.md').write_text('Revised', encoding='utf-8')
                self.assertEqual(reference_library.read(commit, row['id'])['content_utf8'], 'Initial reference')
                with self.assertRaisesRegex(ValueError, 'changed release source'):
                    setup.restore_source_git()
                with (root / release_source.PACK).open('ab') as stream:
                    stream.write(b'altered')
                with self.assertRaisesRegex(ValueError, 'reference pack differs'):
                    reference_library.catalogue()

    def test_release_restore_allows_only_committed_export_exclusions(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            # On Windows earlier environment mocks can drop empty Git config
            # values from the native process block. Pass the Python map intact.
            env = dict(os.environ)

            def git(*args):
                return subprocess.check_output(['git', *args], cwd=root, text=True, env=env).strip()

            git('init', '-q')
            (root / '.gitattributes').write_text('historical.dxf export-ignore\n', encoding='utf-8')
            historical = root / 'historical.dxf'
            historical.write_bytes(b'historical fixture')
            required = root / 'required.py'
            required.write_bytes(b'print(1)\n')
            git('add', '.')
            git('-c', 'user.name=BSA fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'fixture')
            commit = git('rev-parse', 'HEAD')
            git('remote', 'add', 'origin', str(root))
            (root / '.bsa-release.json').write_text(json.dumps({'commit': commit}), encoding='utf-8')
            historical.unlink()
            with patch.object(setup, 'ROOT', root), patch.object(setup, 'run', partial(setup.run, env=env)):
                setup.restore_source_git()
                self.assertFalse(historical.exists())
                required.unlink()
                with self.assertRaisesRegex(ValueError, 'differ from the release'):
                    setup.restore_source_git()
                self.assertFalse(required.exists())
                required.write_bytes(b'print(2)\n')
                with self.assertRaisesRegex(ValueError, 'differ from the release'):
                    setup.restore_source_git()
                self.assertEqual(required.read_bytes(), b'print(2)\n')

    def test_protected_root_rejected_without_writes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'polyu_bse3124'
            with self.assertRaisesRegex(ValueError, 'read-only'):
                setup.validate_root(root)
            self.assertFalse(root.exists())

    def test_unknown_owned_directory_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / '.bsa').mkdir()
            (root / '.bsa' / 'mine').write_text('keep')
            with self.assertRaisesRegex(ValueError, 'not owned'):
                setup.validate_root(root)
            self.assertEqual((root / '.bsa' / 'mine').read_text(), 'keep')

    def test_zip_without_manifest_cannot_select_remote(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(setup, 'ROOT', Path(folder)):
            with self.assertRaisesRegex(ValueError, 'official source'):
                setup.restore_source_git()
            self.assertFalse((Path(folder) / '.git').exists())

    def test_git_clone_does_not_reset_user_changes(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(setup, 'ROOT', Path(folder)), patch.object(setup, 'run') as run:
            (Path(folder) / '.git').mkdir()
            setup.restore_source_git()
            run.assert_not_called()

    def test_manifest_commit_cannot_inject_arguments(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(setup, 'ROOT', Path(folder)), patch.object(setup, 'run') as run:
            (Path(folder) / '.bsa-release.json').write_text('{"commit":"--upload-pack=evil"}')
            with self.assertRaisesRegex(ValueError, 'Invalid release commit'):
                setup.restore_source_git()
            run.assert_not_called()
