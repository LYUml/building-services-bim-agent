import hashlib
import json
import math
from pathlib import Path
import unittest

from bsa import owner_components
from bsa.knowledge import bm25, components, ifc2graph


class CaseAlgorithms(unittest.TestCase):
    def test_manifest_hashes(self):
        for module in (bm25, owner_components, ifc2graph):
            folder = Path(module.__file__).parent
            record = json.loads((folder / "upstream.json").read_text())
            for name, expected in record["files"].items():
                self.assertEqual(hashlib.sha256((folder / name).read_bytes()).hexdigest(), expected)

    def test_repeated_terms_length_and_rare_word(self):
        model = bm25.BM25Plus([["office", "office"], ["lab"], ["office", "unit", "b"]])
        first, second, third = model.get_scores(["office"])
        self.assertAlmostEqual(first, math.log(2) * (1 + 5/3.5))
        self.assertAlmostEqual(second, math.log(2))
        self.assertTrue(first > third > second)
        self.assertEqual(bm25.BM25Plus([[]]).get_scores(["office"]), [0])
        self.assertEqual(bm25.BM25Plus([]).get_scores([]), [])

    def test_disjoint_and_cyclic_adjacency(self):
        self.assertIs(components.connected_components, owner_components.connected_components)
        graph = {1: {2, 3}, 2: {1, 3}, 3: {1, 2}, 4: set(), 5: {6}, 6: {5}}
        self.assertEqual(list(components.connected_components(graph)), [{1, 2, 3}, {4}, {5, 6}])
