import concurrent.futures
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

from bsa import cli, codex_setup, energy_storage, work_area, worker_transport

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("clean_release", ROOT / "benchmarks/whole-floor/clean_release.py")
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)


class StorageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.base = self.home / "BSA-Work"
        env = patch.dict(os.environ, BSA_WORK_ROOT=str(self.base), BSA_PROJECT_ROOT="",
                         BSA_KEEP_ENERGY_RAW="0")
        env.start()
        self.addCleanup(env.stop)

    def test_cli_query_is_read_only(self):
        stream = io.StringIO()
        with patch.object(sys, "argv", ["bsa", "storage"]), redirect_stdout(stream):
            self.assertEqual(cli.main(), 0)
        self.assertEqual(json.loads(stream.getvalue())["root"], str(self.base))
        self.assertFalse(self.base.exists())

    def test_format_discovery_checks_paths_without_allocating_scratch(self):
        stream = io.StringIO()
        with patch.object(sys, "argv", ["bsa", "readback", "formats"]), redirect_stdout(stream):
            self.assertEqual(cli.main(), 0)
            self.assertIn("ifc", json.loads(stream.getvalue())["formats"])
            self.assertFalse(self.base.exists())
            (self.base / "Temp").mkdir(parents=True)
            error = io.StringIO()
            with (
                patch.object(work_area, "_link", side_effect=lambda path: path == self.base / "Temp"),
                redirect_stderr(error), self.assertRaises(SystemExit) as exit_code,
            ):
                cli.main()
            self.assertEqual(exit_code.exception.code, 2)
            self.assertIn("Linked work directory", error.getvalue())

    def test_readback_job_stops_at_first_scratch_permission_denial(self):
        parent = self.base / "Temp"
        parent.mkdir(parents=True)
        mkdir = os.mkdir
        attempts = []

        def deny_job(path, mode):
            if Path(path).parent != parent:
                return mkdir(path, mode)
            self.assertFalse(attempts, "Retried a permission denial")
            attempts.append(mode)
            raise PermissionError("scratch denied")

        argv = ["bsa", "readback", "inspect", "model.json", "--adapter", "exchange",
                "--frame", "local", "--out", str(self.home / "review")]
        error = io.StringIO()
        with (
            patch.object(sys, "argv", argv), patch.object(os, "mkdir", side_effect=deny_job),
            redirect_stderr(error), self.assertRaises(SystemExit) as exit_code,
        ):
            cli.main()
        self.assertEqual(exit_code.exception.code, 2)
        self.assertIn("scratch denied", error.getvalue())
        self.assertEqual(attempts, [0o700])

    def test_scratch_retries_collisions_without_claiming_another_job(self):
        existing = self.base / "Temp" / "j-occupied"
        existing.mkdir(parents=True)
        with patch.object(work_area.secrets, "token_urlsafe", side_effect=["occupied", "freshjob"]):
            with work_area.scratch() as job:
                self.assertEqual(job.name, "j-freshjob")
                self.assertTrue(job.is_dir())
        self.assertTrue(existing.is_dir())
        self.assertFalse(job.exists())

    @unittest.skipUnless(os.name == "nt", "Windows bootstrap")
    def test_private_python_location_before_network_access(self):
        script = (ROOT / "scripts/setup_python.cmd").read_text(encoding="utf-8")
        # Exercise the real pre-Python checks without starting a download.
        prefix, boundary, _ = script.partition('if exist "%BSA_PRIVATE_PY%" goto check')
        self.assertTrue(boundary)
        probe = self.home / "location.cmd"
        probe.write_text(prefix + 'echo "%BSA_PRIVATE_PY%"\nexit /b 0\n', encoding="ascii")
        local = self.home / "Local"

        def run(work):
            env = dict(os.environ, USERPROFILE=str(self.home), LOCALAPPDATA=str(local))
            env.pop("BSA_WORK_ROOT", None)
            if work is not None:
                env["BSA_WORK_ROOT"] = str(work)
            return subprocess.run(
                [os.environ["ComSpec"], "/d", "/c", probe.name], cwd=self.home,
                env=env, capture_output=True, text=True, timeout=30,
            )

        shared = self.home / "alternate (work)"
        for work, expected in [(None, self.home / "Desktop/BSA-Work"), (shared, shared)]:
            result = run(work)
            self.assertEqual(result.returncode, 0, result.stderr)
            selected = Path(result.stdout.strip().strip('"'))
            self.assertTrue(selected.is_relative_to(expected / "Runtime/Python"))
            self.assertEqual(selected.name, "python.exe")
        for invalid in ("relative", self.home, shared / ".." / "other"):
            self.assertNotEqual(run(invalid).returncode, 0)
        self.assertFalse(local.exists())

    def test_archive_lookup_resolves_nested_runtime_without_rewriting_receipts(self):
        archive = self.base / "Archive"
        archive.mkdir(parents=True)
        study = self.home / "old study"
        runtime = study / "host"
        exe = self.base / "Runtime" / "tool.exe"
        exe.parent.mkdir()
        exe.write_bytes(b"fixture")
        table = archive / "locations.json"
        table.write_text(json.dumps({str(study): "Archive/study", str(runtime): "Runtime"}))
        stream = io.StringIO()
        old = runtime / exe.name
        with patch.object(sys, "argv", ["bsa", "storage", "--resolve", str(old)]), redirect_stdout(stream):
            self.assertEqual(cli.main(), 0)
        self.assertEqual(stream.getvalue().strip(), str(exe))
        self.assertFalse(study.exists())
        for missing in (runtime / "missing", study / ".." / "host", self.home / "other", Path("relative")):
            with self.assertRaises(ValueError):
                work_area.resolve_archive(missing)
        for destination in ("Runtime/../../other", str(self.home), "Temp"):
            table.write_text(json.dumps({str(runtime): destination}))
            with self.assertRaises(ValueError):
                work_area.resolve_archive(old)

    def test_archive_lookup_does_not_create_an_index_or_traverse_links(self):
        old = self.home / "retired"
        with self.assertRaises(ValueError):
            work_area.resolve_archive(old)
        self.assertFalse(self.base.exists())
        archive = self.base / "Archive"
        archive.mkdir(parents=True)
        table = archive / "locations.json"
        target = archive / "case"
        target.mkdir()
        for invalid in ([], {str(old): None}):
            table.write_text(json.dumps(invalid))
            with self.assertRaises(ValueError):
                work_area.resolve_archive(old)
        table.write_text(json.dumps({str(old): "Archive/case"}))
        for linked in (table, target):
            with patch.object(work_area, "_link", side_effect=lambda path: path == linked):
                with self.assertRaisesRegex(ValueError, "Linked work directory"):
                    work_area.resolve_archive(old)

    def test_retire_only_same_private_file_with_retained_digest(self):
        copy = self.home / "input.rvt"
        copy.write_bytes(b"draft")
        identity = copy.lstat()
        digest = hashlib.sha256(b"draft").hexdigest()
        self.assertFalse(work_area.retire_copy(copy, identity, "0" * 64))
        other = self.home / "other.rvt"
        copy.rename(other)
        copy.write_bytes(other.read_bytes())
        self.assertFalse(work_area.retire_copy(copy, identity, digest))
        alias = self.home / "alias"
        alias.hardlink_to(copy)
        self.assertFalse(work_area.retire_copy(copy, copy.lstat(), digest))
        alias.unlink()
        self.assertFalse(work_area.retire_copy(copy, copy.lstat(), digest, source=copy))
        self.assertFalse(work_area.retire_copy(copy, copy.lstat(), digest, source=alias))
        self.assertTrue(work_area.retire_copy(copy, copy.lstat(), digest, source=other))
        self.assertFalse(copy.exists())
        self.assertEqual(other.read_bytes(), b"draft")

    def test_cli_error_removes_only_its_own_files_and_restores_environment(self):
        keep = self.base / "Temp" / "previous" / "model.rvt"
        keep.parent.mkdir(parents=True)
        keep.write_bytes(b"preserve")
        before = dict(os.environ), tempfile.tempdir

        def fail(*args):
            path = Path(tempfile.gettempdir())
            self.assertEqual(path.parent, self.base / "Temp")
            self.assertEqual(os.environ["PIP_CACHE_DIR"], str(path / "pip"))
            (path / "partial").touch()
            raise RuntimeError("test")

        project = self.home / "a.json"
        project.write_text("{}")
        with patch.object(cli, "validate", fail), patch.object(sys, "argv", ["bsa", "validate", str(project)]):
            with self.assertRaisesRegex(RuntimeError, "test"):
                cli.main()
        self.assertEqual(before, (dict(os.environ), tempfile.tempdir))
        self.assertEqual(list(keep.parent.parent.iterdir()), [keep.parent])
        self.assertEqual(keep.read_bytes(), b"preserve")

    def test_mcp_concurrent_workers_have_separate_temp_and_no_server_mutation(self):
        barrier = threading.Barrier(2)
        before = os.environ.get("TEMP")

        def run(args, **kwargs):
            response = Path(args[args.index("--response-file") + 1])
            env = kwargs["env"]
            folder = Path(env["TEMP"])
            self.assertEqual(response.parent, folder)
            self.assertEqual(folder.parent, self.base / "Temp")
            self.assertEqual(os.environ.get("TEMP"), before)
            (folder / "worker.tmp").touch()
            barrier.wait(timeout=10)
            response.write_text(json.dumps(dict(ok=True, value=str(folder))))
            return subprocess.CompletedProcess(args, 0)

        with patch.object(worker_transport.subprocess, "run", side_effect=run):
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                calls = [pool.submit(worker_transport.invoke, "bsa.reference_library.catalogue",
                                     [], {}, cwd=ROOT) for _ in range(2)]
                directories = {call.result() for call in concurrent.futures.as_completed(calls)}
        self.assertEqual(len(directories), 2)
        self.assertFalse(list((self.base / "Temp").iterdir()))

    def test_replaced_root_and_unknown_contents_are_never_swept(self):
        with self.assertWarns(RuntimeWarning):
            with work_area.scratch() as job:
                job.rename(job.with_name("other"))
                job.mkdir()
                (job / "model.dwg").touch()
        self.assertTrue((job / "model.dwg").exists())
        for unsafe in ["relative", str(self.home.anchor), str(self.home / ".." / "other")]:
            with patch.dict(os.environ, BSA_WORK_ROOT=unsafe), self.assertRaises(ValueError):
                work_area.root()

    def test_locked_autodesk_file_is_retried_without_collecting_a_sibling(self):
        folder = "01234567-abcd-abcd-1234-000000000000"
        with work_area.scratch() as active:
            live = active / folder
            live.mkdir()
            active_lock = live / work_area._AUTODESK_LOCKS[0]
            active_lock.touch()
            with patch.object(work_area.shutil, "rmtree"), patch.object(work_area.time, "sleep"):
                with self.assertWarns(RuntimeWarning), work_area.scratch() as busy:
                    (busy / folder).mkdir()
                    for name in work_area._AUTODESK_LOCKS:
                        (busy / folder / name).touch()
                    (busy / "retain.txt").write_text("unknown")
            with work_area.scratch():
                self.assertFalse((busy / folder).exists())
                self.assertTrue(active_lock.exists())
                self.assertEqual((busy / "retain.txt").read_text(), "unknown")
                (busy / "retain.txt").unlink()
            with work_area.scratch():
                self.assertFalse(busy.exists())

    @unittest.skipUnless(os.name == "nt", "Windows file sharing")
    def test_native_windows_handle_does_not_strand_other_data(self):
        with self.assertWarns(RuntimeWarning), work_area.scratch() as job:
            guid = job / "01234567-abcd-abcd-1234-000000000000"
            guid.mkdir()
            handle = (guid / work_area._AUTODESK_LOCKS[0]).open("wb")
            self.addCleanup(handle.close)
            (job / "response.json").write_text("sensitive temp")
        self.assertFalse((job / "response.json").exists())
        with work_area.scratch():
            self.assertTrue(job.exists())
        handle.close()
        with work_area.scratch():
            self.assertFalse(job.exists())


    def test_raw_side_file_hardlinks_and_declared_artifacts_are_preserved(self):
        source = self.home / "source"
        source.write_bytes(b"user input")
        (self.home / "eplusout.eso").hardlink_to(source)
        (self.home / "eplusout.mtr").touch()
        (self.home / "eplusout.sql").touch()
        record = dict(artifacts={"eplusout.sql": "hash", "eplusout.mtr": "meter"},
                      completion_verified=True)
        energy_storage.finish(self.home, record)
        self.assertEqual((self.home / "eplusout.eso").read_bytes(), b"user input")
        self.assertTrue((self.home / "eplusout.mtr").exists())

    def test_setup_selection_isolated_per_install_and_explicit_project_wins(self):
        os.environ["BSA_SETUP_CENTRAL_RUNS"] = "1"
        _, config = codex_setup.settings(sys.executable)
        self.assertEqual(Path(config["env"]["BSA_PROJECT_ROOT"]), work_area.runs())
        self.assertEqual(work_area.runs().parent, self.base / "Runs")
        os.environ["BSA_PROJECT_ROOT"] = str(self.home)
        _, config = codex_setup.settings(sys.executable)
        self.assertEqual(Path(config["env"]["BSA_PROJECT_ROOT"]), self.home)

    def test_success_failure_and_keep_original_energy_outputs(self):
        folder = self.home / "fresh"
        folder.mkdir()
        for name in ("eplusout.eso", "eplusout.mtr", "engine.log", "model.idf", "plan.dwg", "eplusout.sql"):
            (folder / name).write_bytes(b"preserve")
        record = dict(artifacts={"eplusout.sql": "hash"}, completion_verified=False)
        energy_storage.finish(folder, record)
        self.assertTrue((folder / "eplusout.eso").is_file())
        record["completion_verified"] = True
        energy_storage.finish(folder, record)
        self.assertTrue((folder / "eplusout.eso").is_file())
        record["artifacts"]["eplusout.sql"] = hashlib.sha256(b"preserve").hexdigest()
        with patch.dict(os.environ, BSA_KEEP_ENERGY_RAW="1"):
            energy_storage.finish(folder, record)
        self.assertTrue((folder / "eplusout.mtr").is_file())
        energy_storage.finish(folder, record)
        self.assertEqual({x.name for x in folder.iterdir()}, {"engine.log", "model.idf", "plan.dwg", "eplusout.sql"})

    def test_clean_release_has_disposable_default_and_preserves_replay_install(self):
        archive = self.home / "test.zip"
        with zipfile.ZipFile(archive, "w") as source:
            source.writestr("Setup.cmd", "fake")
            source.writestr("src/original.py", "archived")
            source.writestr("tests/edited.py", "before")
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()

        def fake_setup(args, *, cwd, env, **kwargs):
            private = Path(env["PIP_CACHE_DIR"])
            self.assertTrue(private.is_relative_to(self.base / "Temp"))
            (private / "download").touch()
            owned = cwd / ".bsa"
            (cwd / "tests/edited.py").write_text("edited")
            (cwd / "tests/unexpected.rvt").touch()
            for name in ["venv", "cadquery", "web-ifc", "pyrevit-runner"]:
                (owned / name).mkdir(parents=True)
            for name in ("Programs/Horizun/MCP", "BSA/runtimes"):
                (cwd.parent / "local" / name).mkdir(parents=True)
            self.assertEqual(Path(env["BSA_WORK_ROOT"]), cwd.parent)
            (cwd.parent / "Runtime/Python").mkdir(parents=True)
            (cwd.parent / "local/BSA/diagnostics.log").touch()
            (owned / "venv/test").touch()
            issue = cwd.parent / "floor.json"
            record = cwd.parent / "duties.json"
            record.write_text(json.dumps(dict(whole_system_accepted=False, status="pass",
                                              scheduled=1, failures=[], unverified_existing=[])))
            duty = dict(sha256=hashlib.sha256(record.read_bytes()).hexdigest(), existing_unverified=0)
            issue.write_text(json.dumps(dict(schema="bsa.air-floor-issue/1", revit_exit_code=0,
                                             duty_review=duty, schedule_members=1,
                                             cad=[{}], status="pass", saved_closed_reopened=True)))
            server = cwd.parent / "local/server"
            (owned / "setup-result.json").write_text(json.dumps(dict(
                revit_mcp=dict(server=str(server), server_sha256="test"), floor_saved_closed_reopened=True,
                floor_duty_review=duty, floor_duty_evidence=str(record),
                floor_evidence=str(issue), floor_model="model", floor_plot="plot", floor_dwg="dwg",
                floor_rooms=1, floor_schedule_members=1, floor_sheets=1)))
            return subprocess.CompletedProcess(args, 0)

        with patch.dict(os.environ, SystemRoot=str(self.home)), patch.object(release.shutil, "which", return_value=None), \
                patch.object(release.subprocess, "run", side_effect=fake_setup):
            result = release.run(archive, digest)
            saved = Path(result["installation"])
            self.assertEqual(saved.parent, self.base / "Tests")
            self.assertFalse((saved / "BSA/.bsa/venv").exists())
            self.assertFalse((saved / "BSA/.bsa/pyrevit-runner").exists())
            self.assertFalse((saved / "local/Programs/Horizun/MCP").exists())
            self.assertFalse((saved / "local/BSA/runtimes").exists())
            self.assertFalse((saved / "Runtime/Python").exists())
            self.assertTrue((saved / "local/BSA/diagnostics.log").exists())
            self.assertEqual(result["retired_source_copies"], 1)
            self.assertFalse((saved / "BSA/src/original.py").exists())
            self.assertEqual((saved / "BSA/tests/edited.py").read_text(), "edited")
            self.assertTrue((saved / "BSA/tests/unexpected.rvt").exists())
            self.assertTrue((saved / "floor.json").exists())
            other = self.home / "replay"
            release.run(archive, digest, other)
            self.assertTrue((other / "local/Programs/Horizun/MCP").is_dir())
            self.assertTrue((other / "Runtime/Python").is_dir())
            self.assertTrue((other / "BSA/src/original.py").exists())
            self.assertTrue((other / "BSA/.bsa/venv/test").is_file())
            with self.assertRaises(FileExistsError):
                release.run(archive, digest, other)
            self.assertTrue((other / "BSA/.bsa/venv/test").is_file())
            self.assertFalse(list((self.base / "Temp").iterdir()))

    @unittest.skipUnless(os.environ.get("BSA_TEST_ENERGYPLUS"), "requires real EnergyPlus")
    def test_annual_manifest_only_references_final_outputs(self):
        from bsa.annual_energy import run
        example = ROOT / "examples/annual-energy"
        with work_area.scratch() as tmp:
            path = Path(tmp) / "annual"
            run(example / "project.json", next(example.glob("*.epw.gz")), path,
                Path(os.environ["BSA_TEST_ENERGYPLUS"]))
            manifest = json.loads((path / "annual.json").read_text())["artifacts"]
            actual = {f.relative_to(path).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
                      for f in path.rglob("*") if f.is_file() and f.name != "annual.json"}
            self.assertEqual(manifest, actual)
            self.assertIn("baseline/eplusout.sql", actual)
            self.assertIn("report.html", actual)
            self.assertFalse(any(k.endswith((".eso", ".mtr")) for k in actual))

    @unittest.skipUnless(os.environ.get("BSA_TEST_ENERGYPLUS"), "requires real EnergyPlus")
    def test_real_cleaned_sql_reopens_and_has_original_digest(self):
        from bsa.energy import run
        with work_area.scratch() as tmp:
            path = Path(tmp) / "checks"
            result = run(ROOT / "examples/two-zone-energy/project.json", path, Path(os.environ["BSA_TEST_ENERGYPLUS"]))
            for variant in ("baseline", "variant"):
                db = path / variant / "eplusout.sql"
                self.assertFalse((db.parent / "eplusout.eso").exists())
                self.assertFalse((db.parent / "eplusout.mtr").exists())
                self.assertEqual(hashlib.sha256(db.read_bytes()).hexdigest(),
                                 result["results"][variant]["completion"]["artifacts"][db.name])
                con = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
                try:
                    self.assertEqual(con.execute("PRAGMA quick_check").fetchone()[0], "ok")
                finally:
                    con.close()
