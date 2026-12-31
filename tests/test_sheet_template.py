"""Printed frame checks common to native mechanical plans and schedules."""

from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import unittest

from bsa import drawing_document
from bsa.plant import bank_sheet, sheet_template


class MechanicalTemplateTests(unittest.TestCase):
    def page(self, *, register=False, nts=False, scale=75):
        m = dict(building="Test building", ifc_scope=dict(storey="Floor 1"),
                 source="Synthetic frame test", credit="Study source", ifc_sha256="0" * 64)
        return sheet_template.Page(m, "M-101", "Air distribution", scale, (-2500, 1025),
                                   register=register, not_to_scale=nts).doc

    def test_template_does_not_load_floor_geometry_or_hosts(self):
        self.assertIs(bank_sheet.Page, sheet_template.Page)
        probe = """
import sys
sys.path.insert(0, sys.argv[1])
from bsa.plant.sheet_template import Page
assert not set(sys.modules).intersection({
    "bsa.plant.bank_sheet", "bsa.plant.bank_space", "bsa.field.spaces", "bsa.drawing_document",
    "ifcopenshell", "ezdxf", "numpy", "shapely",
})
"""
        subprocess.run([sys.executable, "-I", "-B", "-S", "-c", probe,
                        str(Path(__file__).resolve().parents[1] / "src")], check=True)

    def test_number_and_title_print_once_with_space_above_the_scale_bar(self):
        for register, nts, scale in ((True, False, 1), (False, True, 1), (False, False, 75), (True, False, 60)):
            with self.subTest(register=register, nts=nts, scale=scale):
                spec = self.page(register=register, nts=nts, scale=scale)
                doc, handle = drawing_document.author(spec)
                labels = [e.dxf for e in doc.modelspace().query("TEXT")]
                self.assertEqual([t.text for t in labels].count("Air distribution"), 1)
                number = [t.text for t in labels if "M-101" in t.text]
                expected = "NTS" if scale == 1 else f"1 : {scale}"
                self.assertEqual(number, ["M-101    /    " + expected])
                source, = [t for t in labels if t.text == "Study source"]
                note, = [t for t in labels if t.layer == "BSA_DOC_FRAME"]
                line = doc.entitydb[handle].dxf
                self.assertEqual(line.layer, "BSA_DOC_REFERENCE")
                self.assertAlmostEqual((line.end.x - line.start.x) / scale, 50)
                self.assertAlmostEqual((source.insert.y - 1025) / scale, 24)
                self.assertAlmostEqual(note.insert.x, source.insert.x)
                self.assertAlmostEqual(line.start.x, note.insert.x)
                self.assertGreater((source.insert.y - note.insert.y - note.height) / scale, 3)

    def test_an_explicit_unscaled_detail_cannot_hide_a_real_scale(self):
        with self.assertRaisesRegex(ValueError, "NTS requires"):
            drawing_document.author(self.page(register=True, nts=True, scale=60))

    def test_explicit_title_block_cannot_suppress_missing_or_incorrect_labels(self):
        original = self.page()
        for fault in ("number", "title", "lost", "alias", "rotate", "off_page", "outside_bar", "flag"):
            with self.subTest(fault=fault):
                spec = deepcopy(original)
                block = spec["sheet"]["title_block"]
                labels = {e["id"]: e for e in spec["entities"]}
                if fault == "number":
                    labels[block["number_scale_id"]]["text"] = "M-101    /    NTS"
                elif fault == "title":
                    spec["sheet"]["title"] = "Different title"
                elif fault == "lost":
                    spec["entities"].remove(labels[block["title_id"]])
                elif fault == "alias":
                    block["title_id"] = block["number_scale_id"]
                elif fault == "rotate":
                    labels[block["number_scale_id"]]["rotation"] = 90
                elif fault == "off_page":
                    labels[block["title_id"]]["insert"] = [-2500, 1025]
                elif fault == "outside_bar":
                    block["reference_start_mm"] = [800, 11]
                else:
                    block["reference_start_mm"] = [True, 11]
                with self.assertRaises(ValueError):
                    drawing_document.author(spec)
