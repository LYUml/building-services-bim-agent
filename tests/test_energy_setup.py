from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts.setup_energy import publish_verified_payload, verify_installation


def denied(code):
    error = PermissionError("locked")
    error.winerror = code
    return error


class EnergySetupTests(unittest.TestCase):
    def test_pinned_host_checks_the_runtime_and_data_not_only_the_executable(self):
        import hashlib
        from bsa import work_area
        from scripts import setup_energy

        names = {"energyplus.exe", "energyplusapi.dll", "ExpandObjects.exe", "Energy+.idd"}
        self.assertEqual(set(setup_energy.HOST_FILES), names)
        hashes = {name: hashlib.sha256(name.encode("ascii")).hexdigest() for name in names}
        with work_area.scratch() as root, patch.dict(setup_energy.HOST_FILES, hashes):
            exe = root / "energyplus.exe"
            for name in names:
                (root / name).write_bytes(name.encode("ascii"))
            self.assertEqual(setup_energy.checked_host(exe), exe.resolve())
            for path in (Path("energyplus.exe"), root / "ExpandObjects.exe", root / "other.exe"):
                with self.assertRaisesRegex(ValueError, "absolute"):
                    setup_energy.checked_host(path)
            for name in names:
                target = root / name
                target.write_bytes(b"damaged")
                with self.assertRaisesRegex(ValueError, "pinned"):
                    setup_energy.checked_host(exe)
                target.write_bytes(name.encode("ascii"))
            (root / "energyplusapi.dll").unlink()
            with self.assertRaisesRegex(ValueError, "Missing"):
                setup_energy.checked_host(exe)

    def test_windows_lock_retries_publish_once_then_verifies_bytes(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            archive, target = root / "engine.zip", root / "install"
            with ZipFile(archive, "w") as package:
                package.writestr("engine.dat", b"verified")
            rename = Path.rename
            errors = [denied(32), denied(5)]

            def transient(source, dest):
                if errors:
                    raise errors.pop()
                return rename(source, dest)

            with (
                patch.object(Path, "rename", transient),
                patch("scripts.setup_energy.sleep") as sleep,
            ):
                verify_installation(archive, target)
            self.assertEqual(sleep.call_count, 2)
            self.assertEqual((target / "engine.dat").read_bytes(), b"verified")
            self.assertEqual(set(root.iterdir()), {target, archive})

    def test_permanent_lock_and_other_errors_stop(self):
        with TemporaryDirectory() as folder:
            src, dst = Path(folder) / "from", Path(folder) / "to"
            src.write_bytes(b"staged")
            for code, attempts in [(5, 8), (32, 8), (87, 1)]:
                with (
                    patch.object(Path, "rename", side_effect=denied(code)) as move,
                    patch("scripts.setup_energy.sleep"),
                ):
                    with self.assertRaises(PermissionError):
                        publish_verified_payload(src, dst)
                self.assertEqual(move.call_count, attempts)
                self.assertFalse(dst.exists())
                self.assertEqual(src.read_bytes(), b"staged")

    def test_another_installation_appears_during_retry(self):
        with TemporaryDirectory() as folder:
            src, dst = Path(folder) / "from", Path(folder) / "to"
            src.write_bytes(b"staged")
            with (
                patch.object(Path, "rename", side_effect=denied(5)) as move,
                patch(
                    "scripts.setup_energy.sleep",
                    side_effect=lambda _: dst.write_bytes(b"existing"),
                ),
            ):
                with self.assertRaises(FileExistsError):
                    publish_verified_payload(src, dst)
            self.assertEqual(move.call_count, 1)
            self.assertEqual(dst.read_bytes(), b"existing")

    def test_interrupted_extraction_can_be_retried(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            archive = root / "engine.zip"
            target = root / "install"
            with ZipFile(archive, "w") as package:
                package.writestr("engine.dat", b"verified")

            def interrupted_extract(package, path):
                path.mkdir()
                (path / "engine.dat").write_bytes(b"partial")
                raise OSError("extraction interrupted")

            with patch.object(ZipFile, "extractall", interrupted_extract):
                with self.assertRaisesRegex(OSError, "extraction interrupted"):
                    verify_installation(archive, target)
            self.assertFalse(target.exists())

            verify_installation(archive, target)
            self.assertEqual((target / "engine.dat").read_bytes(), b"verified")
            (target / "engine.dat").write_bytes(b"modified")
            with self.assertRaisesRegex(RuntimeError, "engine.dat"):
                verify_installation(archive, target)
            self.assertEqual((target / "engine.dat").read_bytes(), b"modified")
