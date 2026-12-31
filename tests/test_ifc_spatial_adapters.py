"""Native IFC boundaries for the inherited terminal, inlet and stub chain."""

import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
import uuid

import ifcopenshell
from ifcopenshell.util import system

from bsa import ifc_spatial_inlets, ifc_spatial_stubs, module_source
from bsa import spatial_terminal_ifc, spatial_terminal_inlets, spatial_terminal_stubs
from bsa.source_refs import file_hash
from tests import test_spatial_terminal_stubs as fixtures


class AdapterImportTests(unittest.TestCase):
    def test_command_imports_do_not_require_ifcopenshell(self):
        program = """
import sys
sys.path.insert(0, "src")
from bsa import spatial_stub_friction, spatial_terminal_preview, spatial_terminal_ifc
from bsa import spatial_terminal_inlets, spatial_terminal_stubs
assert "ifcopenshell" not in sys.modules
"""
        subprocess.run(
            [sys.executable, "-B", "-c", program],
            cwd=Path(__file__).resolve().parents[1], check=True, timeout=30,
        )

    def test_project_identity_requires_exactly_one_project(self):
        model = ifcopenshell.file(schema="IFC4")
        with self.assertRaisesRegex(ValueError, "One inherited IFC project"):
            ifc_spatial_inlets.project_namespace(model)
        for _ in range(2):
            model.create_entity("IfcProject", GlobalId=ifcopenshell.guid.new())
        with self.assertRaisesRegex(ValueError, "One inherited IFC project"):
            ifc_spatial_inlets.project_namespace(model)


class NativeAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = fixtures.SpatialTerminalStubTests()
        cls.addClassCleanup(fixture.doCleanups)
        fixture.setUp()
        cls.root = fixture.root
        source = fixture.source / "terminal-inlets.json"
        cls.source, cls.rows, _ = spatial_terminal_stubs.prepare(source, fixture.basis)
        cls.folder = cls.root / "verified-stubs"
        cls.report = spatial_terminal_stubs.run(source, fixture.basis, cls.folder)
        cls.output = cls.folder / "Terminal Stub Study.ifc"

    def test_one_open_per_model_in_each_pass_and_stable_guids(self):
        target = self.root / "second" / self.output.name
        with patch.object(ifcopenshell, "open", wraps=ifcopenshell.open) as reads:
            ifc_spatial_stubs.write(self.source, target, self.rows)
            records = spatial_terminal_stubs.inspect(self.source, target, self.rows)
        self.assertEqual([Path(c.args[0]) for c in reads.call_args_list], [self.source, self.source, target])
        self.assertEqual(records, self.report["stubs"])

        model = ifcopenshell.open(str(target))
        namespace = uuid.uuid5(uuid.NAMESPACE_URL, model.by_type("IfcProject")[0].GlobalId)
        for row in records:
            name = row["terminal"]
            expected = {
                role: ifcopenshell.guid.compress(uuid.uuid5(namespace, role + ":" + name).hex)
                for role in ("inlet", "stub", "stub-terminal", "stub-upstream")
            }
            self.assertEqual(spatial_terminal_inlets.stable(self.source, "inlet", name), expected["inlet"])
            self.assertEqual(row["inlet_guid"], expected["inlet"])
            self.assertEqual(row["stub_guid"], expected["stub"])
            for port in system.get_ports(model.by_guid(row["stub_guid"])):
                self.assertEqual(port.GlobalId, expected["stub-" + port.Name])

    def test_source_or_output_replaced_during_replay(self):
        original_open = ifcopenshell.open
        for original in (self.source, self.output):
            copy = self.root / original.name
            copy.write_bytes(original.read_bytes())

            def replace_after_open(path):
                model = original_open(path)
                if Path(path) == copy:
                    copy.write_bytes(copy.read_bytes() + b"\n")
                return model

            source = copy if original == self.source else self.source
            target = copy if original == self.output else self.output
            with self.subTest(path=original.name), patch.object(ifcopenshell, "open", replace_after_open):
                with self.assertRaisesRegex(ValueError, "changed during native replay"):
                    spatial_terminal_stubs.inspect(source, target, self.rows)

    def test_native_method_pins_are_mandatory(self):
        for name in (
            "ifc_spatial_terminals.py", "ifc_spatial_inlets.py", "ifc_spatial_stubs.py",
            "box_geometry.py", "circular_geometry.py", "terminal_catalogue.py", "terminal_throw.py",
        ):
            path = module_source(name).resolve()
            self.assertEqual(self.report["inputs"][str(path)], file_hash(path))
        record = self.folder / "terminal-stubs.json"
        initial = record.read_bytes()
        report = json.loads(initial)
        del report["inputs"][str(Path(ifc_spatial_stubs.__file__).resolve())]
        self.addCleanup(record.write_bytes, initial)
        record.write_text(json.dumps(report), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Stub source/output pins differ"):
            spatial_terminal_stubs.verify(self.folder)

    def test_envelope_runtime_pin_still_rejects_a_different_sdk(self):
        inlet = json.loads((self.source.parent / "terminal-inlets.json").read_bytes())
        envelope = json.loads(Path(inlet["terminal_ifc"]).read_bytes())
        out = self.root / "wrong-version"
        with patch.object(spatial_terminal_ifc, "importlib") as runtime:
            runtime.metadata.version.return_value = "0.8.4"
            with self.assertRaisesRegex(ValueError, "Pinned IfcOpenShell0.8.5 required"):
                spatial_terminal_ifc.run(envelope["performance"], envelope["basis"], out)
        self.assertFalse(out.exists())
